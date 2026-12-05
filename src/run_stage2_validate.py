"""Stage 2a: validate the queue simulator against Erlang C (report, table 4.4)."""
import os
import numpy as np
import pandas as pd
from core import ROOT
from queue_sim import *

MU, TSTAR, EPS = 0.5, 1.0, 0.05
rows = []
for lam in (2, 5, 10, 20, 40):
    a = lam / MU
    n_u, n_e = size_util(lam, MU, 0.7), size_erlang(lam, MU, TSTAR, EPS)
    row = {"lambda": lam, "a": a, "N_util": n_u, "P_util_theory": p_wait_exceeds(n_u, lam, MU, TSTAR),
           "N_erlang": n_e, "P_erlang_theory": p_wait_exceeds(n_e, lam, MU, TSTAR)}
    for cv in (1.0, 0.5, 2.0):
        sims = []
        for seed in range(10):
            minutes = 3 * 1440
            arr, svc = make_jobs(np.ones(minutes), lam, 1 / MU, cv=cv, seed=seed)
            y = np.bincount((arr // DT).astype(int), minlength=minutes // 5).astype(float)
            N, w, _ = run_policy(arr, svc, y, "static", None, static_n=n_e)
            sims.append((w[arr > 120] > TSTAR).mean())
        row[f"P_erlang_sim_cv{cv:g}"] = np.mean(sims)
        if cv != 1.0:
            row[f"P_AC_theory_cv{cv:g}"] = p_wait_exceeds(n_e, lam, MU, TSTAR, cv2=cv * cv)
    rows.append(row)
df = pd.DataFrame(rows)
df.to_csv(os.path.join(ROOT, "results", "stage2_validation.csv"), index=False)
pd.set_option("display.width", 250)
print(df.round(3).to_string(index=False))
