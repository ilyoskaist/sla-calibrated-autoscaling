"""Testbed probe: worker start-up time, service time per work unit, scheduling overhead."""
import collections
import json
import os
import sys
import time
from cluster import *

SH = sys.argv[1]
cleanup()
for f in ("events.jsonl", "t0"):
    if os.path.exists(os.path.join(SH, f)):
        os.remove(os.path.join(SH, f))
start_master()
time.sleep(4)
sizes = [2000] * 6 + [4000] * 6 + [8000] * 6 + [16000] * 6
json.dump([[i * 1.5, u] for i, u in enumerate(sizes)], open(SH + "/sched.json", "w"))
t = time.time()
w = [start_worker(i, SH) for i in range(2)]
dip = start_driver(SH, "sched.json")
app = None
while app is None and time.time() - t < 90:
    time.sleep(0.5)
    if os.path.exists(SH + "/events.jsonl"):
        for l in open(SH + "/events.jsonl"):
            e = json.loads(l)
            if e["e"] == "ready":
                app = e["app"]
print("driver ready after", round(time.time() - t, 1), "s", app)
while len(executors(dip, app)) < 2:
    time.sleep(0.3)
print("executors", executors(dip, app))
for n in w:
    throttle(n, 0.25)
for i in (2, 3, 4):
    t = time.time()
    n = start_worker(i, SH)
    ip = ip_of(n)
    while ip not in executors(dip, app) and time.time() - t < 60:
        time.sleep(0.1)
    print("new worker start-up", round(time.time() - t, 2), "s")
    stop_worker(n)
open(SH + "/t0", "w").write(str(time.time() + 2))
time.sleep(len(sizes) * 1.5 + 12)
d = collections.defaultdict(list)
for l in open(SH + "/events.jsonl"):
    e = json.loads(l)
    if e["e"] == "d":
        d[e["units"]].append((e["end"] - e["start"], e["start"] - e["t"]))
    if e["e"] == "x":
        print(e)
for u, v in sorted(d.items()):
    print(u, "n", len(v), "service s", [round(a, 2) for a, _ in v], "wait s", [round(b, 2) for _, b in v])
