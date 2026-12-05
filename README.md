# SLA-calibrated predictive autoscaling

Trace-driven study of predictive autoscaling for cloud analytics clusters.
The controller keeps a safety reserve on top of a load forecast and tunes it
online so that the long-run SLA-violation rate matches a target `eps`.

Status: stage 1 (fluid capacity model), stage 2 (job-level queueing model with
Erlang C sizing) and stage 3 (step-size sensitivity, regime change) are done on
real workload traces. A real Spark testbed is still to be done.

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
- `src/queue_sim.py` – FCFS multi-server queue, Erlang C sizing, job-level calibration
- `src/run_stage2_validate.py`, `src/run_stage2.py`, `src/run_stage2_summary.py` – job-level SLA evaluation
- `src/run_stage3_eta.py` – step size `eta`, regime change, online service-time estimate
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
