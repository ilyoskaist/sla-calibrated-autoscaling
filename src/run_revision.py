"""Additional analyses requested in review.

  [A] strict compliance: share of trace-seed runs whose late fraction is at most the target
      (and at most 1.1 and 1.25 times it) for every target-driven policy
  [B] cost at an equal *achieved* late fraction: every family, the calibrated rule included, is
      treated as a curve over its knob and interpolated (log-linear) to an achieved rate of exactly
      eps; needs two extra targets (0.5 and 0.75 %) of the calibrated rule to bracket 1 %
  [C] short windows: late fraction per day and worst 6-hour and 24-hour windows of the
      calibrated rule (daily step-size refresh, the configuration of the paper)
  [D] diagnostics of the assumptions of Theorem 2: floor activations, range of g_t, and the
      finite-horizon term R (1/g_1 + W_T) / sum n at a quarter, half and all of the horizon
  [E] regime change (mean service time x1.5) for eta in {0.05, 0.1, 0.2}: worst 6-hour window in the first day
      after the change and recovery time (from the change until the trailing 6-hour late fraction,
      after its first-day peak, is at most 2 eps); without a change: achieved rate and cost
Usage: python run_revision.py [n_seeds]
"""
import os
import sys
import math
from multiprocessing import Pool
import numpy as np
import pandas as pd
from core import ROOT, M, fc_holt_winters
from queue_sim import *
from run_stage1 import TRACES
from run_stage2 import erl_fn, RATE, MU, TSTAR, H, ETA

RES = os.path.join(ROOT, "results")
MAIN = "Calibrated: HW + Erlang C"
STEPS_H = 12                                              # control steps per hour (5-min steps)


