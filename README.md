# Tuning-free predictive autoscaling

Code, data and results for the paper

> I. Khujayarov, Sh. Isroilov, Z. Karshiyev, M. Ochilov. *Tuning-Free Predictive Autoscaling for Waiting-Time
> Service Levels in Cloud Clusters.* Submitted to IEEE Access.

A predictive autoscaler sizes the cluster by the Erlang C formula from a load
forecast plus a scalar reserve. After every control step the reserve is corrected
by the number of late jobs in excess of the SLA allowance `eps`, so the long-run
fraction of late jobs converges to `eps` without a tuned margin.

## Quick start

Tested with Python 3.13 on Linux.

```bash
pip install -r requirements.txt
```

```bash
bash reproduce.sh
```

`reproduce.sh` recomputes every simulation result in `results/` and every figure in
`paper/figures/` from the per-minute series in `data/series/` (about 20 min on four
cores). The paper is built with `cd paper/latex && ./build.sh` (pdflatex, bibtex); the IEEE Access version with `cd paper/ieee && ./build.sh`.

## Data

Five public traces (Azure Functions 2019, Azure LLM inference 2024, Google
cluster-usage 2011), all CC-BY 4.0. The derived per-minute series are in
`data/series/`; `data/README.md` describes them, gives the sources and explains how to
rebuild them from the raw traces with `src/download_data.sh` and
`src/prep_traces.py`. Checksums are in `data/SHA256SUMS_raw` and
`data/SHA256SUMS_series`.

## Layout

| Path | Content |
|---|---|
| `src/queue_sim.py` | FCFS multi-server queue, Erlang C sizing, the calibrated controller and the baseline rules |
| `src/core.py` | traces, Holt-Winters and other forecasters |
| `src/run_stage2*.py` | simulation campaigns: calibrated rule, baselines, conformal (ACI), SLO-paced, BACC |
| `src/run_erlang_decomp.py` | decomposition of the miss of uncalibrated Erlang C sizing |
| `src/run_stage3_eta.py` | step size, regime change, online service-time estimate |
| `src/check_theorem.py` | numerical check of the bound of Theorem 1 |
| `src/run_stats.py` | confidence intervals, paired Wilcoxon tests |
| `src/make_figures.py`, `src/make_fig1.py` | figures of the paper |
| `testbed/` | Spark-on-Docker testbed: controller, workload driver, setup and analysis |
| `results/` | all result tables (CSV); `results/testbed_server_v2/` holds the testbed runs |
| `paper/latex/` | manuscript (Springer Nature `sn-jnl` template) |
| `paper/ieee/` | IEEE Access version (official template); text taken from `paper/latex/sections` by `make_sections.py`, build with `./build.sh` |

The scripts `run_stage1*.py`, `run_pareto.py`, `heavy_forecasts.py` and
`check_reproduction.py` belong to an exploratory first stage with a fluid capacity
model; they are not needed for the paper. `heavy_forecasts.py` needs
`requirements-heavy.txt`.

## Testbed

`testbed/setup_server.sh` prepares a Linux server with Docker; `testbed/run_all.sh`
runs the full campaign (every policy, three workload seeds) and
`testbed/analyze.py <run dir>` produces the summary and the simulator replay used in
the paper.

## Licence and citation

Code: Apache License 2.0 (`LICENSE`), copyright 2026 Ilyos Khujayarov, Shukhrat
Isroilov, Zaynidin Karshiyev and Mannon Ochilov. Data: the traces and the series derived from them
keep their CC-BY 4.0 licences; cite Shahrad et al. (USENIX ATC 2020), Stojkovic et al.
(HPCA 2025) and Reiss et al. (2011) when using them. Please cite the paper above when
using the code.
