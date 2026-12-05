"""Stage 1 summary: tables and figures for the trace-driven comparison.

Compared families
  * Static, reactive threshold, Kubernetes-HPA target tracking
  * Report rule (4.10): N = ceil((yhat + k*sigma)/(mu*U*)), 3-step cooldown
  * Calibrated rule: reserve tuned online to a target SLA-violation rate eps
Each tunable family is swept over its knobs; the calibrated rule is ALSO reported
untuned (eps = target, eta = 1), which is how it would be used in practice.
"""
import itertools
import os
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from core import *
from run_stage1 import TRACES, H, MU, RES, light_forecasts, heavy_forecasts

FIG = os.path.join(RES, "figures")
os.makedirs(FIG, exist_ok=True)
NICE = {"azure_functions_all": "Azure Functions (all)", "azure_functions_http": "Azure Functions (HTTP)",
        "azure_llm_conv": "Azure LLM (chat)", "azure_llm_code": "Azure LLM (code)",
        "google2011_jobs": "Google cluster (jobs)"}
EPS = (0.0025, 0.005, 0.01, 0.02, 0.05, 0.10)
TARGET = 1.0     # % SLA-violation budget used in the headline table


def run(name, td, scale=40.0):
    y = load_trace(name, mean_load=scale)
    ev = slice(td * M, len(y) - H)
    ideal = y[ev].sum() / MU * (5 / 60) * 0.192
    pts, acc, calib = [], [], []

    def rec(family, cfg, N, **extra):
        m = metrics(y, N, mu=MU, sl=ev)
        pts.append({"trace": name, "family": family, "cfg": cfg, "sla": m["sla_viol_pct"],
                    "over": m["cost_usd"] / ideal * 100 - 100,
                    "actions": int((np.diff(N[ev]) != 0).sum()), **extra})

    for u in np.round(np.arange(0.30, 1.001, 0.025), 3):
        rec("HPA target tracking", f"U*={u}", simulate(y, "hpa", mu=MU, tau=H, ustar=u)[0])
    for umax, ratio in itertools.product(np.round(np.arange(0.4, 1.0, 0.05), 2), (0.5, 0.7)):
        rec("Reactive threshold", f"Umax={umax}",
            simulate(y, "reactive", mu=MU, tau=H, reactive_kw=dict(umax=umax, umin=umax * ratio))[0])
    fcs, _ = light_forecasts(y, H, td)
    fcs.update(heavy_forecasts(name, y, H, td))
    for label, F in fcs.items():
        sig = rolling_sigma(forecast_errors(y, F, H))
        if label != "Oracle":
            acc.append({"trace": name, "forecaster": label, **accuracy(y, F, H, ev)})
        for u, k in itertools.product((0.5, 0.6, 0.7, 0.8, 0.9, 1.0), (0, 0.5, 1, 1.5, 2, 3)):
            rec(f"Report rule: {label}", f"U*={u},k={k}",
                simulate(y, "predictive", mu=MU, tau=H, ustar=u, F=F, sigma=sig, k=k)[0])
        for eps in EPS:
            N = simulate_calibrated(y, F, sig, eps=eps, eta=1.0, mu=MU, tau=H, feedback="capacity")[0]
            rec(f"Calibrated: {label}", f"eps={eps}", N, eps=eps * 100)
    return pd.DataFrame(pts), pd.DataFrame(acc)


def best_at(df, limit):
    ok = df[df.sla <= limit]
    return ok.loc[ok.groupby(["trace", "family"])["over"].idxmin()].pivot(
        index="family", columns="trace", values="over")


def pareto(d):
    d = d.sort_values(["over", "sla"])
    keep, best = [], np.inf
    for _, r in d.iterrows():
        if r.sla < best:
            keep.append(r)
            best = r.sla
    return pd.DataFrame(keep)


if __name__ == "__main__":
    res = [run(n, td) for n, td in TRACES.items()]
    pts = pd.concat([r[0] for r in res], ignore_index=True)
    acc = pd.concat([r[1] for r in res], ignore_index=True)
    pts.to_csv(os.path.join(RES, "stage1_points.csv"), index=False)
    acc.to_csv(os.path.join(RES, "stage1_accuracy.csv"), index=False)
    pd.set_option("display.width", 250)
    order = list(TRACES)

    print("\n[A] Forecast accuracy, WAPE % (15-min horizon)")
    print(acc.pivot(index="forecaster", columns="trace", values="wape")[order].round(2).to_string())

    print(f"\n[B] Over-provisioning above ideal (%), cheapest configuration with SLA violation <= {TARGET} %")
    b = best_at(pts, TARGET)[order]
    b["mean"] = b.mean(axis=1, skipna=False)
    print(b.sort_values("mean").round(1).to_string())
    b.to_csv(os.path.join(RES, "stage1_tableB.csv"))

    print("\n[C] Calibrated rule used untuned: achieved SLA violation % / over-provisioning % per target eps")
    c = pts[pts.family == "Calibrated: Holt-Winters"].copy()
    c["cell"] = c.sla.map("{:.2f}".format) + " / +" + c.over.map("{:.0f}".format)
    print(c.pivot(index="trace", columns="eps", values="cell").loc[order].to_string())
    cal = pts[pts.family.str.startswith("Calibrated") & ~pts.family.str.contains("Oracle")]
    print("\n    mean |achieved - target| over all forecasters and traces, by eps (%):")
    print((cal.sla - cal.eps).abs().groupby(cal.eps).mean().round(2).to_string())

    # ---- figures
    fig, axes = plt.subplots(1, 5, figsize=(22, 4.2))
    fams = [("HPA target tracking", "tab:gray", "s"), ("Reactive threshold", "tab:brown", "v"),
            ("Report rule: Holt-Winters", "tab:blue", "o"), ("Calibrated: Holt-Winters", "tab:red", "D"),
            ("Calibrated: Oracle", "black", "x")]
    for ax, name in zip(axes, order):
        for f, col, mk in fams:
            p = pareto(pts[(pts.trace == name) & (pts.family == f)])
            ax.plot(p.over, p.sla, marker=mk, color=col, ms=4, lw=1.2, label=f)
        ax.set_yscale("symlog", linthresh=0.1)
        ax.set_ylim(-0.02, 30)
        ax.axhline(TARGET, color="k", ls=":", lw=0.8)
        ax.set_title(NICE[name])
        ax.set_xlabel("Over-provisioning cost above ideal, %")
        ax.grid(alpha=0.3)
    axes[0].set_ylabel("SLA violation, % of intervals")
    axes[0].legend(fontsize=8)
    fig.tight_layout()
    fig.savefig(os.path.join(FIG, "stage1_pareto.png"), dpi=200)

    fig, axes = plt.subplots(5, 1, figsize=(12, 10))
    for ax, name in zip(axes, order):
        y = load_trace(name)
        ax.plot(np.arange(len(y)) / M, y, lw=0.6)
        ax.axvline(TRACES[name], color="r", ls="--", lw=0.8)
        ax.set_ylabel("load")
        ax.set_title(NICE[name], fontsize=10, loc="left")
    axes[-1].set_xlabel("day")
    fig.tight_layout()
    fig.savefig(os.path.join(FIG, "stage1_traces.png"), dpi=200)
    print("\nfigures saved to", FIG)
