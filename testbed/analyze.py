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
    warm = min(WARM, len(steps) // 5)              # short smoke runs keep most of their steps
    j = jobs[(jobs.arr >= warm * tb.STEP) & (jobs.arr < t_end)]
    w = (j.start - j.arr).fillna(np.inf)
    busy = (j.end - j.start).sum()
    node_s = steps[steps.k >= warm].active.sum() * tb.STEP
    b = np.array(meta["boot_times"]) if meta["boot_times"] else np.array([np.nan])
    return meta, {
        "jobs": len(j), "viol_pct": 100 * (w > tb.TSTAR).mean(), "mean_wait_s": w[np.isfinite(w)].mean(),
        "p99_wait_s": np.percentile(w[np.isfinite(w)], 99), "over_pct": 100 * node_s / busy - 100,
        "mean_nodes": steps[steps.k >= warm].active.mean(), "max_nodes": steps.active.max(),
        "svc_ratio": ((j.end - j.start) / j.nominal_svc).median(), "boot_p50_s": np.nanmedian(b),
        "boot_p95_s": np.nanpercentile(b, 95), "unfinished": int(j.end.isna().sum()),
        "workers_added": int(steps.added.sum()),
        # late fraction on the last day of the run, and day by day (the first day excludes the warm-up)
        "viol_last_day_pct": 100 * (w > tb.TSTAR)[j.arr >= t_end - M * tb.STEP].mean(),
        "viol_by_day": " ".join(f"{100 * (w > tb.TSTAR)[(j.arr // (M * tb.STEP)) == d].mean():.2f}"
                                for d in range(int(np.ceil(t_end / (M * tb.STEP))))),
        # share of jobs that were the first one on a fresh worker and broke the SLA
        "viol_first_job_pct": (100 * ((w > tb.TSTAR) & ~j.host.duplicated() & (j.host != "")).mean()
                               if "host" in j and j.host.notna().any() else np.nan),
    }


def simulated(meta):
    arr, svc = tb.build_jobs(meta["days"], seed=meta.get("seed", 0), rate=meta.get("rate", 1.8),
                             trace=meta.get("trace", "azure_llm_conv"))
    T = (meta["days"] + 1) * M
    y = np.bincount((arr // DT).astype(int), minlength=T).astype(float)
    F = fc_holt_winters(y, tb.TAU)
    eps, mu0 = meta["eps"], 1.0 / tb.MEAN_SVC
    erl = lambda jobs, mu=mu0: size_erlang(max(jobs, 0.0) / DT, mu, tb.TSTAR, eps)
    if meta["policy"] == "calibrated":
        N, w, _ = run_policy(arr, svc, y, "calibrated", erl, tau=tb.TAU, cluster_tau=tb.TAU + 1, F=F, eps=eps, eta=tb.ETA,
                             tstar=tb.TSTAR, mu_online=True, mu_alpha=tb.MU_ALPHA,
                             scale_every=meta.get("scale_every", 1))
    elif meta["policy"] == "uncalibrated_hold":       # eta = 0: no calibration, same scale-up/hold logic
        N, w, _ = run_policy(arr, svc, y, "calibrated", erl, tau=tb.TAU, cluster_tau=tb.TAU + 1, F=F, eps=eps, eta=0.0, tstar=tb.TSTAR)
    elif meta["policy"] == "uncalibrated":
        N, w, _ = run_policy(arr, svc, y, "predictive", erl, tau=tb.TAU, cluster_tau=tb.TAU + 1, F=F, k=0.0, cooldown=0)
    else:
        N, w, _ = run_policy(arr, svc, y, "reactive", lambda jobs: size_util(jobs / DT, mu0, meta.get("reactive_u", 0.7)), tau=tb.TAU, cluster_tau=tb.TAU + 1)
    m = job_metrics(arr, svc, w, N, M + WARM, tb.TSTAR)
    return {"sim_viol_pct": m["viol_pct"], "sim_over_pct": m["over_pct"], "sim_mean_nodes": N[M + WARM:].mean()}


if __name__ == "__main__":
    base = sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, "..", "results", "testbed")
    rows = []
    for root, _, files in sorted(os.walk(base)):
        if "meta.json" in files and "jobs.csv" in files:
            meta, m = measured(root)
            rel = os.path.relpath(root, base).split(os.sep)
            rows.append({"policy": rel[0], "run": rel[1] if len(rel) > 1 else "-",
                         "target_pct": 100 * meta["eps"], **m, **simulated(meta)})
    df = pd.DataFrame(rows)
    df.to_csv(os.path.join(base, "summary.csv"), index=False)
    pd.set_option("display.width", 250)
    cols = ["viol_pct", "sim_viol_pct", "mean_nodes", "sim_mean_nodes", "over_pct", "mean_wait_s",
            "viol_last_day_pct", "p99_wait_s", "max_nodes", "svc_ratio", "boot_p50_s", "boot_p95_s", "workers_added",
            "viol_first_job_pct"]
    g = df.groupby("policy")
    out = g[cols].mean().round(2)
    out.insert(0, "runs", g.size())
    out.insert(2, "viol_sd", g["viol_pct"].std().round(2))
    print(out.T.to_string())
    out.to_csv(os.path.join(base, "summary_by_policy.csv"))
