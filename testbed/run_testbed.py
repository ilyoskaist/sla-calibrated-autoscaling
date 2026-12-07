"""Closed-loop autoscaling experiment on a real Spark standalone cluster in Docker.

Time compression: 1 trace minute = 1 second. Control step 5 s, mean job service
time 2 s on a worker limited to CPUS of a core, SLA: wait in Spark's queue <= 1 s.
A new worker is requested TAU steps ahead; the container is launched so that it
joins about TAU*STEP seconds after the request (emulated VM boot + real JVM start).

Usage: python run_testbed.py <policy> <out_dir> [days] [eps]
  policy: calibrated | reactive | uncalibrated | uncalibrated_hold
  days: length of the run in trace days (at most 5 with the 7-day LLM trace)
Environment (all optional):
  N_MAX        largest cluster size (default 12)
  RATE         mean arrival rate, jobs per second (default 1.8)
  SEED         workload seed (default 0)
  REACTIVE_U   utilisation target of the reactive policy (default 0.7)
  SCALE_EVERY  steps between refreshes of the calibration step size (default 288 = one day)
  TRACE        workload trace (default azure_llm_conv)
  WORKER_CPUSET / INFRA_CPUSET / DRIVER_CPUS   see cluster.py
calibration.json (written by calibrate.py) overrides UNITS_PER_SEC and BOOT.
"""
import json
import math
import os
import sys
import threading
import time
import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "src"))
from core import ROOT, M, fc_holt_winters, forecast_errors, rolling_sigma   # noqa: E402
from queue_sim import make_jobs, size_erlang, size_util                    # noqa: E402
from cluster import *                                                      # noqa: E402

STEP, TAU, TSTAR = 5.0, 3, 1.0
MEAN_SVC = 2.0                       # seconds (trace: minutes)
CPUS = 0.25                          # CPU share of one worker
ETA, MU_ALPHA = 0.1, 0.05
FIRST_DAY = 1
N_MAX = int(os.environ.get("N_MAX", 12))
RATE = float(os.environ.get("RATE", 1.8))
SEED = int(os.environ.get("SEED", 0))
REACTIVE_U = float(os.environ.get("REACTIVE_U", 0.7))
SCALE_EVERY = int(os.environ.get("SCALE_EVERY", M))      # steps between refreshes of the calibration step size
TRACE = os.environ.get("TRACE", "azure_llm_conv")
UNITS_PER_SEC = 65000.0              # k-means points per second on a throttled worker
BOOT = 8.0                           # s reserved for the real container + JVM start
_cal = os.path.join(HERE, "calibration.json")
if os.path.exists(_cal):
    _c = json.load(open(_cal))
    UNITS_PER_SEC, BOOT = float(_c["units_per_sec"]), float(_c["boot_reserve_s"])


def build_jobs(days, seed=None, rate=None, trace=None):
    """Arrival times and nominal service times; day 0 is history for the forecaster."""
    c = pd.read_csv(os.path.join(ROOT, "data", "series", (trace or TRACE) + ".csv"))["count"].to_numpy(float)
    c = c[FIRST_DAY * 1440:(FIRST_DAY + days + 1) * 1440]
    return make_jobs(c, RATE if rate is None else rate, MEAN_SVC, seed=SEED if seed is None else seed)


class Tail:
    """Incremental reader of the event files written by the driver and the tasks."""

    def __init__(self, d):
        self.d, self.pos = d, {}
        self.arr, self.start, self.done = {}, {}, {}
        self.host = {}              # job id -> worker that ran it
        self.warm = set()           # workers whose first job has started computing
        self.app = None

    def poll(self):
        for f in os.listdir(self.d):
            if not (f == "events.jsonl" or f.startswith("starts-")):
                continue
            with open(os.path.join(self.d, f)) as fh:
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
                        self.host[e["id"]] = e["host"]
                    elif e["e"] == "ready":
                        self.app = e["app"]
                else:
                    j, s = line.split()
                    self.start.setdefault(int(j), float(s))
                    self.warm.add(f[len("starts-"):-len(".log")])


WARM_TIMEOUT = 10.0                  # s after which a worker is throttled even without a started job
WARM_START = os.environ.get("WARM_START", "1") == "1"   # 0: throttle at registration (cold start throttled too)


