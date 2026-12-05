#!/usr/bin/env bash
# Collects what is needed to plan the Spark autoscaling experiment on a server.
# Read-only: installs nothing and changes nothing. It does not record host names,
# IP addresses, user names or any credentials.
# Usage:  bash check_server.sh        -> prints the report and saves it to server_report.txt
set -u
OUT=server_report.txt
exec > >(tee "$OUT") 2>&1

sec() { echo; echo "=== $1 ==="; }
have() { command -v "$1" >/dev/null 2>&1; }
probe() {  # probe <name> <url>
  if have curl; then
    code=$(curl -s -o /dev/null -m 10 -w '%{http_code}' "$2" 2>/dev/null); [ -z "$code" ] && code=000
    echo "$1: HTTP $code"
  else
    echo "$1: curl not installed"
  fi
}

sec "OS"
grep -E '^(PRETTY_NAME|VERSION_ID)=' /etc/os-release 2>/dev/null
echo "kernel: $(uname -r)  arch: $(uname -m)"
have systemd-detect-virt && echo "virtualisation: $(systemd-detect-virt 2>/dev/null)"

sec "CPU"
echo "logical CPUs: $(nproc --all 2>/dev/null)   usable by this user: $(nproc 2>/dev/null)"
if have lscpu; then
  lscpu | grep -E '^(Model name|Socket\(s\)|Core\(s\) per socket|Thread\(s\) per core|CPU max MHz|NUMA node\(s\)):'
fi

sec "MEMORY"
free -g | sed -n '1,3p'

sec "DISK (current directory and /var/lib/docker)"
df -h . 2>/dev/null | sed -n '1,2p'
[ -d /var/lib/docker ] && df -h /var/lib/docker 2>/dev/null | sed -n '2p'

sec "CURRENT LOAD"
echo "uptime: $(uptime | sed 's/.*up/up/')"
echo "busiest processes by CPU (name only):"
ps -eo pcpu,pmem,comm --sort=-pcpu 2>/dev/null | head -6

sec "DOCKER"
if have docker; then
  docker --version
  if docker info >/dev/null 2>&1; then
    echo "daemon: reachable without sudo"
    docker info 2>/dev/null | grep -E 'Server Version|Storage Driver|Cgroup Driver|Cgroup Version|CPUs|Total Memory|Docker Root Dir'
    echo "containers running now: $(docker ps -q | wc -l)"
    if docker image inspect apache/spark:3.5.3-python3 >/dev/null 2>&1; then
      echo "Spark image: already present"
      # CPU quota test: 0.25 CPU should make a CPU-bound loop take about 4x its CPU time
      docker run --rm --cpus=0.25 apache/spark:3.5.3-python3 python3 -c "
import time
t=time.time(); c=time.process_time(); s=0
for i in range(2000000): s+=i*i
print('CPU quota test: wall %.2fs, cpu %.2fs (ratio %.1f, expected about 4)' % (time.time()-t, time.process_time()-c, (time.time()-t)/max(time.process_time()-c,1e-9)))
" 2>&1 | tail -1
    else
      echo "Spark image: not present (will need: docker pull apache/spark:3.5.3-python3, about 540 MB)"
    fi
  elif ! pgrep -x dockerd >/dev/null 2>&1; then
    echo "daemon: NOT running (start it with: sudo systemctl start docker)"
  elif sudo -n true 2>/dev/null; then
    echo "daemon: needs sudo (passwordless sudo is available)"
  else
    echo "daemon: NOT reachable for this user (add the user to the 'docker' group or use sudo)"
  fi
else
  echo "docker: NOT installed"
fi

sec "TOOLS"
for t in git python3 pip3 java curl tmux screen; do
  if have "$t"; then
    case "$t" in
      java) v=$(java -version 2>&1 | grep -i version | head -1) ;;
      python3) v=$(python3 --version 2>&1) ;;
      git) v=$(git --version) ;;
      *) v="installed" ;;
    esac
    echo "$t: $v"
  else
    echo "$t: NOT installed"
  fi
done
if have python3; then
  python3 - <<'PY'
import importlib
for m in ("numpy", "pandas", "scipy", "statsmodels", "matplotlib"):
    try:
        print(f"python module {m}: {importlib.import_module(m).__version__}")
    except Exception:
        print(f"python module {m}: NOT installed")
PY
fi

sec "INTERNET ACCESS"
probe "Docker Hub" https://registry-1.docker.io/v2/
probe "PyPI" https://pypi.org/simple/numpy/
probe "GitHub" https://github.com/
if env | grep -qi '^https\?_proxy='; then echo "proxy variables: set"; else echo "proxy variables: not set"; fi

sec "LIMITS"
echo "open files (ulimit -n): $(ulimit -n)   max user processes (ulimit -u): $(ulimit -u)"
[ -r /proc/sys/kernel/pid_max ] && echo "pid_max: $(cat /proc/sys/kernel/pid_max)"

echo
echo "Report saved to $OUT - send this file (or paste its text)."
