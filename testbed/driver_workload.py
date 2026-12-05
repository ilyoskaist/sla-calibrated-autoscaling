"""Runs inside the Spark driver container.

Replays an arrival schedule against the Spark standalone cluster. Every job is a
small k-means clustering executed as one Spark task, so one worker (1 core) serves
one job at a time and Spark's FIFO scheduler provides the FCFS queue.
Events are appended to /shared/events.jsonl:
  {"e":"a","id":..,"t":..}                       job submitted
  {"e":"d","id":..,"t":..,"start":..,"end":..,"host":..,"units":..}   job finished
"""
import json
import sys
import threading
import time
from pyspark import SparkConf, SparkContext


def kmeans_job(arg):
    """Lloyd's k-means on `units` pseudo-random 2-D points (pure Python, CPU-bound)."""
    import random
    import socket
    import time as _t
    jid, units = arg
    start = _t.time()
    try:                                   # start marker for the controller's SLA feedback
        with open("/shared/starts-%s.log" % socket.gethostname(), "a") as f:
            f.write("%d %.3f\n" % (jid, start))
    except Exception:
        pass
    rnd = random.Random(jid)
    pts = [(rnd.random(), rnd.random()) for _ in range(units)]
    k = 4
    cen = pts[:k]
    for _ in range(5):
        sx, sy, cnt = [0.0] * k, [0.0] * k, [0] * k
        for x, y in pts:
            best, bd = 0, 1e9
            for j in range(k):
                d = (x - cen[j][0]) ** 2 + (y - cen[j][1]) ** 2
                if d < bd:
                    best, bd = j, d
            sx[best] += x
            sy[best] += y
            cnt[best] += 1
        cen = [(sx[j] / cnt[j], sy[j] / cnt[j]) if cnt[j] else cen[j] for j in range(k)]
    return jid, start, _t.time(), socket.gethostname()


def main(schedule_path, out_path, master):
    sched = json.load(open(schedule_path))          # list of [offset_seconds, units]
    conf = (SparkConf().setMaster(master).setAppName("autoscale-testbed")
            .set("spark.executor.cores", "1").set("spark.executor.memory", "480m")
            .set("spark.locality.wait", "0").set("spark.python.worker.reuse", "true")
            .set("spark.task.maxFailures", "8").set("spark.ui.showConsoleProgress", "false")
            .set("spark.scheduler.listenerbus.eventqueue.capacity", "20000"))
    sc = SparkContext(conf=conf)
    sc.setLogLevel("ERROR")
    out = open(out_path, "a", buffering=1)
    lock = threading.Lock()

    def emit(obj):
        with lock:
            out.write(json.dumps(obj) + "\n")

    def run(jid, units):
        t_arr = time.time()
        emit({"e": "a", "id": jid, "t": t_arr})
        try:
            _, start, end, host = sc.parallelize([(jid, units)], 1).map(kmeans_job).collect()[0]
            emit({"e": "d", "id": jid, "t": t_arr, "start": start, "end": end, "host": host, "units": units})
        except Exception as ex:                      # noqa
            emit({"e": "x", "id": jid, "t": t_arr, "err": str(ex)[:200]})

    emit({"e": "ready", "t": time.time(), "app": sc.applicationId})
    # wait for the controller's start signal so that both sides share t0
    while True:
        try:
            t0 = float(open("/shared/t0").read())
            break
        except Exception:
            time.sleep(0.2)
    threads = []
    for jid, (off, units) in enumerate(sched):
        delay = t0 + off - time.time()
        if delay > 0:
            time.sleep(delay)
        th = threading.Thread(target=run, args=(jid, int(units)), daemon=True)
        th.start()
        threads.append(th)
    for th in threads:
        th.join(timeout=600)
    emit({"e": "end", "t": time.time()})
    sc.stop()


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2], sys.argv[3])
