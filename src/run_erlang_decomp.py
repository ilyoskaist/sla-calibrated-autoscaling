"""Why does Erlang C sizing miss the waiting-time target on real traces?

A ladder of idealisations of the uncalibrated rule N = ErlangC(load; eps), each removing
one source of error. All rungs see the same jobs unless stated otherwise.

  1 forecast, start-up   Holt-Winters forecast 3 steps ahead, 3-step start-up delay (the rule as deployed:
                         nodes are released as soon as the forecast for t+3 needs fewer)
  1h  ... + hold         same, but nodes are released only down to the largest of the last 3 requirements
  2 forecast, instant    Holt-Winters forecast 1 step ahead, nodes available immediately
  3 oracle, start-up     the true count of the target step, through the same controller and delay
  3h  ... + hold         same with the hold rule
  4 oracle, instant      N_t = ErlangC(true count of step t), in place when step t begins
  5 oracle rate          as 4 but sized for the expected count of the step (the trace rate), not the realised one
  6 smooth within step   as 4, with arrivals of each step spread uniformly over the step
  7 stationary           constant-rate Poisson arrivals, one fixed N (the model's own assumptions)

Usage: python run_erlang_decomp.py [n_seeds]
"""
import os
import sys
from multiprocessing import Pool
import numpy as np
import pandas as pd
from core import ROOT, M, fc_holt_winters, fc_oracle
from queue_sim import *
from run_stage1 import TRACES
from run_stage2 import MU, TSTAR, RATE, H, RES, erl_fn

RUNGS = ["1 forecast, start-up", "2 forecast, instant", "3 oracle, start-up", "4 oracle, instant",
         "5 oracle rate", "6 smooth within step", "7 stationary"]
HOLD = {0: "1h forecast, start-up, hold", 2: "3h oracle, start-up, hold"}


def direct(arr, svc, N):
    """Serve the jobs with a prescribed node count per step."""
    q = QueueCluster(arr, svc)
    for t in range(len(N)):
        q.advance(int(N[t]), (t + 1) * DT)
    q.advance(int(N[-1]), np.inf)
    return q.wait


def one(args):
    name, seed = args
    counts = pd.read_csv(os.path.join(ROOT, "data", "series", name + ".csv"))["count"].to_numpy(float)
    counts = counts[:len(counts) // 5 * 5]
    arr, svc = make_jobs(counts, RATE, 1 / MU, seed=seed)
    T = len(counts) // 5
    y = np.bincount((arr // DT).astype(int), minlength=T).astype(float)
    lam_step = (counts * RATE / counts.mean()).reshape(T, 5).sum(axis=1)      # expected jobs per step
    t0 = TRACES[name] * M
    rng = np.random.default_rng(1000 + seed)
    rows = []

    def rec(rung, eps, N, w, a=arr, s=svc):
        m = job_metrics(a, s, w, N, t0, TSTAR)
        rows.append({"trace": name, "seed": seed, "target": 100 * eps, "rung": rung,
                     "viol_pct": m["viol_pct"], "over_pct": m["over_pct"], "mean_nodes": N[t0:].mean()})

    F3, F1 = fc_holt_winters(y, H), fc_holt_winters(y, 1)
    Fo = fc_oracle(y, H)
    Fo[-H:] = y[-H:]
    # rung 6: same counts per step, arrival times uniform within the step
    step = (arr // DT).astype(int)
    arr_u = np.sort(step * DT + rng.random(len(arr)) * DT)
    # rung 7: homogeneous Poisson with the same mean rate over the evaluation period
    n_eval = int(y[t0:].sum())
    arr_s = np.sort(rng.random(n_eval) * (T - t0) * DT) + t0 * DT
    svc_s = rng.exponential(1 / MU, n_eval)
    for eps in (0.05, 0.01):
        erl = erl_fn(eps)
        N, w, _ = run_policy(arr, svc, y, "predictive", erl, tau=H, F=F3, k=0.0, cooldown=0)
        rec(RUNGS[0], eps, N, w)
        # eta = 0 switches the calibration off and keeps only the scale-up/hold logic
        N, w, _ = run_policy(arr, svc, y, "calibrated", erl, tau=H, F=F3, eps=eps, eta=0.0, tstar=TSTAR)
        rec(HOLD[0], eps, N, w)
        N = np.array([erl(y[0])] + [erl(max(F1[t - 1], 0.0)) if not np.isnan(F1[t - 1]) else erl(y[t - 1])
                                    for t in range(1, T)])
        rec(RUNGS[1], eps, N, direct(arr, svc, N))
        N, w, _ = run_policy(arr, svc, y, "predictive", erl, tau=H, F=Fo, k=0.0, cooldown=0)
        rec(RUNGS[2], eps, N, w)
        N, w, _ = run_policy(arr, svc, y, "calibrated", erl, tau=H, F=Fo, eps=eps, eta=0.0, tstar=TSTAR)
        rec(HOLD[2], eps, N, w)
        N = np.array([erl(v) for v in y])
        rec(RUNGS[3], eps, N, direct(arr, svc, N))
        Nr = np.array([erl(v) for v in lam_step])
        rec(RUNGS[4], eps, Nr, direct(arr, svc, Nr))
        rec(RUNGS[5], eps, N, direct(arr_u, svc, N), a=arr_u)
        Ns = np.full(T, erl(n_eval / (T - t0)))
        rec(RUNGS[6], eps, Ns, direct(arr_s, svc_s, Ns), a=arr_s, s=svc_s)
    return rows


if __name__ == "__main__":
    n_seeds = int(sys.argv[1]) if len(sys.argv) > 1 else 5
    with Pool(4) as p:
        out = p.map(one, [(n, s) for n in TRACES for s in range(n_seeds)], chunksize=1)
    df = pd.DataFrame([r for rows in out for r in rows])
    df.to_csv(os.path.join(RES, "erlang_decomposition.csv"), index=False)
    pd.set_option("display.width", 250)
    for tg in (5.0, 1.0):
        d = df[df.target == tg]
        t = d.groupby(["rung", "trace"]).viol_pct.mean().unstack("trace")[list(TRACES)]
        t["mean"] = t.mean(axis=1)
        t["nodes"] = d.groupby("rung").mean_nodes.mean()
        print(f"\nSLA violation (%) at target {tg:g} %, mean over seeds")
        print(t.round(2).to_string())
