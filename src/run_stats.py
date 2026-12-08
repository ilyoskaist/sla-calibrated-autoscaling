"""Confidence intervals and paired comparisons for the stage 2 simulation and the testbed.

  [1] achieved SLA violation vs target: mean and 95 % t-interval over seeds, per trace
  [2] cost at equal SLA: per (trace, seed) the over-provisioning each family needs for the
      target violation rate, and the paired difference to the calibrated rule
      (95 % t-interval over seeds per trace; Wilcoxon signed-rank test over all trace-seed pairs)
  [3] testbed: per policy mean and 95 % t-interval over the runs; paired by seed against 'calibrated'
Usage: python run_stats.py [testbed results dir]
"""
import os
import sys
import numpy as np
import pandas as pd
from scipy import stats
from core import ROOT
from run_stage1 import TRACES

RES = os.path.join(ROOT, "results")
MAIN = "Calibrated: HW + Erlang C"
order = list(TRACES)
pd.set_option("display.width", 250)


def ci(x):
    """Half-width of the 95 % t-interval of the mean."""
    x = np.asarray(x, float)
    x = x[~np.isnan(x)]
    return np.nan if len(x) < 2 else stats.t.ppf(0.975, len(x) - 1) * x.std(ddof=1) / np.sqrt(len(x))


def pm(x, fmt="{:.2f} ± {:.2f}"):
    return fmt.format(np.nanmean(x), ci(x))


df = pd.read_csv(os.path.join(RES, "stage2_runs.csv"))
cf = pd.read_csv(os.path.join(RES, "stage2_conformal_runs.csv"))
cf = cf[cf.family != MAIN]
bf = os.path.join(RES, "stage2_bacc_runs.csv")                 # BACC's published control (run_stage2_bacc.py)
bf = pd.read_csv(bf) if os.path.exists(bf) else pd.DataFrame(columns=cf.columns)
bf = bf[bf.family != MAIN].drop(columns=["mean_level"], errors="ignore")
al = pd.concat([df, cf, bf], ignore_index=True)
al = al[al.cv == 1.0]
print(f"seeds: {al.seed.nunique()}")

# ---------------------------------------------------------------- [1]
fams = [MAIN, "Calibrated: Naive + Erlang C", "BACC control: HW + Erlang C", "SLO-paced conformal: HW + Erlang C", "ACI (alpha = eps): HW + Erlang C",
        "Uncalibrated + hold: HW + Erlang C", "Uncalibrated + hold: Naive + Erlang C", "Uncalibrated: HW + Erlang C"]
d = al[al.family.isin(fams) & al.target.isin([1.0, 5.0])]
t1 = d.groupby(["target", "family", "trace"]).viol_pct.apply(pm).unstack("trace")[order]
t1["all traces"] = d.groupby(["target", "family", "seed"]).viol_pct.mean().groupby(["target", "family"]).apply(pm)
t1 = t1.reindex([(tg, f) for tg in (5.0, 1.0) for f in fams])
print("\n[1] Achieved SLA violation, % (mean ± 95 % CI over seeds)")
print(t1.to_string())
t1.to_csv(os.path.join(RES, "stats_calibration_ci.csv"))


# ---------------------------------------------------------------- [2]
def cost_at(g, target):
    """Over-provisioning needed for `target` % violations by one family on one (trace, seed)."""
    if g.target.notna().any():                       # knob = SLA target: take the run with eps = target
        g = g[np.isclose(g.target, target)]
        return g.over_pct.iloc[0] if len(g) and g.viol_pct.iloc[0] <= 1.25 * target else np.nan
    g = g[g.viol_pct > 0].sort_values("viol_pct")    # swept knob: log-linear interpolation
    if len(g) < 2 or not (g.viol_pct.min() <= target <= g.viol_pct.max()):
        return np.nan
    return float(np.interp(np.log(target), np.log(g.viol_pct), g.over_pct))


