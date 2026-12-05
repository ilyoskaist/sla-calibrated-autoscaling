"""Summarise testbed runs and compare them with the simulator on the same job list.

Usage: python analyze.py [results/testbed]
"""
import json
import os
import sys
import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "src"))
from core import M, fc_holt_winters                                  # noqa: E402
from queue_sim import run_policy, job_metrics, size_erlang, size_util, DT   # noqa: E402
import run_testbed as tb                                              # noqa: E402

WARM = 60          # control steps (5 min) dropped at the start of every run


def measured(d):
    jobs = pd.read_csv(os.path.join(d, "jobs.csv"))
    steps = pd.read_csv(os.path.join(d, "steps.csv"))
    meta = json.load(open(os.path.join(d, "meta.json")))
    t_end = (steps.k.max() + 1) * tb.STEP
    j = jobs[(jobs.arr >= WARM * tb.STEP) & (jobs.arr < t_end)]
    w = (j.start - j.arr).fillna(np.inf)
    busy = (j.end - j.start).sum()
    node_s = steps[steps.k >= WARM].active.sum() * tb.STEP
    b = np.array(meta["boot_times"]) if meta["boot_times"] else np.array([np.nan])
    return meta, {
        "jobs": len(j), "viol_pct": 100 * (w > tb.TSTAR).mean(), "mean_wait_s": w[np.isfinite(w)].mean(),
        "p99_wait_s": np.percentile(w[np.isfinite(w)], 99), "over_pct": 100 * node_s / busy - 100,
        "mean_nodes": steps[steps.k >= WARM].active.mean(), "max_nodes": steps.active.max(),
        "svc_ratio": ((j.end - j.start) / j.nominal_svc).median(), "boot_p50_s": np.nanmedian(b),
        "boot_p95_s": np.nanpercentile(b, 95), "unfinished": int(j.end.isna().sum()),
    }


def simulated(meta):
    arr, svc = tb.build_jobs(meta["days"])
    T = (meta["days"] + 1) * M
    y = np.bincount((arr // DT).astype(int), minlength=T).astype(float)
    F = fc_holt_winters(y, tb.TAU)
    eps, mu0 = meta["eps"], 1.0 / tb.MEAN_SVC
    erl = lambda jobs, mu=mu0: size_erlang(max(jobs, 0.0) / DT, mu, tb.TSTAR, eps)
    if meta["policy"] == "calibrated":
        N, w, _ = run_policy(arr, svc, y, "calibrated", erl, tau=tb.TAU, F=F, eps=eps, eta=tb.ETA,
                             tstar=tb.TSTAR, mu_online=True, mu_alpha=tb.MU_ALPHA)
    elif meta["policy"] == "uncalibrated":
        N, w, _ = run_policy(arr, svc, y, "predictive", erl, tau=tb.TAU, F=F, k=0.0, cooldown=0)
    else:
        N, w, _ = run_policy(arr, svc, y, "reactive", lambda jobs: size_util(jobs / DT, mu0, meta.get("reactive_u", 0.7)), tau=tb.TAU)
    m = job_metrics(arr, svc, w, N, M + WARM, tb.TSTAR)
    return {"sim_viol_pct": m["viol_pct"], "sim_over_pct": m["over_pct"], "sim_mean_nodes": N[M + WARM:].mean()}


if __name__ == "__main__":
    base = sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, "..", "results", "testbed")
    rows = []
    for name in sorted(os.listdir(base)):
        d = os.path.join(base, name)
        if os.path.exists(os.path.join(d, "meta.json")):
            meta, m = measured(d)
            rows.append({"policy": name, "target_pct": 100 * meta["eps"], **m, **simulated(meta)})
    df = pd.DataFrame(rows).set_index("policy")
    df.to_csv(os.path.join(base, "summary.csv"))
    pd.set_option("display.width", 250)
    print(df.round(2).T.to_string())
