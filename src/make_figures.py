"""Figures of the paper (paper/figures/fig*.png and .pdf) from the result files.

Usage: python make_figures.py
"""
import json
import os
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from core import ROOT, M, fc_holt_winters
from queue_sim import run_policy, make_jobs, DT
from run_stage1 import TRACES
from run_stage2 import erl_fn, RATE, MU, TSTAR, H, ETA

RES = os.path.join(ROOT, "results")
OUT = os.path.join(ROOT, "paper", "figures")
os.makedirs(OUT, exist_ok=True)
order = list(TRACES)
NICE = {"azure_functions_all": "Azure Functions (all)", "azure_functions_http": "Azure Functions (HTTP)",
        "azure_llm_conv": "Azure LLM (conversation)", "azure_llm_code": "Azure LLM (code)",
        "google2011_jobs": "Google cluster (jobs)"}
# categorical colours in fixed order; every series also has its own marker and line style
BLUE, ORANGE, AQUA, YELLOW, MAGENTA = "#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac"
INK, INK2, GRID, AXIS = "#191919", "#666666", "#e7e7e7", "#c2c2c2"
plt.rcParams.update({
    "font.size": 9, "axes.titlesize": 9.5, "axes.labelsize": 9, "legend.fontsize": 8.5,
    "xtick.labelsize": 8.5, "ytick.labelsize": 8.5, "axes.edgecolor": AXIS, "axes.labelcolor": INK2,
    "xtick.color": INK2, "ytick.color": INK2, "text.color": INK, "axes.titlecolor": INK,
    "axes.spines.top": False, "axes.spines.right": False, "axes.grid": True, "grid.color": GRID,
    "grid.linewidth": 0.7, "axes.axisbelow": True, "lines.linewidth": 1.8, "lines.markersize": 5.5,
    "legend.frameon": False, "savefig.dpi": 300, "savefig.bbox": "tight", "pdf.fonttype": 42,
})


def save(fig, name):
    for ext in ("png", "pdf"):
        fig.savefig(os.path.join(OUT, f"{name}.{ext}"))
    plt.close(fig)
    print("saved", name)


def target_line(ax, v, horizontal=True):
    (ax.axhline if horizontal else ax.axvline)(v, color=INK2, lw=1.0, ls=(0, (4, 3)), zorder=1)


# ------------------------------------------------------------------ Fig. 2
def fig_decomposition():
    d = pd.read_csv(os.path.join(RES, "erlang_decomposition.csv"))
    rungs = [("1 forecast, start-up", "Forecast, start-up delay,\nimmediate release"),
             ("1h forecast, start-up, hold", "Forecast, start-up delay,\nhold"),
             ("2 forecast, instant", "Forecast, no delay"),
             ("3 oracle, start-up", "Oracle, start-up delay,\nimmediate release"),
             ("3h oracle, start-up, hold", "Oracle, start-up delay,\nhold"),
             ("4 oracle, instant", "Oracle, no delay"),
             ("5 oracle rate", "Oracle rate (expected count),\nno delay"),
             ("6 smooth within step", "Oracle, no delay,\narrivals smoothed within step"),
             ("7 stationary", "Stationary Poisson arrivals")]
    fig, axes = plt.subplots(1, 2, figsize=(7.2, 4.7), sharey=True)
    for ax, tg in zip(axes, (5.0, 1.0)):
        m = d[d.target == tg].groupby(["rung", "trace"]).viol_pct.mean().groupby("rung").mean()
        v = [m[r] for r, _ in rungs][::-1]
        ypos = np.arange(len(v))
        ax.barh(ypos, v, height=0.62, color=BLUE, zorder=2)
        for y_, x_ in zip(ypos, v):
            ax.text(x_ + max(v) * 0.015, y_, f"{x_:.1f}" if x_ >= 1 else f"{x_:.2f}", va="center", fontsize=8.5,
                    zorder=4, bbox=dict(facecolor="white", edgecolor="none", pad=1.2))
        target_line(ax, tg, horizontal=False)
        ax.text(tg, len(v) - 0.42, f" target {tg:g} %", color=INK2, fontsize=8, va="bottom")
        ax.set_xlim(0, max(v) * 1.13)
        ax.set_ylim(-0.6, len(v) - 0.1)
        ax.set_yticks(ypos)
        ax.set_yticklabels([lab for _, lab in rungs][::-1])
        ax.grid(axis="y", visible=False)
        ax.set_xlabel("Late jobs, % (mean over five traces)")
        ax.set_title(f"Erlang C sized for {tg:g} % late jobs", loc="left")
    fig.tight_layout()
    save(fig, "fig2_decomposition")


