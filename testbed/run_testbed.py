"""Closed-loop autoscaling experiment on a real Spark standalone cluster in Docker.

Time compression: 1 trace minute = 1 second. Control step 5 s, mean job service
time 2 s on a worker limited to 0.25 CPU, SLA: wait in Spark's queue <= 1 s.
A new worker is requested TAU steps ahead; the container is launched so that it
joins about TAU*STEP seconds after the request (emulated VM boot + real JVM start).

Usage: python run_testbed.py <policy> <out_dir> [days] [eps]
  policy: calibrated | reactive | uncalibrated
"""
import json
import math
import os
import sys
import time
import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "src"))
from core import ROOT, M, fc_holt_winters, forecast_errors, rolling_sigma   # noqa: E402
from queue_sim import make_jobs, size_erlang, size_util                    # noqa: E402
from cluster import *                                                      # noqa: E402

STEP, TAU, TSTAR = 5.0, 3, 1.0
RATE, MEAN_SVC = 1.8, 2.0            # jobs/s and seconds (trace: per minute / minutes)
UNITS_PER_SEC = 65000                # k-means points processed per second at 0.25 CPU
CPUS, N_MAX = 0.25, 12
BOOT = 8.0                           # s reserved for the real container + JVM start
ETA, MU_ALPHA = 0.1, 0.05
REACTIVE_U = float(os.environ.get("REACTIVE_U", 0.7))   # utilisation target of the reactive policy
TRACE, FIRST_DAY = "azure_llm_conv", 1


def build_jobs(days, seed=0):
    c = pd.read_csv(os.path.join(ROOT, "data", "series", TRACE + ".csv"))["count"].to_numpy(float)
    c = c[FIRST_DAY * 1440:(FIRST_DAY + days + 1) * 1440]
    arr, svc = make_jobs(c, RATE, MEAN_SVC, seed=seed)
    return arr, svc                 # minutes == seconds on the testbed; day 0 is history only


class Tail:
    """Incremental reader of the event files written by the driver and the tasks."""

    def __init__(self, d):
        self.d, self.pos = d, {}
        self.arr, self.start, self.done = {}, {}, {}
        self.app = None

    def poll(self):
        for f in os.listdir(self.d):
            if not (f == "events.jsonl" or f.startswith("starts-")):
                continue
            p = os.path.join(self.d, f)
            with open(p) as fh:
                fh.seek(self.pos.get(f, 0))
                data = fh.read()
            cut = data.rfind("\n") + 1
            self.pos[f] = self.pos.get(f, 0) + len(data[:cut].encode())
            for line in data[:cut].splitlines():
                if f == "events.jsonl":
                    e = json.loads(line)
                    if e["e"] == "a":
                        self.arr[e["id"]] = e["t"]
                    elif e["e"] == "d":
                        self.done[e["id"]] = (e["start"], e["end"])
                        self.start[e["id"]] = e["start"]
                    elif e["e"] == "ready":
                        self.app = e["app"]
                else:
                    j, s = line.split()
                    self.start.setdefault(int(j), float(s))


