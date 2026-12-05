"""Docker-based Spark standalone cluster helpers (run on the host)."""
import json
import os
import subprocess
import time
import urllib.request

IMAGE = "apache/spark:3.5.3-python3"
NET = "sparknet"
# CPU pinning (docker --cpuset-cpus syntax, e.g. "16-31"); empty = no pinning.
WORKER_CPUSET = os.environ.get("WORKER_CPUSET", "")
INFRA_CPUSET = os.environ.get("INFRA_CPUSET", "")
DRIVER_CPUS = os.environ.get("DRIVER_CPUS", "1.0")


def _pin(cpuset):
    return ["--cpuset-cpus", cpuset] if cpuset else []
HERE = os.path.dirname(os.path.abspath(__file__))
_opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))   # container IPs are local


def sh(*cmd, check=True):
    r = subprocess.run(cmd, capture_output=True, text=True)
    if check and r.returncode != 0:
        raise RuntimeError(" ".join(cmd) + "\n" + r.stderr)
    return r.stdout.strip()


def ip_of(name):
    return sh("docker", "inspect", "-f", "{{range .NetworkSettings.Networks}}{{.IPAddress}}{{end}}", name)


def cleanup():
    names = sh("docker", "ps", "-aq", "--filter", "label=autoscale-testbed", check=False).split()
    if names:
        sh("docker", "rm", "-f", *names, check=False)


def start_master():
    sh("docker", "network", "create", NET, check=False)
    sh("docker", "run", "-d", "--name", "spark-master", "--hostname", "spark-master", "--network", NET,
       "--label", "autoscale-testbed", *_pin(INFRA_CPUSET), IMAGE, "/opt/spark/bin/spark-class",
       "org.apache.spark.deploy.master.Master", "--host", "spark-master")
    return ip_of("spark-master")


def start_worker(i, shared_dir):
    """Starts unthrottled so that the JVMs boot quickly; throttle() is applied once it serves."""
    name = f"spark-w{i}"
    sh("docker", "run", "-d", "--name", name, "--hostname", name, "--network", NET,
       "--label", "autoscale-testbed", "--memory", "1100m", *_pin(WORKER_CPUSET),
       "-v", f"{shared_dir}:/shared", IMAGE, "/opt/spark/bin/spark-class",
       "org.apache.spark.deploy.worker.Worker", "spark://spark-master:7077", "-c", "1", "-m", "600m")
    return name


def throttle(name, cpus):
    sh("docker", "update", "--cpus", str(cpus), name, check=False)


def stop_worker(name):
    """Asynchronous: the control loop must not wait for the container to disappear."""
    subprocess.Popen(["docker", "rm", "-f", name], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def start_driver(shared_dir, schedule_file):
    sh("docker", "run", "-d", "--name", "spark-driver", "--hostname", "spark-driver", "--network", NET,
       "--label", "autoscale-testbed", "--cpus", DRIVER_CPUS, *_pin(INFRA_CPUSET),
       "-v", f"{shared_dir}:/shared", "-v", f"{HERE}:/code:ro",
       IMAGE, "/opt/spark/bin/spark-submit", "--master", "spark://spark-master:7077",
       "--conf", "spark.driver.host=spark-driver", "--conf", "spark.driver.memory=1g",
       "/code/driver_workload.py", f"/shared/{schedule_file}", "/shared/events.jsonl", "spark://spark-master:7077")
    return ip_of("spark-driver")


def executors(driver_ip, app_id):
    """Active executors of the application: {worker hostname or ip: active task count}."""
    url = f"http://{driver_ip}:4040/api/v1/applications/{app_id}/executors"
    with _opener.open(url, timeout=3) as r:
        data = json.load(r)
    return {e["hostPort"].split(":")[0]: e["activeTasks"] for e in data if e["id"] != "driver"}