# ------------------------------------------------------------------ Fig. 3
def fig_calibration():
    a = pd.read_csv(os.path.join(RES, "stage2_runs.csv"))
    c = pd.read_csv(os.path.join(RES, "stage2_conformal_runs.csv"))
    d = pd.concat([a, c[c.family != "Calibrated: HW + Erlang C"]])
    d = d[(d.cv == 1.0) & d.target.notna()]
    fams = [("Calibrated: HW + Erlang C", "Calibrated reserve (this paper)", BLUE, "o", "-"),
            ("SLO-paced conformal: HW + Erlang C", "SLO-paced conformal level", ORANGE, "s", "--"),
            ("ACI (alpha = eps): HW + Erlang C", r"ACI, $\alpha=\varepsilon$", AQUA, "^", "-."),
            ("Uncalibrated + hold: HW + Erlang C", "No calibration", MAGENTA, "D", ":")]
    fig, ax = plt.subplots(figsize=(4.6, 4.2))
    ax.plot([0.5, 20], [0.5, 20], color=INK2, lw=1.0, ls=(0, (4, 3)), zorder=1, label="target met exactly")
    for f, lab, col, mk, ls in fams:
        g = d[d.family == f].groupby(["target", "trace"]).viol_pct.mean().unstack("trace")
        ax.fill_between(g.index, g.min(axis=1), g.max(axis=1), color=col, alpha=0.16, lw=0, zorder=2)
        ax.plot(g.index, g.mean(axis=1), color=col, marker=mk, ls=ls, label=lab, zorder=3,
                lw=2.4 if col == BLUE else 1.8)
    ax.set_xscale("log")
    ax.set_yscale("log")
    ax.set_xticks([1, 2, 5, 10])
    ax.set_xticklabels(["1", "2", "5", "10"])
    ax.set_yticks([0.01, 0.1, 1, 10])
    ax.set_yticklabels(["0.01", "0.1", "1", "10"])
    ax.set_xlim(0.85, 12)
    ax.set_ylim(0.004, 40)
    ax.set_xlabel("Target late jobs, %")
    ax.set_ylabel("Achieved late jobs, %")
    ax.legend(loc="lower right")
    ax.set_title("Mean over five traces; bands: range across traces", loc="left", fontsize=8.5, color=INK2)
    fig.tight_layout()
    save(fig, "fig3_calibration")


