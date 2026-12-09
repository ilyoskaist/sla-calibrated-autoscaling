"""Stage 2c: BACC's full risk-tolerance control (arXiv:2606.20575v2) on the same jobs as stage 2.

The earlier SLO-paced baseline (run_stage2_conformal.py) re-implemented only the pacing recursion,
with our own window and bounds. This script uses the published configuration: ratio scores with
a 12-hour history, pacing with a 24-hour rolling window, bounds [0.2 eps, 0.9], steps 1.0 / 0.2,
the remaining-budget ceiling over the evaluation period and a_cal_min = 0.1 eps. Sizing is Erlang C
and the scale-up/scale-down logic is that of the calibrated rule, so only the calibration differs.
The score constant c is not given in the paper; c = 1 job per step, with c = 10 and c = 50 as checks.
Usage: python run_stage2_bacc.py [n_seeds]   ->  results/stage2_bacc_runs.csv
"""
import os
import sys
from multiprocessing import Pool
import numpy as np
import pandas as pd
from core import ROOT, M, fc_holt_winters
from queue_sim import *
from run_stage1 import TRACES
from run_stage2 import MU, TSTAR, RATE, H, ETA, EPS_GRID, RES, erl_fn


def one(args):
    name, seed = args
    counts = pd.read_csv(os.path.join(ROOT, "data", "series", name + ".csv"))["count"].to_numpy(float)
    counts = counts[:len(counts) // 5 * 5]
    arr, svc = make_jobs(counts, RATE, 1 / MU, seed=seed)
    T = len(counts) // 5
    y = np.bincount((arr // DT).astype(int), minlength=T).astype(float)
    t0 = TRACES[name] * M
    F = fc_holt_winters(y, H)
    rows = []
    for e in EPS_GRID:
        kw = dict(tau=H, F=F, eps=e, tstar=TSTAR)
        runs = [("Calibrated: HW + Erlang C", None),
                ("BACC control: HW + Erlang C", {"mode": "bacc", "t0": t0}),
                ("BACC control, c = 10", {"mode": "bacc", "t0": t0, "c": 10.0}),
                ("BACC control, c = 50", {"mode": "bacc", "t0": t0, "c": 50.0}),
                ("BACC control, no ceiling", {"mode": "bacc", "t0": t0, "ceiling": False})]
        for fam, conf in runs:
            if conf is None:
                N, w, R = run_policy(arr, svc, y, "calibrated", erl_fn(e), eta=ETA, **kw)
            else:
                N, w, R = run_policy(arr, svc, y, "conformal", erl_fn(e), conf=conf, **kw)
            rows.append({"trace": name, "seed": seed, "cv": 1.0, "family": fam, "knob": e, "target": 100 * e,
                         "mean_level": float(np.nanmean(R[t0:])) if conf else np.nan,
                         **job_metrics(arr, svc, w, N, t0, TSTAR)})
    return rows


if __name__ == "__main__":
    n_seeds = int(sys.argv[1]) if len(sys.argv) > 1 else 10
    jobs = [(n, s) for n in TRACES for s in range(n_seeds)]
    with Pool(4) as p:
        out = p.map(one, jobs, chunksize=1)
    df = pd.DataFrame([r for rows in out for r in rows])
    df.to_csv(os.path.join(RES, "stage2_bacc_runs.csv"), index=False)
    pd.set_option("display.width", 250)
    t = df.groupby(["family", "target", "trace"]).apply(
        lambda g: "{:.2f} / {:.1f}".format(g.viol_pct.mean(), g.over_pct.mean()), include_groups=False).unstack("trace")
    print("late jobs % / over-provisioning %, mean over seeds\n", t.to_string())
    a = df.groupby(["family", "target"])[["viol_pct", "over_pct", "mean_level"]].mean().round(3)
    print(a.to_string())