class Workers:
    """Worker containers, launched in background threads.

    A worker counts as active as soon as its executor registers, but its CPU limit
    is applied only once its first job has started computing (or after WARM_TIMEOUT).
    The first task on a fresh executor pays a JVM/Python cold start of a few
    hundred milliseconds of CPU; with time compressed 60x and a 0.25-CPU limit
    this would become several trace minutes, which no real deployment sees.
    """

    def __init__(self, shared_dir):
        self.shared = shared_dir
        self.lock = threading.Lock()
        self.w = {}                 # name -> {"ip", "state": "boot" | "active", "t"}
        self.launching = 0
        self.next_id = 0
        self.boot_times = []

    def launch(self):
        with self.lock:
            i = self.next_id
            self.next_id += 1
            self.launching += 1
        t = time.time()

        def go():
            try:
                name = start_worker(i, self.shared)
                ip = ip_of(name)
                with self.lock:
                    self.w[name] = {"ip": ip, "state": "boot", "t": t}
            finally:
                with self.lock:
                    self.launching -= 1
        threading.Thread(target=go, daemon=True).start()

    def refresh(self, driver_ip, app, warm=()):
        try:
            ex = executors(driver_ip, app)
        except Exception:
            return None
        now = time.time()
        with self.lock:
            for name, w in self.w.items():
                if w["state"] == "boot" and w["ip"] in ex:
                    w["state"] = "active"
                    w["joined"] = now
                    w["throttled"] = False
                    self.boot_times.append(now - w["t"])
                if w["state"] == "active" and not w["throttled"] and (
                        not WARM_START or name in warm or now - w["joined"] > WARM_TIMEOUT):
                    throttle(name, CPUS)
                    w["throttled"] = True
        return ex

    def counts(self):
        with self.lock:
            active = sum(w["state"] == "active" for w in self.w.values())
            boot = sum(w["state"] == "boot" for w in self.w.values()) + self.launching
        return active, boot

    def remove_idle(self, ex, k):
        with self.lock:
            idle = [n for n, w in self.w.items() if w["state"] == "active" and ex.get(w["ip"], 1) == 0]
            active = sum(w["state"] == "active" for w in self.w.values())
            victims = idle[:max(0, min(k, active - 1))]
            for n in victims:
                del self.w[n]
        for n in victims:
            stop_worker(n)
        return len(victims)


