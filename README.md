# SLA-calibrated predictive autoscaling

Trace-driven study of predictive autoscaling for cloud analytics clusters.
The controller keeps a safety reserve on top of a load forecast and tunes it
online so that the long-run SLA-violation rate matches a target `eps`.

Status: stage 1 (fluid capacity model on real workload traces). Queue-level
(Erlang C) evaluation and a real Spark testbed are still to be done.

## Traces

| Series | Source | Length |
|---|---|---|
| `azure_functions_all`, `azure_functions_http` | Azure Functions 2019 (Azure Public Dataset) | 14 days |
| `azure_llm_conv`, `azure_llm_code` | Azure LLM Inference 2024 (Azure Public Dataset) | 7 days |
| `google2011_jobs` | Google cluster-usage trace 2011, job submissions | 29 days |

`data/series/` holds the derived per-minute arrival counts. Raw traces are not
stored here; `src/download_data.sh` fetches them. Both sources are released
under CC-BY; cite the original papers when using the data.

## Layout

- `src/core.py` – traces, forecasters, cluster model, policies, metrics
- `src/prep_traces.py` – raw traces → per-minute series
- `src/heavy_forecasts.py` – ARIMA, Prophet and LSTM baselines (cached in `results/forecasts/`)
- `src/run_stage1.py` – all methods at the default settings
- `src/run_pareto.py`, `src/run_stage1_final.py` – cost vs SLA sweeps, tables, figures
- `src/check_reproduction.py` – synthetic workload sanity check
- `results/` – tables (CSV) and figures

## Reproduce

```bash
pip install -r requirements.txt
```

```bash
cd src && python run_stage1_final.py
```

To recompute the ARIMA / Prophet / LSTM forecasts for one trace:

```bash
cd src && python heavy_forecasts.py LSTM azure_llm_conv
```

## Policies compared

- static, reactive threshold, Kubernetes HPA target tracking
- baseline predictive rule `N = ceil((yhat + k*sigma) / (mu*U*))` with cooldown
- calibrated rule: `r <- r + eta*sigma*(1[violation] - eps)`, `N = ceil((yhat + r)/mu)`

Cost is reported as over-provisioning above the ideal (all nodes 100 % busy);
SLA violation is the share of 5-minute intervals in which load exceeds capacity.