# ------------------------------------------------------------------ Fig. 4
def fig_frontier():
    a = pd.read_csv(os.path.join(RES, "stage2_runs.csv"))
    c = pd.read_csv(os.path.join(RES, "stage2_conformal_runs.csv"))
    d = pd.concat([a, c[c.family != "Calibrated: HW + Erlang C"]])
    d = d[d.cv == 1.0].groupby(["trace", "family", "knob"], as_index=False)[["viol_pct", "over_pct"]].mean()
    fams = [("Reactive: utilisation", "Reactive, utilisation target", MAGENTA, "D", ":"),
            ("Report rule: HW + Erlang C", r"Forecast + $k\sigma$, Erlang C", YELLOW, "v", "-."),
            ("ACI swept: HW + Erlang C", r"ACI, swept $\alpha$", AQUA, "^", "-."),
            ("SLO-paced conformal: HW + Erlang C", "SLO-paced conformal level", ORANGE, "s", "--"),
            ("Calibrated: HW + Erlang C", "Calibrated reserve (this paper)", BLUE, "o", "-")]
    fig, axes = plt.subplots(2, 3, figsize=(7.4, 5.2))
    axes = axes.ravel()
    for ax, name in zip(axes, order):
        for f, lab, col, mk, ls in fams:
            p = d[(d.trace == name) & (d.family == f)].sort_values("over_pct")
            ax.plot(p.over_pct, p.viol_pct.clip(lower=0.02), color=col, marker=mk, ls=ls, label=lab,
                    lw=2.2 if col == BLUE else 1.5, ms=4.5, zorder=3 if col == BLUE else 2)
        for tg in (1, 5):
            target_line(ax, tg)
        ax.set_yscale("log")
        ax.set_ylim(0.08, 60)
        ax.set_yticks([0.1, 1, 10])
        ax.set_yticklabels(["0.1", "1", "10"])
        ax.set_xlim(0, 200 if name == "google2011_jobs" else 110)
        ax.set_title(NICE[name], loc="left")
    for ax in axes[3:5]:
        ax.set_xlabel("Over-provisioning above ideal, %")
    axes[2].set_xlabel("Over-provisioning above ideal, %")
    for ax in (axes[0], axes[3]):
        ax.set_ylabel("Late jobs, %")
    axes[5].axis("off")
    h, l = axes[0].get_legend_handles_labels()
    axes[5].legend(h[::-1], l[::-1], loc="center left", handlelength=3.2)
    axes[5].text(0.02, 0.06, "dashed lines: 1 % and 5 % targets", transform=axes[5].transAxes, color=INK2, fontsize=8)
    fig.tight_layout()
    save(fig, "fig4_frontier")