def main(policy, out_dir, days=2, eps=0.05):
    os.makedirs(out_dir, exist_ok=True)
    os.chmod(out_dir, 0o777)
    for f in os.listdir(out_dir):
        os.remove(os.path.join(out_dir, f))
    arr, svc = build_jobs(days)
    if arr.max() < (days + 0.9) * 1440.0:
        raise SystemExit(f"the trace is too short for a run of {days} days")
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
    ws = Workers(out_dir)
    for _ in range(n0):
        ws.launch()
    dip = start_driver(out_dir, "sched.json")
    tail = Tail(out_dir)
    while tail.app is None:
        time.sleep(0.5)
        tail.poll()
    while ws.counts()[0] < n0:
        ws.refresh(dip, tail.app)
        time.sleep(0.3)
    ws.boot_times.clear()

    t0 = time.time() + 3.0
    open(os.path.join(out_dir, "t0"), "w").write(repr(t0))
    y = np.concatenate([y_hist, np.zeros(T)])
    pending = []                    # times at which a requested container must be launched
    r, n_bar, s_bar = 0.0, max(y_hist.mean(), 1.0), MEAN_SVC
    gain = None
    need_hist, log = [], []
    by_step = {}
    seen = 0
    for k in range(T):
        end = t0 + (k + 1) * STEP
        while time.time() < end:                       # between decisions: launches + registration
            now = time.time()
            for p in [p for p in pending if p <= now]:
                pending.remove(p)
                ws.launch()
            tail.poll()
            ws.refresh(dip, tail.app, tail.warm)
            time.sleep(max(0.0, min(0.5, end - time.time())))
        tail.poll()
        ids = sorted(tail.arr)
        for j in ids[seen:]:
            by_step.setdefault(int((tail.arr[j] - t0) // STEP), set()).add(j)
        seen = len(ids)
        g = M + k                                      # index in the series with history
        y[g] = len(by_step.get(k, ()))
        n_active, n_boot = ws.counts()
        n_boot += len(pending)
        # SLA feedback for the previous step and service-time estimate
        late = n_prev = 0
        if k >= 1:
            jobs = by_step.get(k - 1, ())
            n_prev = len(jobs)
            late = sum(1 for j in jobs if j not in tail.start or tail.start[j] - tail.arr[j] > TSTAR)
            durs = [tail.done[j][1] - tail.done[j][0] for j in by_step.get(k - 2, ()) if j in tail.done]
            if durs:
                s_bar += MU_ALPHA * (float(np.mean(durs)) - s_bar)
        F = fc_holt_winters(y[:g + 1], TAU)
        f_t = F[g]
        sig = rolling_sigma(forecast_errors(y[:g + 1], F, TAU))[g]
        if np.isnan(sig):
            sig = math.sqrt(max(f_t, 1.0))
        total = n_active + n_boot
        add = rem = 0
        if policy == "calibrated":
            n_bar += 0.01 * (n_prev - n_bar)
            if gain is None or k % SCALE_EVERY == 0:       # step size, refreshed once a day by default
                gain = ETA * max(sig, math.sqrt(max(f_t, 1.0))) / n_bar
            r += gain * (late - eps * n_prev)
            need = erl(f_t + r, 1.0 / s_bar)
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
        elif policy == "uncalibrated_hold":            # Erlang C on the forecast, no reserve, same hold rule
            need = erl(f_t, mu0)
            need_hist.append(need)
            if need > total:
                add = need - total
            elif n_boot == 0 and n_active > max(need_hist[-3:]):
                rem = n_active - max(need_hist[-3:])
        elif policy == "reactive":
            need = size_util(y[g] / STEP, mu0, REACTIVE_U)
            if need > total:
                add = need - total
            elif n_boot == 0 and need < 0.9 * n_active:
                rem = n_active - need
        else:
            raise ValueError(policy)
        add = max(0, min(add, N_MAX - total))
        for _ in range(add):
            pending.append(time.time() + max(0.0, TAU * STEP - BOOT))
        removed = 0
        if rem > 0:
            ex = ws.refresh(dip, tail.app, tail.warm) or {}
            removed = ws.remove_idle(ex, rem)
        log.append({"k": k, "t": time.time() - t0, "y": y[g], "active": n_active, "boot": n_boot, "need": need,
                    "added": add, "removed": removed, "r": r, "s_bar": s_bar, "forecast": f_t,
                    "late_prev": late})
        if k % 60 == 0:
            print(f"step {k}/{T} active={n_active} need={need} y={y[g]:.0f} r={r:.1f} s_bar={s_bar:.2f}", flush=True)
    time.sleep(30)                                     # let the queue drain
    tail.poll()
    pd.DataFrame(log).to_csv(os.path.join(out_dir, "steps.csv"), index=False)
    nominal = svc[run]
    rows = [{"id": j, "arr": tail.arr[j] - t0, "start": tail.start.get(j, np.nan) - t0,
             "end": tail.done[j][1] - t0 if j in tail.done else np.nan,
             "nominal_svc": float(nominal[j]), "host": tail.host.get(j, "")} for j in sorted(tail.arr)]
    pd.DataFrame(rows).to_csv(os.path.join(out_dir, "jobs.csv"), index=False)
    json.dump({"policy": policy, "eps": eps, "days": days, "boot_times": ws.boot_times, "n0": n0,
               "reactive_u": REACTIVE_U, "n_max": N_MAX, "rate": RATE, "seed": SEED, "trace": TRACE,
               "units_per_sec": UNITS_PER_SEC, "boot_reserve_s": BOOT, "steps": T,
               "warm_start": WARM_START, "scale_every": SCALE_EVERY},
              open(os.path.join(out_dir, "meta.json"), "w"))
    cleanup()


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2], int(sys.argv[3]) if len(sys.argv) > 3 else 2,
         float(sys.argv[4]) if len(sys.argv) > 4 else 0.05)