def main(policy, out_dir, days=2, eps=0.05):
    os.makedirs(out_dir, exist_ok=True)
    os.chmod(out_dir, 0o777)
    for f in os.listdir(out_dir):
        os.remove(os.path.join(out_dir, f))
    arr, svc = build_jobs(days)
    hist = arr < 1440.0
    y_hist = np.bincount((arr[hist] // STEP).astype(int), minlength=M).astype(float)
    run = ~hist
    offs, units = arr[run] - 1440.0, np.maximum(200, svc[run] * UNITS_PER_SEC).astype(int)
    json.dump([[float(o), int(u)] for o, u in zip(offs, units)], open(os.path.join(out_dir, "sched.json"), "w"))
    T = int(os.environ.get("TESTBED_STEPS", days * M))     # shorter runs for smoke tests
    mu0 = 1.0 / MEAN_SVC

    def erl(jobs, mu):
        return size_erlang(max(jobs, 0.0) / STEP, mu, TSTAR, eps)

    cleanup()
    start_master()
    time.sleep(4)
    n0 = min(N_MAX, erl(y_hist[-12:].mean(), mu0) + 1)
    workers = {}                    # name -> dict(ip, state: 'boot' | 'active', req)
    next_id = 0

    def launch():
        nonlocal next_id
        name = start_worker(next_id, out_dir)
        workers[name] = {"ip": ip_of(name), "state": "boot", "t": time.time()}
        next_id += 1

    for _ in range(n0):
        launch()
    dip = start_driver(out_dir, "sched.json")
    tail = Tail(out_dir)
    while tail.app is None:
        time.sleep(0.5)
        tail.poll()

    boot_times = []

    def refresh():
        """Throttle workers whose executor has registered; returns executor activity."""
        try:
            ex = executors(dip, tail.app)
        except Exception:
            return None
        for name, w in workers.items():
            if w["state"] == "boot" and w["ip"] in ex:
                throttle(name, CPUS)
                w["state"] = "active"
                boot_times.append(time.time() - w["t"])
        return ex

    while sum(w["state"] == "active" for w in workers.values()) < n0:
        refresh()
        time.sleep(0.3)
    boot_times.clear()

    t0 = time.time() + 3.0
    open(os.path.join(out_dir, "t0"), "w").write(repr(t0))
    y = np.concatenate([y_hist, np.zeros(T)])
    pending = []                    # (launch_time, ready_deadline)
    r, n_bar, s_bar = 0.0, max(y_hist.mean(), 1.0), MEAN_SVC
    need_hist, log = [], []
    by_step = {}
    for k in range(T):
        end = t0 + (k + 1) * STEP
        while time.time() < end:                       # between decisions: launches + registration
            now = time.time()
            due = [p for p in pending if p <= now]
            for p in due:
                pending.remove(p)
                launch()
            refresh()
            time.sleep(max(0.0, min(0.5, end - time.time())))
        tail.poll()
        for j, t in tail.arr.items():
            by_step.setdefault(int((t - t0) // STEP), set()).add(j)
        g = M + k                                      # index in the series with history
        y[g] = len(by_step.get(k, ()))
        n_active = sum(w["state"] == "active" for w in workers.values())
        n_boot = sum(w["state"] == "boot" for w in workers.values()) + len(pending)
        # SLA feedback for the previous step and service-time estimate
        late = n_prev = 0
        if k >= 1:
            jobs = by_step.get(k - 1, ())
            n_prev = len(jobs)
            late = sum(1 for j in jobs if j not in tail.start or tail.start[j] - tail.arr[j] > TSTAR)
            durs = [tail.done[j][1] - tail.done[j][0] for j in by_step.get(k - 2, ()) if j in tail.done]
            if durs:
                m_ = float(np.mean(durs))
                s_bar = m_ if s_bar is None else s_bar + MU_ALPHA * (m_ - s_bar)
        F = fc_holt_winters(y[:g + 1], TAU)
        f_t = F[g]
        sig = rolling_sigma(forecast_errors(y[:g + 1], F, TAU))[g]
        if np.isnan(sig):
            sig = math.sqrt(max(f_t, 1.0))
        total = n_active + n_boot
        add = rem = 0
        if policy == "calibrated":
            n_bar += 0.01 * (n_prev - n_bar)
            r += ETA * max(sig, math.sqrt(max(f_t, 1.0))) * (late - eps * n_prev) / n_bar
            need = erl(f_t + r, 1.0 / s_bar if s_bar else mu0)
            need_hist.append(need)
            if need > total:
                add = need - total
            elif n_boot == 0 and n_active > max(need_hist[-3:]):
                rem = n_active - max(need_hist[-3:])
        elif policy == "uncalibrated":
            need = erl(f_t, mu0)
            if need > total:
                add = need - total
            elif n_boot == 0 and total - need > 1:
                rem = total - need
        elif policy == "reactive":
            need = size_util(y[g] / STEP, mu0, REACTIVE_U)
            if need > total:
                add = need - total
            elif n_boot == 0 and need < 0.9 * n_active:
                rem = n_active - need
        else:
            raise ValueError(policy)
        add = min(add, N_MAX - total)
        for _ in range(max(add, 0)):
            pending.append(time.time() + TAU * STEP - BOOT)
        removed = 0
        if rem > 0:
            ex = refresh() or {}
            idle = [n for n, w in workers.items() if w["state"] == "active" and ex.get(w["ip"], 1) == 0]
            for name in idle[:min(rem, n_active - 1)]:
                stop_worker(name)
                del workers[name]
                removed += 1
        log.append({"k": k, "t": time.time() - t0, "y": y[g], "active": n_active, "boot": n_boot, "need": need,
                    "added": max(add, 0), "removed": removed, "r": r, "s_bar": s_bar, "forecast": f_t,
                    "late_prev": late})
        if k % 60 == 0:
            print(f"step {k}/{T} active={n_active} need={need} y={y[g]:.0f} r={r:.1f} s_bar={s_bar}", flush=True)
    time.sleep(30)                                     # let the queue drain
    tail.poll()
    pd.DataFrame(log).to_csv(os.path.join(out_dir, "steps.csv"), index=False)
    rows = [{"id": j, "arr": tail.arr[j] - t0, "start": tail.start.get(j, np.nan) - t0,
             "end": tail.done[j][1] - t0 if j in tail.done else np.nan,
             "nominal_svc": float(svc[run][j])} for j in sorted(tail.arr)]
    pd.DataFrame(rows).to_csv(os.path.join(out_dir, "jobs.csv"), index=False)
    json.dump({"policy": policy, "eps": eps, "days": days, "boot_times": boot_times, "n0": n0,
               "reactive_u": REACTIVE_U},
              open(os.path.join(out_dir, "meta.json"), "w"))
    cleanup()


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2], int(sys.argv[3]) if len(sys.argv) > 3 else 2,
         float(sys.argv[4]) if len(sys.argv) > 4 else 0.05)
