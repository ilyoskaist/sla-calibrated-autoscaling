#!/usr/bin/env bash
# Downloads the raw public traces (about 4 GB) into data/.
# The derived 1-minute series in data/series/ are already in the repository,
# so this is only needed to rebuild them with src/prep_traces.py.
set -euo pipefail
cd "$(dirname "$0")/../data"
mkdir -p azure_functions azure_llm google2011
AZ=https://github.com/Azure/AzurePublicDataset/releases/download
curl -L -o azure_functions/af.tar.xz \
  "$AZ/dataset-functions-2019/azurefunctions_dataset2019_azurefunctions-dataset2019.tar.xz"
tar -xJf azure_functions/af.tar.xz -C azure_functions
for n in code conv; do
  curl -L -o "azure_llm/$n.csv" "$AZ/dataset-llm-2024/AzureLLMInferenceTrace_${n}_1week.csv"
done
cd google2011
seq -f "%05g" 0 499 | xargs -P 8 -I{} curl -s -O \
  "https://storage.googleapis.com/clusterdata-2011-2/job_events/part-{}-of-00500.csv.gz"