rows = []
for (fam, tr, seed), g in al.groupby(["family", "trace", "seed"]):
    for tg in (5.0, 1.0):
        rows.append({"family": fam, "trace": tr, "seed": seed, "target": tg, "cost": cost_at(g, tg)})
c = pd.DataFrame(rows)
piv = c.pivot_table(index=["target", "trace", "seed"], columns="family", values="cost", dropna=False)
others = ["Reactive: utilisation", "Reactive: Erlang C", "Report rule: HW + Erlang C", "Report rule: Naive + Erlang C",
          "Report rule: HW + U*=0.7", "ACI swept: HW + Erlang C", "Calibrated: Naive + Erlang C",
          "Calibrated: Oracle + Erlang C", "BACC control: HW + Erlang C", "BACC control, c = 10"]
out = []
for tg in (5.0, 1.0):
    p = piv.loc[tg]
    for f in [MAIN] + others:
        if f not in p:
            continue
        diff = p[f] - p[MAIN]
        row = {"target": tg, "family": f, "cost, %": pm(p[f].groupby("seed").mean(), "{:.1f} ± {:.1f}"),
               "pairs": int(diff.notna().sum()), "of": len(diff)}
        if f != MAIN and diff.notna().sum() >= 6:
            x = diff.dropna()
            row["extra cost vs calibrated, pp"] = "{:+.1f} ± {:.1f}".format(x.mean(), ci(x))
            row["wins of calibrated"] = f"{int((x > 0).sum())}/{len(x)}"
            row["Wilcoxon p"] = "{:.2g}".format(stats.wilcoxon(x).pvalue)
            for tr in order:
                xt = diff.xs(tr, level="trace").dropna()
                row[tr] = "{:+.1f} ± {:.1f}".format(xt.mean(), ci(xt)) if len(xt) >= 3 else "n/a"
        out.append(row)
t2 = pd.DataFrame(out).set_index(["target", "family"])
print("\n[2] Over-provisioning needed for the same SLA; difference = family minus calibrated (positive: calibrated is cheaper)")
print("    'pairs': trace-seed combinations where both reach the target (cost of a family is averaged over those it reaches)")
print(t2.fillna("").to_string())
t2.to_csv(os.path.join(RES, "stats_cost_paired.csv"))

# ---------------------------------------------------------------- [3]
base = sys.argv[1] if len(sys.argv) > 1 else os.path.join(RES, "testbed_server_v2")
f = os.path.join(base, "summary.csv")
if os.path.exists(f):
    s = pd.read_csv(f)
    # paired by seed against the calibrated rule of the same run length (two-day or five-day runs)
    refs = {d: [p for p in ("calibrated_daily_5d",) if d == 5] + ["calibrated_daily", "calibrated"] for d in (2, 5)}
    days = {p: (5 if p.endswith("_5d") else 2) for p in set(s.policy)}
    out = []
    for pol, g in s.groupby("policy"):
        g = g.set_index("run")
        ref = next(p for p in refs[days[pol]] if p in set(s.policy))
        r = s[s.policy == ref].set_index("run")
        row = {"policy": pol, "days": days[pol], "runs": len(g), "violation, %": pm(g.viol_pct),
               "values": " ".join(f"{v:.2f}" for v in g.viol_pct),
               "last day, %": pm(g.viol_last_day_pct) if "viol_last_day_pct" in g else "",
               "nodes": pm(g.mean_nodes), "over-provisioning, %": pm(g.over_pct, "{:.1f} ± {:.1f}")}
        if pol != ref:
            dn = (g.mean_nodes - r.mean_nodes).dropna()
            row["reference"] = ref
            row["nodes minus reference"] = "{:+.2f} ± {:.2f}".format(dn.mean(), ci(dn))
        out.append(row)
    t3 = pd.DataFrame(out).set_index("policy")
    print(f"\n[3] Testbed ({os.path.basename(base)}), target 5 %: mean ± 95 % CI over runs (t-interval, wide with 3 runs)")
    print(t3.fillna("").to_string())
    t3.to_csv(os.path.join(RES, "stats_testbed_ci.csv"))
