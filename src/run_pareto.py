"""Cost vs SLA-violation trade-off: every policy family is swept over its own
tuning knobs, so that families are compared at equal SLA level, not at one
arbitrary operating point."""
import itertools
import os
import numpy as np
import pandas as pd
from core import *
from run_stage1 import TRACES, H, MU, RES, light_forecasts, heavy_forecasts

US = (0.5, 0.6, 0.7, 0.8, 0.9, 1.0)
KS = (0.0, 0.5, 1.0, 1.5, 2.0, 3.0)


def sweep(name, train_days):
    y = load_trace(name)
    ev = slice(train_days * M, len(y) - H)
    rows = []

    def rec(family, cfg, N):
        m = metrics(y, N, mu=MU, sl=ev)
        rows.append({"trace": name, "family": family, "cfg": cfg, **m})

    for u in np.round(np.arange(0.35, 1.01, 0.05), 2):
        rec("HPA target tracking", f"U*={u}", simulate(y, "hpa", mu=MU, tau=H, ustar=u)[0])
    for umax in np.round(np.arange(0.45, 1.0, 0.05), 2):
        for ratio in (0.5, 0.7):
            kw = dict(umax=umax, umin=umax * ratio)
            rec("Reactive threshold", f"Umax={umax},Umin={umax*ratio:.2f}",
                simulate(y, "reactive", mu=MU, tau=H, reactive_kw=kw)[0])
    fcs, _ = light_forecasts(y, H, train_days)
    fcs.update(heavy_forecasts(name, y, H, train_days))
    for label, F in fcs.items():
        sig = rolling_sigma(forecast_errors(y, F, H))
        for u, k in itertools.product(US, KS):
            if label == "Oracle" and k > 0:
                continue
            N = simulate(y, "predictive", mu=MU, tau=H, ustar=u, F=F, sigma=sig, k=k)[0]
            rec(f"Predictive: {label}", f"U*={u},k={k}", N)
    return pd.DataFrame(rows)


def min_cost_at(df, limit):
    """Cheapest configuration of each family with SLA violation <= limit (%)."""
    ok = df[df.sla_viol_pct <= limit]
    i = ok.groupby(["trace", "family"])["cost_usd"].idxmin()
    return ok.loc[i].set_index(["trace", "family"])[["cost_usd", "sla_viol_pct", "cfg"]]


if __name__ == "__main__":
    df = pd.concat([sweep(n, td) for n, td in TRACES.items()], ignore_index=True)
    df.to_csv(os.path.join(RES, "stage1_pareto.csv"), index=False)
    pd.set_option("display.width", 250)
    for lim in (1.0, 0.1):
        t = min_cost_at(df, lim)["cost_usd"].unstack(0)
        for n, td in TRACES.items():                           # ideal = 100 % utilisation
            y = load_trace(n)[td * M:-H]
            t[n] = t[n] / (y.sum() / MU * (5 / 60) * 0.192) * 100 - 100
        t["mean"] = t.mean(axis=1, skipna=False)
        print(f"\nOver-provisioning cost above the ideal (%), SLA violation <= {lim} %  (NaN: target not reachable)")
        print(t.sort_values("mean").round(1).to_string())