# ------------------------------------------------------------------ Fig. 5
def fig_regime_change(name="azure_functions_all", seed=0, eps=0.05):
    counts = pd.read_csv(os.path.join(ROOT, "data", "series", name + ".csv"))["count"].to_numpy(float)
    counts = counts[:len(counts) // 5 * 5]
    T = len(counts) // 5
    t0 = TRACES[name] * M
    ts = (t0 + T) // 2
    arr, svc = make_jobs(counts, RATE, 1 / MU, seed=seed, shift=(ts * DT, 1.5))
    y = np.bincount((arr // DT).astype(int), minlength=T).astype(float)
    F = fc_holt_winters(y, H)
    step = np.minimum((arr // DT).astype(int), T - 1)
    win = 72                                                    # 6 hours
    days = (np.arange(T) - ts) / M
    sel = (days >= -2) & (days <= 3)
    fig, axes = plt.subplots(2, 1, figsize=(6.2, 4.6), sharex=True, gridspec_kw={"height_ratios": [1.25, 1]})
    for mu_online, lab, col, ls in ((True, "with online service-time estimate", BLUE, "-"),
                                    (False, "reserve only", ORANGE, "--")):
        log = {}
        N, w, R = run_policy(arr, svc, y, "calibrated", erl_fn(eps), tau=H, F=F, eps=eps, eta=ETA, tstar=TSTAR,
                             mu_online=mu_online, log=log)
        late = np.bincount(step, weights=(w > TSTAR), minlength=T)
        roll = 100 * pd.Series(late).rolling(win).sum() / pd.Series(y).rolling(win).sum()
        axes[0].plot(days[sel], roll[sel], color=col, ls=ls, label=lab)
        axes[1].plot(days[sel], R[sel], color=col, ls=ls, label=lab)
    target_line(axes[0], 100 * eps)
    axes[0].text(1.01, 100 * eps, f"target\n{100 * eps:g} %", color=INK2, fontsize=8, va="center",
                 transform=axes[0].get_yaxis_transform())
    for ax in axes:
        ax.axvline(0, color=INK2, lw=1.0)
    axes[0].text(-0.05, axes[0].get_ylim()[1] * 0.97, "service time × 1.5", color=INK2, fontsize=8, va="top", ha="right")
    axes[0].set_xlim(-2.05, 3.05)
    axes[0].set_ylabel("Late jobs, %\n(6-hour moving window)")
    axes[1].set_ylabel("Reserve r,\njobs per step")
    axes[1].set_xlabel("Days since the change")
    axes[0].set_ylim(bottom=0)
    axes[0].legend(loc="upper right")
    axes[0].set_title(f"{NICE[name]}, one run", loc="left", fontsize=8.5, color=INK2)
    fig.tight_layout()
    save(fig, "fig5_regime_change")


# ------------------------------------------------------------------ Fig. 6
def fig_testbed(base=None, seed="seed0"):
    """Five-day runs if present: workers (hourly mean) and the late fraction, cumulative and per day."""
    base = base or os.path.join(RES, "testbed_server_v2")
    five = os.path.isdir(os.path.join(base, "calibrated_daily_5d", seed))
    cal = "calibrated_daily_5d" if five else "calibrated_daily"
    rea = "reactive_u055_5d" if five else "reactive_u055"
    runs = [(cal, "Calibrated reserve", BLUE, "-"), (rea, "Reactive, utilisation 0.55", ORANGE, "--")]
    fig, axes = plt.subplots(3, 1, figsize=(6.4, 6.2), sharex=True, gridspec_kw={"height_ratios": [0.8, 1.1, 1.3]})
    WARM, M5 = 60, 288                                           # warm-up steps; steps per trace day
    for i, (pol, lab, col, ls) in enumerate(runs):
        d = os.path.join(base, pol, seed)
        s = pd.read_csv(os.path.join(d, "steps.csv"))
        j = pd.read_csv(os.path.join(d, "jobs.csv"))
        days = s.k / M5                                          # trace time in days (one step = 5 trace minutes)
        if i == 0:
            axes[0].plot(days, s.y.rolling(12, min_periods=1).mean(), color=INK2, lw=1.0)
        axes[1].plot(days, s.active.rolling(12, min_periods=1).mean(), color=col, ls=ls, label=lab, lw=1.5)
        k = (j.arr // 5).astype(int).clip(upper=s.k.max())
        late = ((j.start - j.arr).fillna(np.inf) > 1.0).groupby(k).sum().reindex(s.k, fill_value=0)
        n = k.groupby(k).size().reindex(s.k, fill_value=0)
        m = s.k >= WARM
        cum = 100 * late[m].cumsum() / n[m].cumsum()
        axes[2].plot(days[m], cum.to_numpy(), color=col, ls=ls, lw=2.0, label=f"{lab}, since warm-up")
        day = 100 * late.rolling(M5).sum() / n.rolling(M5).sum()
        axes[2].plot(days, day.to_numpy(), color=col, ls=ls, lw=0.8, alpha=0.55)
    target_line(axes[2], 5.0)
    axes[2].text(1.01, 5.0, "target\n5 %", color=INK2, fontsize=8, va="center", transform=axes[2].get_yaxis_transform())
    axes[2].text(0.99, 0.97, "thick: cumulative since warm-up\nthin: last 24 hours", transform=axes[2].transAxes,
                 ha="right", va="top", fontsize=7.5, color=INK2)
    axes[0].set_ylabel("Arrivals,\njobs per step")
    axes[1].set_ylabel("Active workers\n(hourly mean)")
    axes[2].set_ylabel("Late jobs, %")
    axes[2].set_xlabel("Trace time, days (replayed 60× faster)")
    axes[2].set_ylim(0, 16)
    axes[1].legend(loc="upper right", ncol=1)
    axes[0].set_title("Spark testbed, one run per policy with the same workload", loc="left", fontsize=8.5, color=INK2)
    fig.tight_layout()
    save(fig, "fig6_testbed")


if __name__ == "__main__":
    fig_decomposition()
    fig_calibration()
    fig_frontier()
    fig_regime_change()
    fig_testbed()
