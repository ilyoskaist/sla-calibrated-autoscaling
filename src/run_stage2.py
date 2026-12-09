"""Stage 2: job-level evaluation on real traces (FCFS multi-server queue).

SLA: P(W_q > 1 min) <= eps. Mean arrival rate 10 jobs/min, mean service 2 min
(offered load 20 nodes on average), start-up delay 15 min, 5-min control step.
Usage: python run_stage2.py [n_seeds]
"""
import itertools
import os
import sys
from multiprocessing import Pool
import numpy as np
import pandas as pd
from core import ROOT, M, fc_holt_winters, fc_naive, fc_sar, fc_oracle
from queue_sim import *
from run_stage1 import TRACES

# H: steps from a decision (end of step t) to its effect; a node requested at the end of step t
# serves from step t + H, i.e. after (H - 1) * 5 min = 15 min. Also the forecast horizon.
MU, TSTAR, RATE, H = 0.5, 1.0, 10.0, 4
ETA = 0.1          # calibration step size (sensitivity: 0.05, 0.25, 1.0)
EPS_GRID = (0.01, 0.02, 0.05, 0.10)
RES = os.path.join(ROOT, "results")


def util_fn(u):
    return lambda jobs: size_util(jobs / DT, MU, u)


def erl_fn(eps, cv2=1.0):
    cache = {}

    def f(jobs, mu=MU):
        key = (round(jobs, 1), round(mu, 3))
        if key not in cache:
            cache[key] = size_erlang(key[0] / DT, key[1], TSTAR, eps, cv2)
        return cache[key]
    return f


def one(args):
    name, seed, cv = args
    counts = pd.read_csv(os.path.join(ROOT, "data", "series", name + ".csv"))["count"].to_numpy(float)
    counts = counts[:len(counts) // 5 * 5]
    arr, svc = make_jobs(counts, RATE, 1 / MU, cv=cv, seed=seed)
    T = len(counts) // 5
    y = np.bincount((arr // DT).astype(int), minlength=T).astype(float)
    t0 = TRACES[name] * M
    fcs = {"HW": fc_holt_winters(y, H), "Naive": fc_naive(y, H), "SAR": fc_sar(y, H), "Oracle": fc_oracle(y, H)}
    fcs["Oracle"][-H:] = y[-H:]
    rows = []

    def rec(family, knob, N, w, **kw):
        rows.append({"trace": name, "seed": seed, "cv": cv, "family": family, "knob": knob,
                     **job_metrics(arr, svc, w, N, t0, TSTAR), **kw})

    peak = size_erlang(y[t0:].max() / DT, MU, TSTAR, 0.05)
    N, w, _ = run_policy(arr, svc, y, "static", None, static_n=peak)
    rec("Static (peak, hindsight)", peak, N, w)
    # reactive sizing from the current rate (HPA-like), swept over its knob
    for u in (0.4, 0.45, 0.5, 0.55, 0.6, 0.65, 0.7, 0.75, 0.8, 0.85, 0.9):
        N, w, _ = run_policy(arr, svc, y, "reactive", util_fn(u), tau=H)
        rec("Reactive: utilisation", u, N, w)
    for e in (0.001, 0.005, 0.02, 0.05, 0.2):
        N, w, _ = run_policy(arr, svc, y, "reactive", erl_fn(e), tau=H)
        rec("Reactive: Erlang C", e, N, w)
    # report rule (forecast + k*sigma, cooldown) with both sizing rules
    for k in (0, 0.5, 1, 1.5, 2, 3):
        N, w, _ = run_policy(arr, svc, y, "predictive", util_fn(0.7), tau=H, F=fcs["HW"], k=k)
        rec("Report rule: HW + U*=0.7", k, N, w)
        N, w, _ = run_policy(arr, svc, y, "predictive", erl_fn(0.05), tau=H, F=fcs["HW"], k=k)
        rec("Report rule: HW + Erlang C", k, N, w)
        N, w, _ = run_policy(arr, svc, y, "predictive", erl_fn(0.05), tau=H, F=fcs["Naive"], k=k)
        rec("Report rule: Naive + Erlang C", k, N, w)
    # calibrated rule: the knob IS the SLA target
    for e in EPS_GRID:
        for fc in ("HW", "Naive", "SAR", "Oracle"):
            N, w, _ = run_policy(arr, svc, y, "calibrated", erl_fn(e), tau=H, F=fcs[fc], eps=e, eta=ETA, tstar=TSTAR)
            rec(f"Calibrated: {fc} + Erlang C", e, N, w, target=100 * e)
        N, w, _ = run_policy(arr, svc, y, "calibrated", util_fn(0.7), tau=H, F=fcs["HW"], eps=e, eta=ETA, tstar=TSTAR)
        rec("Calibrated: HW + U*=0.7", e, N, w, target=100 * e)
        for eta in (0.05, 0.25, 1.0):
            N, w, _ = run_policy(arr, svc, y, "calibrated", erl_fn(e), tau=H, F=fcs["HW"], eps=e, eta=eta, tstar=TSTAR)
            rec(f"Calibrated: HW + Erlang C (eta={eta})", e, N, w, target=100 * e)
        # ablation: Erlang C sizing on the forecast with no calibration at all
        N, w, _ = run_policy(arr, svc, y, "predictive", erl_fn(e), tau=H, F=fcs["HW"], k=0.0, cooldown=0)
        rec("Uncalibrated: HW + Erlang C", e, N, w, target=100 * e)
        N, w, _ = run_policy(arr, svc, y, "predictive", erl_fn(e), tau=H, F=fcs["Oracle"], k=0.0, cooldown=0)
        rec("Uncalibrated: Oracle + Erlang C", e, N, w, target=100 * e)
        N, w, _ = run_policy(arr, svc, y, "predictive", erl_fn(e), tau=H, F=fcs["Naive"], k=0.0, cooldown=0)
        rec("Uncalibrated: Naive + Erlang C", e, N, w, target=100 * e)
        # same sizing with the scale-up/hold logic of the calibrated rule but no calibration (eta = 0)
        for fc in ("HW", "Naive", "Oracle"):
            N, w, _ = run_policy(arr, svc, y, "calibrated", erl_fn(e), tau=H, F=fcs[fc], eps=e, eta=0.0, tstar=TSTAR)
            rec(f"Uncalibrated + hold: {fc} + Erlang C", e, N, w, target=100 * e)
    return rows


if __name__ == "__main__":
    n_seeds = int(sys.argv[1]) if len(sys.argv) > 1 else 5
    jobs = [(n, s, cv) for n in TRACES for s in range(n_seeds) for cv in (1.0, 0.5, 2.0)]
    with Pool(4) as p:
        out = p.map(one, jobs, chunksize=1)
    df = pd.DataFrame([r for rows in out for r in rows])
    df.to_csv(os.path.join(RES, "stage2_runs.csv"), index=False)
    print(len(df), "rows")
