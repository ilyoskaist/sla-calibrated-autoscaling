"""Stage 3: sensitivity to the calibration step size eta and robustness to an
abrupt regime change (mean service time x1.5 in the middle of the evaluation
period), with and without online estimation of the mean service time.
Usage: python run_stage3_eta.py [n_seeds]
"""
import os
import sys
from multiprocessing import Pool
import numpy as np
import pandas as pd
from core import ROOT, M, fc_holt_winters
from queue_sim import *
from run_stage1 import TRACES
from run_stage2 import erl_fn, RATE, MU, TSTAR, H

ETAS = (0.025, 0.05, 0.1, 0.25, 0.5, 1.0)


def one(args):
    name, seed, shift_on = args
    counts = pd.read_csv(os.path.join(ROOT, "data", "series", name + ".csv"))["count"].to_numpy(float)
    counts = counts[:len(counts) // 5 * 5]
    T = len(counts) // 5
    t0 = TRACES[name] * M
    ts = (t0 + T) // 2                                  # step of the regime change
    arr, svc = make_jobs(counts, RATE, 1 / MU, seed=seed, shift=(ts * DT, 1.5) if shift_on else None)
    y = np.bincount((arr // DT).astype(int), minlength=T).astype(float)
    F = fc_holt_winters(y, H)
    day1 = (arr >= ts * DT) & (arr < (ts + M) * DT)
    later = arr >= (ts + M) * DT
    rows = []
    for eps in (0.01, 0.05):
        for eta in ETAS:
            for mu_online in (False, True):
                N, w, _ = run_policy(arr, svc, y, "calibrated", erl_fn(eps), tau=H, F=F, eps=eps, eta=eta,
                                     tstar=TSTAR, mu_online=mu_online)
                m = job_metrics(arr, svc, w, N, t0, TSTAR)
                rows.append({"trace": name, "seed": seed, "shift": shift_on, "target": 100 * eps, "eta": eta,
                             "mu_online": mu_online, "viol_pct": m["viol_pct"], "over_pct": m["over_pct"],
                             "viol_24h": 100 * (w[day1] > TSTAR).mean(), "viol_later": 100 * (w[later] > TSTAR).mean()})
    return rows


if __name__ == "__main__":
    n_seeds = int(sys.argv[1]) if len(sys.argv) > 1 else 3
    jobs = [(n, s, sh) for n in TRACES for s in range(n_seeds) for sh in (False, True)]
    with Pool(4) as p:
        out = p.map(one, jobs, chunksize=1)
    df = pd.DataFrame([r for rows in out for r in rows])
    df.to_csv(os.path.join(ROOT, "results", "stage3_eta.csv"), index=False)
    df["rel_err"] = (df.viol_pct / df.target - 1).abs() * 100
    pd.set_option("display.width", 250)
    for sh in (False, True):
        d = df[df["shift"] == sh]
        cols = ["viol_pct", "rel_err", "over_pct"] + (["viol_24h", "viol_later"] if sh else [])
        print("\nREGIME CHANGE (service time x1.5)" if sh else "\nNO REGIME CHANGE", "- mean over traces and seeds")
        print(d.groupby(["target", "mu_online", "eta"])[cols].mean().round(2).to_string())
