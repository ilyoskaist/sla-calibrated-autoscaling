"""Measures the testbed on this machine and writes calibration.json:
  units_per_sec   k-means points a throttled worker processes per second
  boot_reserve_s  time to reserve for a worker container to join (90th percentile + 1 s)
Usage: python calibrate.py <scratch_dir>
"""
import json
import os
import sys
import time
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "src"))
from cluster import *                 # noqa: E402
from run_testbed import Tail, CPUS    # noqa: E402

UNITS = 60000


def main(d):
    os.makedirs(d, exist_ok=True)
    os.chmod(d, 0o777)
    for f in os.listdir(d):
        os.remove(os.path.join(d, f))
    cleanup()
    start_master()
    time.sleep(4)
    n_jobs = 60
    json.dump([[i * 0.8, UNITS] for i in range(n_jobs)], open(os.path.join(d, "sched.json"), "w"))
    names = [start_worker(i, d) for i in range(4)]
    dip = start_driver(d, "sched.json")
    tail = Tail(d)
    while tail.app is None:
        time.sleep(0.5)
        tail.poll()
    while len(executors(dip, tail.app)) < 4:
        time.sleep(0.3)
    for n in names:
        throttle(n, CPUS)
    boots = []
    for rnd in range(4):                       # three workers at a time, as in a scale-up burst
        t = time.time()
        new = [start_worker(100 + rnd * 3 + j, d) for j in range(3)]
        ips = {ip_of(n): n for n in new}
        seen = set()
        while len(seen) < 3 and time.time() - t < 90:
            ex = executors(dip, tail.app)
            for ip in ips:
                if ip in ex and ip not in seen:
                    seen.add(ip)
                    boots.append(time.time() - t)
            time.sleep(0.1)
        for n in new:
            stop_worker(n)
        time.sleep(2)
    open(os.path.join(d, "t0"), "w").write(repr(time.time() + 2))
    time.sleep(n_jobs * 0.8 + 15)
    tail.poll()
    durs = np.array([e - s for s, e in tail.done.values()])[10:]      # skip JVM/Python warm-up
    cleanup()
    cal = {"units_per_sec": float(UNITS / np.median(durs)),
           "boot_reserve_s": float(min(14.0, np.percentile(boots, 90) + 1.0)),
           "service_s_median": float(np.median(durs)), "service_s_cv": float(durs.std() / durs.mean()),
           "boot_s": [round(b, 2) for b in boots], "jobs_measured": int(len(durs))}
    json.dump(cal, open(os.path.join(HERE, "calibration.json"), "w"), indent=1)
    print(json.dumps(cal, indent=1))


if __name__ == "__main__":
    main(sys.argv[1])
