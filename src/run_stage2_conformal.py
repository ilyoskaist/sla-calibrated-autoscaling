"""Stage 2b: conformal baselines on the same jobs as run_stage2.py.

  ACI + Erlang C    forecast + conformal quantile of forecast errors; the miscoverage
                    level tracks a target alpha by coverage feedback (Gibbs & Candes 2021).
                    alpha is a free knob: nothing ties it to the waiting-time SLA.
  SLO-paced conformal + Erlang C
                    the level is paced by the observed SLA violation rate with asymmetric
                    steps (the recursion of BACC, Liu et al. 2026; our re-implementation).
Both use the scale-up/scale-down logic and the Erlang C sizing of the calibrated rule,
so only the calibration signal differs.
Usage: python run_stage2_conformal.py [n_seeds]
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

ALPHAS = (0.005, 0.01, 0.02, 0.05, 0.1, 0.2, 0.35, 0.5)


def one(args):
    name, seed, cv = args
    counts = pd.read_csv(os.path.join(ROOT, "data", "series", name + ".csv"))["count"].to_numpy(float)
    counts = counts[:len(counts) // 5 * 5]
    arr, svc = make_jobs(counts, RATE, 1 / MU, cv=cv, seed=seed)
    T = len(counts) // 5
    y = np.bincount((arr // DT).astype(int), minlength=T).astype(float)
    t0 = TRACES[name] * M
    F = fc_holt_winters(y, H)
    rows = []

    def rec(family, knob, N, w, **kw):
        rows.append({"trace": name, "seed": seed, "cv": cv, "family": family, "knob": knob,
                     **job_metrics(arr, svc, w, N, t0, TSTAR), **kw})

    for e in EPS_GRID:
        kw = dict(tau=H, F=F, eps=e, tstar=TSTAR)
        N, w, _ = run_policy(arr, svc, y, "calibrated", erl_fn(e), eta=ETA, **kw)
        rec("Calibrated: HW + Erlang C", e, N, w, target=100 * e)
        N, w, _ = run_policy(arr, svc, y, "conformal", erl_fn(e), conf={"mode": "pace"}, **kw)
        rec("SLO-paced conformal: HW + Erlang C", e, N, w, target=100 * e)
        N, w, _ = run_policy(arr, svc, y, "conformal", erl_fn(e), conf={"mode": "pace", "up": 0.2}, **kw)
        rec("SLO-paced conformal (symmetric 0.2)", e, N, w, target=100 * e)
        # ACI with the natural choice alpha = eps (target column set) ...
        N, w, _ = run_policy(arr, svc, y, "conformal", erl_fn(e), conf={"mode": "aci", "alpha": e}, **kw)
        rec("ACI (alpha = eps): HW + Erlang C", e, N, w, target=100 * e)
    # ... and swept over alpha as a tunable family (Erlang C sized for 5 %)
    for a in ALPHAS:
        N, w, _ = run_policy(arr, svc, y, "conformal", erl_fn(0.05), tau=H, F=F, eps=0.05, tstar=TSTAR,
                             conf={"mode": "aci", "alpha": a})
        rec("ACI swept: HW + Erlang C", a, N, w)
    return rows


if __name__ == "__main__":
    n_seeds = int(sys.argv[1]) if len(sys.argv) > 1 else 5
    jobs = [(n, s, cv) for n in TRACES for s in range(n_seeds) for cv in (1.0, 0.5, 2.0)]
    with Pool(4) as p:
        out = p.map(one, jobs, chunksize=1)
    df = pd.DataFrame([r for rows in out for r in rows])
    df.to_csv(os.path.join(RES, "stage2_conformal_runs.csv"), index=False)
    pd.set_option("display.width", 250)
    d = df[(df.cv == 1.0) & df.target.notna()]
    print("Achieved violation (%) / over-provisioning (%), cv = 1, mean over seeds")
    t = d.groupby(["family", "trace", "target"]).apply(
        lambda g: "{:.2f} / +{:.0f}".format(g.viol_pct.mean(), g.over_pct.mean()), include_groups=False).unstack("target")
    print(t.to_string())
    s = df[(df.cv == 1.0) & df.target.isna()]
    print("\nACI swept over alpha (cv = 1): violation % / over %")
    print(s.groupby(["trace", "knob"]).apply(
        lambda g: "{:.2f} / +{:.0f}".format(g.viol_pct.mean(), g.over_pct.mean()), include_groups=False).unstack("knob").to_string())
