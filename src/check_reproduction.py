"""Sanity check: re-run the report's synthetic experiment (tables 4.2/4.3)."""
import math
import numpy as np
import pandas as pd
from core import *

H = 3
rows = {}
for seed in range(30):
    y = synthetic_trace(seed=seed)
    ev = slice(M, None)
    F = fc_holt_winters(y, H)
    sig = rolling_sigma(forecast_errors(y, F, H))
    runs = {
        "static peak": simulate(y, "static", static_n=math.ceil(y.max() / 5)),
        "static mean": simulate(y, "static", static_n=math.ceil(y.mean() / 5)),
        "reactive": simulate(y, "reactive"),
        "predictive k=0": simulate(y, "predictive", F=F, sigma=sig, k=0),
        "predictive k=1": simulate(y, "predictive", F=F, sigma=sig, k=1),
        "predictive k=1.5": simulate(y, "predictive", F=F, sigma=sig, k=1.5),
    }
    for name, (N, _) in runs.items():
        rows.setdefault(name, []).append(metrics(y, N, sl=ev))
    rows.setdefault("_acc", []).append(accuracy(y, F, H, ev))

print("HW accuracy:", pd.DataFrame(rows.pop("_acc")).mean().round(2).to_dict())
print(pd.DataFrame({k: pd.DataFrame(v).mean() for k, v in rows.items()}).T.round(2))
