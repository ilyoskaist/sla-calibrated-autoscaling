"""Stage 2 summary tables and figures from results/stage2_runs.csv."""
import os
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from core import ROOT
from run_stage1 import TRACES
from run_stage1_final import NICE

RES = os.path.join(ROOT, "results")
df = pd.read_csv(os.path.join(RES, "stage2_runs.csv"))
order = list(TRACES)
pd.set_option("display.width", 250)
MAIN = "Calibrated: HW + Erlang C"


def cell(g, col="viol_pct", fmt="{:.2f} ± {:.2f}"):
    return fmt.format(g[col].mean(), g[col].std())


def target_table(fams, cv=1.0, col="viol_pct"):
    d = df[(df.cv == cv) & df.family.isin(fams) & df.target.notna()]
    t = d.groupby(["family", "trace", "target"]).apply(lambda g: cell(g, col), include_groups=False).unstack("target")
    return t.reindex(pd.MultiIndex.from_product([fams, order]))


def cost_at(target, cv=1.0):
    """Over-provisioning (%) each family needs for SLA violation = target (%).
    Swept families: log-linear interpolation along the knob; calibrated: run with eps = target."""
    out = {}
    d = df[df.cv == cv]
    for (fam, tr, seed), g in d.groupby(["family", "trace", "seed"]):
        if g.target.notna().any():
            g = g[np.isclose(g.target, target)]
            if "Calibrated" not in fam or g.empty:
                continue
            val = g.over_pct.iloc[0] if g.viol_pct.iloc[0] <= 1.25 * target else np.nan
        else:
            g = g[g.viol_pct > 0].sort_values("viol_pct")
            if len(g) < 2 or not (g.viol_pct.min() <= target <= g.viol_pct.max()):
                val = np.nan
            else:
                val = float(np.interp(np.log(target), np.log(g.viol_pct), g.over_pct))
        out.setdefault((fam, tr), []).append(val)
    t = pd.Series({k: (np.mean(v) if not np.isnan(v).any() else np.nan) for k, v in out.items()}).unstack()[order]
    t["mean"] = t.mean(axis=1, skipna=False)
    return t.sort_values("mean")


print("[A] Achieved job-level SLA violation (%) vs target, exponential service (mean ± sd over seeds)")
a = target_table([MAIN, "Uncalibrated: HW + Erlang C", "Uncalibrated: Oracle + Erlang C"])
print(a.to_string())
a.to_csv(os.path.join(RES, "stage2_tableA_calibration.csv"))

for tg in (5.0, 1.0):
    print(f"\n[B] Over-provisioning above ideal (%) needed for SLA violation = {tg} %  (NaN: not reachable)")
    b = cost_at(tg)
    print(b.round(1).to_string())
    b.to_csv(os.path.join(RES, f"stage2_tableB_cost_at_{tg:g}.csv"))

print("\n[C] Service-time variability: achieved violation (%) at target 5 %, by CV")
rows = {}
for fam in (MAIN, "Uncalibrated: HW + Erlang C"):
    for cv in (0.5, 1.0, 2.0):
        d = df[(df.family == fam) & (df.cv == cv) & np.isclose(df.target, 5.0)]
        rows[(fam, f"cv={cv:g}")] = d.groupby("trace").apply(
            lambda g: "{:.2f} / +{:.0f}".format(g.viol_pct.mean(), g.over_pct.mean()), include_groups=False)
c = pd.DataFrame(rows).T[order]
print(c.to_string())
c.to_csv(os.path.join(RES, "stage2_tableC_cv.csv"))

print("\n[D] Step size eta: achieved violation / over-provisioning at target 5 % and 1 % (cv = 1)")
rows = {}
for eta, fam in ((0.05, MAIN + " (eta=0.05)"), (0.1, MAIN), (0.25, MAIN + " (eta=0.25)"), (1.0, MAIN + " (eta=1.0)")):
    for tg in (5.0, 1.0):
        d = df[(df.family == fam) & (df.cv == 1.0) & np.isclose(df.target, tg)]
        rows[(f"eta={eta}", f"target {tg:g}%")] = d.groupby("trace").apply(
            lambda g: "{:.2f} / +{:.0f}".format(g.viol_pct.mean(), g.over_pct.mean()), include_groups=False)
dd = pd.DataFrame(rows).T[order]
print(dd.to_string())
dd.to_csv(os.path.join(RES, "stage2_tableD_eta.csv"))

# ---- figures
fig, axes = plt.subplots(1, 5, figsize=(22, 4.2))
fams = [("Reactive: utilisation", "tab:gray", "s"), ("Reactive: Erlang C", "tab:brown", "v"),
        ("Report rule: HW + U*=0.7", "tab:blue", "o"), ("Uncalibrated: HW + Erlang C", "tab:green", "^"),
        (MAIN, "tab:red", "D")]
d1 = df[df.cv == 1.0].groupby(["trace", "family", "knob"], as_index=False)[["viol_pct", "over_pct"]].mean()
for ax, name in zip(axes, order):
    for f, col, mk in fams:
        p = d1[(d1.trace == name) & (d1.family == f)].sort_values("over_pct")
        ax.plot(p.over_pct, p.viol_pct.clip(lower=0.01), marker=mk, color=col, ms=4, lw=1.2, label=f)
    ax.set_yscale("log")
    ax.set_ylim(0.05, 60)
    ax.set_xlim(0, 250)
    for tg in (1, 5):
        ax.axhline(tg, color="k", ls=":", lw=0.8)
    ax.set_title(NICE[name])
    ax.set_xlabel("Over-provisioning above ideal, %")
    ax.grid(alpha=0.3)
axes[0].set_ylabel("Jobs waiting > 1 min, %")
axes[0].legend(fontsize=8)
fig.tight_layout()
fig.savefig(os.path.join(RES, "figures", "stage2_frontier.png"), dpi=200)

fig, ax = plt.subplots(figsize=(5.2, 4.6))
for f, col, mk in ((MAIN, "tab:red", "D"), ("Uncalibrated: HW + Erlang C", "tab:green", "^"),
                   ("Uncalibrated: Oracle + Erlang C", "black", "x")):
    d = df[(df.cv == 1.0) & (df.family == f)].groupby(["trace", "target"], as_index=False).viol_pct.mean()
    for i, name in enumerate(order):
        p = d[d.trace == name]
        ax.plot(p.target, p.viol_pct, marker=mk, color=col, lw=0.8, ms=4, label=f if i == 0 else None)
ax.plot([0.7, 15], [0.7, 15], "k:", lw=0.8)
ax.set_xscale("log")
ax.set_yscale("log")
ax.set_xlabel("Target SLA violation, %")
ax.set_ylabel("Achieved SLA violation, %")
ax.legend(fontsize=8)
ax.grid(alpha=0.3)
fig.tight_layout()
fig.savefig(os.path.join(RES, "figures", "stage2_calibration.png"), dpi=200)
print("\nfigures saved")
