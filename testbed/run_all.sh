#!/usr/bin/env bash
# Full testbed campaign: every policy, several workload seeds, one run at a time.
# Finished runs are skipped, so the script can be stopped and started again.
# Run it inside tmux:   tmux new -s testbed   then   bash testbed/run_all.sh
#
# Settings (override with environment variables):
#   SEEDS          workload seeds, i.e. repetitions      (default "0 1 2")
#   N_MAX          largest cluster size                  (default: 3 workers per pinned CPU, at most 48)
#   RATE           mean arrival rate, jobs per second    (default: N_MAX / 7)
#   WORKER_CPUSET  CPUs for worker containers            (default: the efficiency cores, else the upper half)
#   INFRA_CPUSET   CPUs for the Spark master and driver  (default: the last 8 remaining CPUs)
set -euo pipefail
cd "$(dirname "$0")"
ROOT_DIR=$(cd .. && pwd)
[ -x "$ROOT_DIR/.venv/bin/python" ] && PY="$ROOT_DIR/.venv/bin/python" || PY=python3
if ! docker ps >/dev/null 2>&1; then
  echo "Docker is not usable from this shell."
  echo "If setup_server.sh has just been run, the 'docker' group is not active here yet."
  echo "Fix: run   newgrp docker   in this terminal and start the script again"
  echo "(or log out and in again; a tmux session started earlier must be restarted: tmux kill-server)."
  exit 1
fi

expand() { # "16-31,40" -> one CPU id per line
  echo "$1" | tr ',' '\n' | while IFS=- read -r a b; do seq "$a" "${b:-$a}"; done
}
NCPU=$(nproc --all)
if [ -z "${WORKER_CPUSET:-}" ]; then
  if [ -r /sys/devices/cpu_atom/cpus ]; then WORKER_CPUSET=$(cat /sys/devices/cpu_atom/cpus)
  else WORKER_CPUSET="$((NCPU / 2))-$((NCPU - 1))"; fi
fi
if [ -z "${INFRA_CPUSET:-}" ]; then
  FIRST_W=$(expand "$WORKER_CPUSET" | sort -n | head -1)
  if [ "$FIRST_W" -ge 8 ]; then INFRA_CPUSET="$((FIRST_W - 8))-$((FIRST_W - 1))"; else INFRA_CPUSET=""; fi
fi
NW=$(expand "$WORKER_CPUSET" | wc -l)
N_MAX=${N_MAX:-$(( NW * 3 > 48 ? 48 : NW * 3 ))}
RATE=${RATE:-$($PY -c "print(round($N_MAX / 7, 2))")}
SEEDS=${SEEDS:-"0 1 2"}
export WORKER_CPUSET INFRA_CPUSET N_MAX RATE DRIVER_CPUS=${DRIVER_CPUS:-2.0}
OUT=../results/${OUT_NAME:-testbed_server_v2}
mkdir -p "$OUT"
echo "workers on CPUs $WORKER_CPUSET ($NW), master/driver on CPUs ${INFRA_CPUSET:-any}, N_MAX=$N_MAX, RATE=$RATE jobs/s, seeds: $SEEDS"

if [ ! -f calibration.json ]; then
  echo "== calibration (about 3 minutes)"
  $PY calibrate.py "$OUT/_calibration"
fi

run() { # run <name> <policy> [REACTIVE_U] [days]
  for s in $SEEDS; do
    d="$OUT/$1/seed$s"
    if [ -f "$d/meta.json" ]; then echo "== skip $1 seed $s (done)"; continue; fi
    echo "== $(date '+%F %T') $1 seed $s"
    SEED=$s REACTIVE_U=${3:-0.7} $PY run_testbed.py "$2" "$d" "${4:-2}" 0.05 2>&1 | tee "$OUT/$1-seed$s.log" | grep -E "^step|Error|Traceback" || true
  done
}
run calibrated calibrated
run uncalibrated uncalibrated
run reactive_u070 reactive 0.70
run reactive_u055 reactive 0.55
run reactive_u045 reactive 0.45
# calibrated rule with the step size refreshed once a day (the runs in 'calibrated'
# recorded before this option existed refreshed it at every step)
run calibrated_daily calibrated
# five-day runs (2 hours each): does the late fraction settle at the target after the start-up
# transient, and what does the reactive rule cost over the same period
run calibrated_daily_5d calibrated 0.7 5
# Erlang C on the forecast without the reserve but with the same hold rule
run uncalibrated_hold uncalibrated_hold
run reactive_u055_5d reactive 0.55 5

$PY analyze.py "$OUT"
echo "== finished $(date '+%F %T'). Results: $OUT/summary_by_policy.csv"
