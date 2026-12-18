"""Numerical check of the guarantee in paper/theory.md (Theorem 2 and Corollary 1).

For every run it verifies the telescoping identity behind the proof and evaluates the
a-posteriori bound  eps + R (1/g_1 + V+) / sum(n)  with R the realised range of the reserve,
for three step-size schedules: refreshed every step, once a day, frozen after warm-up.
"""
import os, sys, math, numpy as np, pandas as pd
from core import ROOT, M, fc_holt_winters
from queue_sim import *
from run_stage1 import TRACES
from run_stage2 import MU, TSTAR, RATE, H, ETA, erl_fn
rows=[]
for name in TRACES:
  for seed in range(3):
    counts = pd.read_csv(os.path.join(ROOT, "data", "series", name + ".csv"))["count"].to_numpy(float)
    counts = counts[:len(counts)//5*5]
    arr, svc = make_jobs(counts, RATE, 1/MU, seed=seed)
    T = len(counts)//5
    y = np.bincount((arr//DT).astype(int), minlength=T).astype(float)
    t0 = TRACES[name]*M; F = fc_holt_winters(y, H)
    for eps in (0.05, 0.01):
      for lab, kw in (("every step", dict(scale_every=1)), ("daily", dict(scale_every=M, scale_from=t0)), ("frozen", dict(scale_every=math.inf, scale_from=t0))):
        log={}
        N,w,R = run_policy(arr, svc, y, "calibrated", erl_fn(eps), tau=H, F=F, eps=eps, eta=ETA, tstar=TSTAR, log=log, **kw)
        m = job_metrics(arr, svc, w, N, t0, TSTAR)
        # identity over fed-back steps t in [t0+1, T-1]: sum d_t = sum (r_{t}-r_{t-1})/g_t
        sl = slice(t0+1, T)
        d = log["late"][sl] - eps*log["n"][sl]
        g = log["g"][sl]; dr = R[t0+1:T] - R[t0:T-1]
        a = 1/g
        Rspan = R[t0:T].max() - R[t0:T].min()
        bound = Rspan*(a[0] + np.clip(np.diff(a),0,None).sum())
        rows.append(dict(trace=name, seed=seed, eps=eps, scale=lab, viol=m["viol_pct"], over=m["over_pct"],
            excess_late=d.sum(), ident=(dr/g).sum(), fb_rate=100*log["late"][sl].sum()/log["n"][sl].sum(),
            bound_pct=100*bound/log["n"][sl].sum(), exact_pct=100*(R[T-1]-R[t0])/g[0]/log["n"][sl].sum() if lab=="frozen" else np.nan,
            Rspan_over_scale=Rspan*ETA/(g.mean()*log["n"][sl].mean()),
            floor_hits=int(log["floor"].sum()), g_ratio=np.nanmax(g)/np.nanmin(g)))
df=pd.DataFrame(rows)
pd.set_option("display.width",250)
print("identity max abs err:", (df.excess_late-df.ident).abs().max())
print(df.groupby(["eps","scale","trace"])[["viol","over","fb_rate","bound_pct","exact_pct","Rspan_over_scale"]].mean().round(2).to_string())
print(df.groupby(["eps","scale"])[["viol","over","bound_pct"]].mean().round(2))
print("floor activations (all runs):", df.floor_hits.sum())
print(df.groupby("scale").g_ratio.agg(["mean", "max"]).round(2))
print("frozen: exact excess, pp, min/max:", df.exact_pct.min().round(2), df.exact_pct.max().round(2))
df.to_csv(os.path.join(ROOT, "results", "theorem_check.csv"), index=False)