def load(name, seed, shift=False):
    counts = pd.read_csv(os.path.join(ROOT, "data", "series", name + ".csv"))["count"].to_numpy(float)
    counts = counts[:len(counts) // 5 * 5]
    T = len(counts) // 5
    t0 = TRACES[name] * M
    ts = (t0 + T) // 2
    arr, svc = make_jobs(counts, RATE, 1 / MU, seed=seed, shift=(ts * DT, 1.5) if shift else None)
    y = np.bincount((arr // DT).astype(int), minlength=T).astype(float)
    return arr, svc, y, fc_holt_winters(y, H), T, t0, ts


def window_rates(late, n, width):
    """Job-weighted late fraction over every window of `width` steps (sliding by one step)."""
    cl, cn = np.concatenate([[0], np.cumsum(late)]), np.concatenate([[0], np.cumsum(n)])
    L, N = cl[width:] - cl[:-width], cn[width:] - cn[:-width]
    return np.where(N > 0, L / np.maximum(N, 1), np.nan)


def per_step(arr, w, T):
    step = (arr // DT).astype(int)
    late = np.bincount(step, weights=(w > TSTAR).astype(float), minlength=T)[:T]
    n = np.bincount(step, minlength=T)[:T].astype(float)
    return late, n


def extra_targets(args):
    """[B] calibrated rule at 0.5 and 0.75 %, same jobs as run_stage2."""
    name, seed = args
    arr, svc, y, F, T, t0, _ = load(name, seed)
    rows = []
    for e in (0.005, 0.0075):
        N, w, _ = run_policy(arr, svc, y, "calibrated", erl_fn(e), tau=H, F=F, eps=e, eta=ETA, tstar=TSTAR)
        rows.append({"trace": name, "seed": seed, "cv": 1.0, "family": MAIN, "knob": e, "target": 100 * e,
                     **job_metrics(arr, svc, w, N, t0, TSTAR)})
    return rows


def diagnostics(args):
    """[C] and [D] for the configuration of the paper (daily refresh)."""
    name, seed = args
    arr, svc, y, F, T, t0, _ = load(name, seed)
    rows = []
    for e in (0.01, 0.05):
        log = {}
        N, w, R = run_policy(arr, svc, y, "calibrated", erl_fn(e), tau=H, F=F, eps=e, eta=ETA, tstar=TSTAR, log=log)
        late, n = per_step(arr, w, T)
        ev = slice(t0, T)
        days = [(late[a:a + M].sum() / max(n[a:a + M].sum(), 1)) for a in range(t0, T - M + 1, M)]
        w6, w24 = window_rates(late[ev], n[ev], 6 * STEPS_H), window_rates(late[ev], n[ev], 24 * STEPS_H)
        g = log["g"][t0 + 1:T]
        a = 1 / g
        terms = {}
        for frac in (0.25, 0.5, 1.0):
            k = max(int(frac * (T - t0 - 1)), 2)
            Rs = R[t0:t0 + k + 1]
            span = Rs.max() - Rs.min()
            W = np.clip(np.diff(a[:k]), 0, None).sum()
            terms[frac] = 100 * span * (a[0] + W) / log["n"][t0 + 1:t0 + 1 + k].sum()
        rows.append({"trace": name, "seed": seed, "target": 100 * e,
                     "viol_pct": 100 * late[ev].sum() / n[ev].sum(),
                     "days": len(days), "worst_day": 100 * max(days), "best_day": 100 * min(days),
                     "days_above_1.5eps": int(sum(d > 1.5 * e for d in days)),
                     "days_above_2eps": int(sum(d > 2 * e for d in days)),
                     "worst_6h": 100 * np.nanmax(w6), "worst_24h": 100 * np.nanmax(w24),
                     "first_24h": 100 * late[t0:t0 + M].sum() / n[t0:t0 + M].sum(),
                     "floor_hits": int(log["floor"][t0:].sum()), "floor_hits_all": int(log["floor"].sum()),
                     "g_ratio": float(np.nanmax(g) / np.nanmin(g)),
                     "term_q": terms[0.25], "term_h": terms[0.5], "term_T": terms[1.0]})
    return rows


def regime(args):
    """[E] eta in {0.05, 0.1, 0.2}, with and without the change, with and without online mu."""
    name, seed, shift = args
    arr, svc, y, F, T, t0, ts = load(name, seed, shift)
    rows = []
    for e in (0.01, 0.05):
        for eta in (0.05, 0.1, 0.2):
            for mu_online in (False, True):
                N, w, R = run_policy(arr, svc, y, "calibrated", erl_fn(e), tau=H, F=F, eps=e, eta=eta,
                                     tstar=TSTAR, mu_online=mu_online)
                m = job_metrics(arr, svc, w, N, t0, TSTAR)
                row = {"trace": name, "seed": seed, "shift": shift, "target": 100 * e, "eta": eta,
                       "mu_online": mu_online, "viol_pct": m["viol_pct"], "over_pct": m["over_pct"]}
                if shift:
                    late, n = per_step(arr, w, T)
                    after = slice(ts, T)
                    w6 = window_rates(late[after], n[after], 6 * STEPS_H)
                    peak = int(np.nanargmax(w6[:M]))                 # peak within the first day
                    below = np.nonzero(w6[peak:] <= 2 * e)[0]
                    row.update({"first_6h": 100 * late[ts:ts + 6 * STEPS_H].sum() / n[ts:ts + 6 * STEPS_H].sum(),
                                "first_24h": 100 * late[ts:ts + M].sum() / n[ts:ts + M].sum(),
                                "worst_6h": 100 * np.nanmax(w6[:M]),
                                "recovery_h": (peak + below[0] + 6 * STEPS_H) / STEPS_H if len(below) else np.nan})
                rows.append(row)
    return rows


def ci(x):
    from scipy import stats
    x = np.asarray(x, float)
    x = x[~np.isnan(x)]
    return np.nan if len(x) < 2 else stats.t.ppf(0.975, len(x) - 1) * x.std(ddof=1) / np.sqrt(len(x))


def strict_cost(al, tg, families):
    """Over-provisioning at an achieved late fraction of exactly `tg` %, per (family, trace, seed)."""
    rows = []
    for (fam, tr, seed), g in al[al.family.isin(families)].groupby(["family", "trace", "seed"]):
        g = g[g.viol_pct > 0].sort_values("viol_pct")
        ok = len(g) >= 2 and g.viol_pct.min() <= tg <= g.viol_pct.max()
        rows.append({"family": fam, "trace": tr, "seed": seed,
                     "cost": float(np.interp(np.log(tg), np.log(g.viol_pct), g.over_pct)) if ok else np.nan})
    return pd.DataFrame(rows)


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    n_seeds = int(args[0]) if args else 10
    pd.set_option("display.width", 250)
    order = list(TRACES)
    files = [os.path.join(RES, f"revision_{k}.csv") for k in ("extra_targets", "diagnostics", "regime")]
    if "--tables" in sys.argv:                            # tables only, from the saved runs
        ex, dg, rg = (pd.read_csv(f) for f in files)
    else:
        with Pool(4) as p:
            ex = pd.DataFrame([r for rows in p.map(extra_targets, [(n, s) for n in TRACES for s in range(n_seeds)]) for r in rows])
            dg = pd.DataFrame([r for rows in p.map(diagnostics, [(n, s) for n in TRACES for s in range(n_seeds)]) for r in rows])
            rg = pd.DataFrame([r for rows in p.map(regime, [(n, s, sh) for n in TRACES for s in range(n_seeds)
                                                             for sh in (False, True)]) for r in rows])
        for d, f in zip((ex, dg, rg), files):
            d.to_csv(f, index=False)

    df = pd.read_csv(os.path.join(RES, "stage2_runs.csv"))
    cf = pd.read_csv(os.path.join(RES, "stage2_conformal_runs.csv"))
    bf = pd.read_csv(os.path.join(RES, "stage2_bacc_runs.csv")).drop(columns=["mean_level"], errors="ignore")
    al = pd.concat([df, cf[cf.family != MAIN], bf[bf.family != MAIN], ex], ignore_index=True)
    al = al[(al.cv == 1.0) & (al.seed < n_seeds)]

    # [A] strict compliance
    pol = [MAIN, "BACC control: HW + Erlang C", "BACC control, c = 10", "BACC control, c = 50", "SLO-paced conformal: HW + Erlang C",
           "ACI (alpha = eps): HW + Erlang C", "Uncalibrated + hold: HW + Erlang C"]
    rows = []
    for f in pol:
        for tg in (1.0, 2.0, 5.0, 10.0):
            d = al[(al.family == f) & np.isclose(al.target, tg)]
            if not len(d):
                continue
            v = d.viol_pct.to_numpy()
            rows.append({"policy": f, "target": tg, "runs": len(v), "<= eps": int((v <= tg).sum()),
                         "<= 1.1 eps": int((v <= 1.1 * tg).sum()), "<= 1.25 eps": int((v <= 1.25 * tg).sum()),
                         "mean": round(v.mean(), 2), "max": round(v.max(), 2),
                         "traces with mean <= eps": int((d.groupby("trace").viol_pct.mean() <= tg).sum()),
                         "cost": round(d.over_pct.mean(), 1)})
    A = pd.DataFrame(rows)
    print("\n[A] Strict compliance (trace-seed runs)\n", A.to_string(index=False))
    A.to_csv(os.path.join(RES, "revision_strict_compliance.csv"), index=False)

    # [B] cost at an equal achieved late fraction
    fams = [MAIN, "Reactive: utilisation", "Reactive: Erlang C", "Report rule: HW + Erlang C",
            "Report rule: Naive + Erlang C", "ACI swept: HW + Erlang C", "SLO-paced conformal: HW + Erlang C",
            "BACC control: HW + Erlang C", "BACC control, c = 10", "BACC control, c = 50",
            "Calibrated: Naive + Erlang C", "Calibrated: Oracle + Erlang C", "Uncalibrated + hold: HW + Erlang C"]
    out = []
    for tg in (5.0, 1.0):
        c = strict_cost(al, tg, fams).pivot_table(index=["trace", "seed"], columns="family", values="cost", dropna=False)
        for f in fams:
            if f not in c:
                continue
            row = {"target": tg, "family": f, "reached": int(c[f].notna().sum()), "of": len(c),
                   "cost": "{:.1f} ± {:.1f}".format(c[f].groupby("seed").mean().mean(), ci(c[f].groupby("seed").mean()))}
            if f != MAIN:
                diff = (c[f] - c[MAIN]).dropna()
                if len(diff) >= 6:
                    from scipy import stats
                    row.update({"diff": "{:+.1f} ± {:.1f}".format(diff.mean(), ci(diff)),
                                "calibrated cheaper": f"{int((diff > 0).sum())}/{len(diff)}",
                                "traces calibrated cheaper": int((diff.groupby("trace").mean() > 0).sum()),
                                "p": "{:.2g}".format(stats.wilcoxon(diff).pvalue)})
                    for tr in order:
                        x = diff.xs(tr, level="trace") if tr in diff.index.get_level_values("trace") else []
                        row[tr] = "{:+.1f} ± {:.1f}".format(np.mean(x), ci(x)) if len(x) >= 3 else "n/a"
            out.append(row)
    B = pd.DataFrame(out)
    print("\n[B] Over-provisioning at an achieved late fraction equal to the target (interpolated for every family)\n",
          B.fillna("").to_string(index=False))
    B.to_csv(os.path.join(RES, "revision_strict_cost.csv"), index=False)

    # [C], [D]
    print("\n[C] Short windows, calibrated rule (mean and max over runs)")
    print(dg.groupby("target")[["viol_pct", "first_24h", "worst_day", "worst_6h", "worst_24h", "days",
                                "days_above_1.5eps", "days_above_2eps"]].agg(["mean", "max"]).round(2).T.to_string())
    print(dg.groupby(["target", "trace"])[["worst_day", "worst_6h", "worst_24h", "days_above_1.5eps", "days"]].mean().round(2).to_string())
    print("\n[D] Diagnostics of Theorem 2 (mean and max over runs)")
    print(dg.groupby("target")[["floor_hits", "floor_hits_all", "g_ratio", "term_q", "term_h", "term_T"]].agg(["mean", "max"]).round(3).T.to_string())

    # [E]
    print("\n[E] Regime change and step size (mean over traces and seeds)")
    print(rg[~rg["shift"]].groupby(["target", "mu_online", "eta"])[["viol_pct", "over_pct"]].mean().round(2).to_string())
    print(rg[rg["shift"]].groupby(["target", "mu_online", "eta"])[["viol_pct", "over_pct", "first_6h", "first_24h", "worst_6h", "recovery_h"]]
          .agg(lambda x: np.nanmedian(x) if x.name == "recovery_h" else np.nanmean(x)).round(2).to_string())
