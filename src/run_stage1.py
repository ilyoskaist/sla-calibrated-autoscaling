"""Stage 1: trace-driven comparison of autoscaling policies on real workload traces."""
import json
import math
import os
import sys
import numpy as np
import pandas as pd
from core import *

H = 3            # forecast horizon = start-up delay tau (15 min)
MU = 5.0
USTAR = 0.7
TRACES = {       # name -> training/warm-up days
    "azure_functions_all": 4,
    "azure_functions_http": 4,
    "azure_llm_conv": 2,
    "azure_llm_code": 2,
    "google2011_jobs": 7,
}
RES = os.path.join(ROOT, "results")
FC_DIR = os.path.join(RES, "forecasts")
os.makedirs(FC_DIR, exist_ok=True)


def tune_hw(y_train, h):
    """Grid search of Holt-Winters smoothing constants on the training prefix."""
    best = None
    sl = slice(M + h, None)
    for a in (0.1, 0.3, 0.5, 0.7, 0.9):
        for g in (0.05, 0.1, 0.3, 0.5):
            for b in (0.0, 0.01, 0.05):
                r = accuracy(y_train, fc_holt_winters(y_train, h, a, b, g), h, sl)["rmse"]
                if best is None or r < best[0]:
                    best = (r, a, b, g)
    return best[1:]


def light_forecasts(y, h, train_days):
    a, b, g = tune_hw(y[:train_days * M], h)
    return {
        "Naive": fc_naive(y, h),
        "Seasonal naive": fc_seasonal_naive(y, h),
        "Moving average": fc_moving_average(y, h),
        "Holt": fc_holt(y, h),
        "SAR": fc_sar(y, h),
        "Holt-Winters": fc_holt_winters(y, h),
        "Holt-Winters (tuned)": fc_holt_winters(y, h, a, b, g),
        "Oracle": fc_oracle(y, h),
    }, {"alpha": a, "beta": b, "gamma": g}


def heavy_forecasts(name, y, h, train_days):
    """ARIMA / Prophet / LSTM forecasts, cached on disk (computed by heavy_forecasts.py)."""
    out = {}
    for m in ("ARIMA", "Prophet", "LSTM"):
        f = os.path.join(FC_DIR, f"{name}__{m}.npy")
        if os.path.exists(f):
            out[m] = np.load(f)
    return out


def run_trace(name, train_days, k=1.0):
    y = load_trace(name)
    ev = slice(train_days * M, len(y) - H)
    rows = []

    def add(label, N, actions, acc=None):
        r = {"trace": name, "method": label}
        r.update(metrics(y, N, mu=MU, sl=ev))
        r["actions"] = int((np.diff(N[ev]) != 0).sum())
        if acc:
            r.update(acc)
        rows.append(r)

    peak = math.ceil(y[ev].max() / MU)
    add("Static (peak, hindsight)", *simulate(y, "static", static_n=peak))
    add("Static (mean)", *simulate(y, "static", static_n=math.ceil(y[ev].mean() / (MU * USTAR))))
    add("Reactive threshold", *simulate(y, "reactive", mu=MU, tau=H))
    add("HPA target tracking", *simulate(y, "hpa", mu=MU, tau=H, ustar=USTAR))

    fcs, hw_par = light_forecasts(y, H, train_days)
    fcs.update(heavy_forecasts(name, y, H, train_days))
    for label, F in fcs.items():
        sig = rolling_sigma(forecast_errors(y, F, H))
        N, act = simulate(y, "predictive", mu=MU, tau=H, ustar=USTAR, F=F, sigma=sig, k=k)
        add(f"Predictive: {label}", N, act, accuracy(y, F, H, ev))
    return rows, hw_par


if __name__ == "__main__":
    allrows, pars = [], {}
    for name, td in TRACES.items():
        rows, hw = run_trace(name, td)
        allrows += rows
        pars[name] = hw
    df = pd.DataFrame(allrows)
    df.to_csv(os.path.join(RES, "stage1_main.csv"), index=False)
    json.dump(pars, open(os.path.join(RES, "stage1_hw_params.json"), "w"), indent=1)
    pd.set_option("display.width", 250)
    for name in TRACES:
        d = df[df.trace == name].drop(columns="trace").set_index("method")
        print(f"\n=== {name}  (HW tuned: {pars[name]})")
        print(d[["sla_viol_pct", "unserved_pct", "util_pct", "cost_usd", "actions", "wape", "rmse"]].round(2).to_string())
