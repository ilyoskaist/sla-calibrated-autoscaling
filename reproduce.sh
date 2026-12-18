#!/usr/bin/env bash
# Recomputes every simulation result, table and figure of the paper from the
# per-minute series in data/series/ (about 20 min on a 4-core machine).
# The testbed runs themselves need a Spark cluster (testbed/); here only their
# recorded results in results/testbed_server_v2/ are re-analysed.
set -euo pipefail
cd "$(dirname "$0")/src"
PY=${PY:-python3}
"$PY" run_stage2.py 10            # calibrated and baseline rules, 10 seeds
"$PY" run_stage2_conformal.py 10  # conformal (ACI) and SLO-paced baselines
"$PY" run_stage2_bacc.py 10       # BACC baseline
"$PY" run_erlang_decomp.py 5      # decomposition of the miss
"$PY" run_stage3_eta.py 3         # step size, regime change, online service time
"$PY" check_theorem.py            # identity of Theorem 3 and bound of Theorem 4 (Appendix A)
"$PY" run_revision.py 10          # strict compliance, equal-SLA cost per series, short windows, diagnostics, eta
"$PY" ../testbed/analyze.py ../results/testbed_server_v2   # testbed table
"$PY" run_stage2_summary.py
"$PY" run_stats.py                # confidence intervals and paired tests
"$PY" make_figures.py             # paper/figures/
"$PY" make_fig1.py               # control-loop diagram
