#!/usr/bin/env bash
# Downloads the raw public traces (about 4 GB on disk after unpacking) into data/
# and checks them against data/SHA256SUMS_raw.
# The derived per-minute series in data/series/ are already in the repository;
# this is only needed to rebuild them:  python src/prep_traces.py
set -euo pipefail
cd "$(dirname "$0")/../data"
mkdir -p azure_functions azure_llm google2011
get() { curl -fL --retry 5 --retry-delay 3 -o "$1" "$2"; }
AZ=https://github.com/Azure/AzurePublicDataset/releases/download
# Azure Functions 2019 (Shahrad et al., USENIX ATC 2020), CC-BY 4.0
get azure_functions/af.tar.xz \
  "$AZ/dataset-functions-2019/azurefunctions_dataset2019_azurefunctions-dataset2019.tar.xz"
# Azure LLM inference 2024 (Stojkovic et al., HPCA 2025), CC-BY 4.0
for n in code conv; do
  get "azure_llm/$n.csv" "$AZ/dataset-llm-2024/AzureLLMInferenceTrace_${n}_1week.csv"
done
# Google cluster-usage trace 2011, version 2 (Reiss et al.), CC-BY 4.0: job_events only
G=https://storage.googleapis.com/clusterdata-2011-2/job_events
seq -f "%05g" 0 499 | xargs -P 8 -I{} \
  curl -fsS --retry 5 --retry-delay 3 -o "google2011/part-{}-of-00500.csv.gz" "$G/part-{}-of-00500.csv.gz"
sha256sum -c --quiet SHA256SUMS_raw && echo "All raw files match SHA256SUMS_raw."
tar -xJf azure_functions/af.tar.xz -C azure_functions
