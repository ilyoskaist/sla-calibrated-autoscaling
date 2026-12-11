# Data

All workloads are public traces released under CC-BY 4.0. Cite the original
papers when using them.

| Series in `series/` | Source | Reference | Length |
|---|---|---|---|
| `azure_functions_all.csv` | Azure Functions 2019, all triggers, invocations per minute | Shahrad et al., USENIX ATC 2020 | 14 d |
| `azure_functions_http.csv` | same, HTTP-triggered functions only | same | 14 d |
| `azure_llm_conv.csv` | Azure LLM inference 2024, conversation, requests per minute | Stojkovic et al., HPCA 2025 | 7 d |
| `azure_llm_code.csv` | Azure LLM inference 2024, code | same | 7 d |
| `google2011_jobs.csv` | Google cluster-usage trace 2011 (v2), job submissions per minute | Reiss, Wilkes and Hellerstein, 2011 | 29 d |
| `google2011_job_durations_s.csv` | same, job durations (first SCHEDULE to last FINISH), seconds | same | 385,582 jobs |

Each `*_jobs`/`azure_*` file has two columns, `minute,count`; minute 0 is the first
minute of the trace.

Sources:
- Azure Public Dataset: https://github.com/Azure/AzurePublicDataset
- Google cluster data: https://github.com/google/cluster-data

## Rebuilding the series from the raw traces

The derived series are in the repository, so the experiments run without the raw
traces. To rebuild them (about 4 GB of downloads, 2 min of processing):

```bash
bash src/download_data.sh
```

```bash
python src/prep_traces.py
```

```bash
cd data && sha256sum -c SHA256SUMS_series
```

`download_data.sh` checks every downloaded file against `SHA256SUMS_raw`.
The rebuilt series are byte-identical to the ones in `series/`
(checked on 11 December 2026). The raw files are listed in `.gitignore`.
