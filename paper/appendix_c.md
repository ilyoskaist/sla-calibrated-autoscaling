> **Superseded.** The manuscript source is `paper/latex/sections/appendix_c.tex`; this Markdown draft is kept for reference and is no longer updated.

# Appendix C  Testbed calibration and cold-start handling

Draft. Scripts: `testbed/calibrate.py`, `testbed/run_testbed.py`, `testbed/analyze.py`;
results in `results/testbed_server/` (first campaign) and `results/testbed_server_v2/`.

## C.1 Calibration of service time and start-up

Two quantities of the testbed depend on the machine and are measured before a campaign.

*Task size.* A job runs a pure-Python k-means pass over a number of points chosen so that its
duration equals the drawn service time. The calibration starts four throttled workers, submits
60 jobs of 60,000 points 0.8 s apart, discards the first ten (interpreter warm-up) and divides
the size by the median duration. On the server this gave 58,264 points per second. During the
campaigns the median ratio of measured to nominal duration was 1.06–1.09 (Table C1): jobs run
6–9 % slower than nominal, presumably because of contention among up to 48 workers on 16 cores,
which the calibration with four workers does not see.

*Start-up reserve.* The controller assumes that a requested worker serves after τ steps (15 s).
Part of that time is the real start-up of a container and its Spark executor. The calibration
starts three workers at once, four times, and measures the time until each registers with the
driver; the reserve is the 90th percentile plus 1 s, at most 14 s. On the server this gave
4.82 s. The controller therefore launches a requested worker 15 − 4.82 = 10.18 s after the
request, so that a worker with a typical start-up registers after about 15 s.

## C.2 Start-up times during the campaigns

**Table C1** Real start-up time of worker containers (launch to registration) and service-time
ratio, five-day runs unless stated; all three seeds pooled.

| Policy | Start-ups | Median, s | 90th pct., s | 99th pct., s | Above reserve | Above reserve + 5 s | Service ratio |
|---|---|---|---|---|---|---|---|
| Calibrated | 2,173 | 4.10 | 6.52 | 11.01 | 34.9 % | 2.1 % | 1.06 |
| Reactive, U* = 0.55 | 5,280 | 7.03 | 14.50 | 20.51 | 76.3 % | 27.7 % | 1.09 |
| Uncalibrated + hold (2 days) | 834 | 4.04 | 6.01 | 9.50 | 32.6 % | 0.8 % | 1.07 |

Start-up is slower when many workers start together. The reactive rule adds 2.4 times as many
workers as the calibrated rule over the same five days, because it follows the current load up
and down, and three quarters of its workers arrive later than the controller assumes, a quarter
by more than 5 s (5 trace minutes). The calibrated rule and Erlang C with hold change the
cluster size less often and see the start-up the calibration measured. This is one reason why
reactive scaling performs much worse on the testbed than in the simulator, where start-up is
exactly τ.

## C.3 Cold start of a new executor

The first task on a fresh executor pays for starting the Python worker and loading the
k-means code, a few hundred milliseconds of CPU. A deployment at real time scale would hardly
notice this, but under 60× compression and a 0.25-CPU limit it becomes several seconds of
compressed time, that is, several trace minutes, and the job is late. In the first campaign the
CPU limit was applied as soon as a worker registered, and this artefact dominated: policies that
add many workers were penalised for an effect that does not exist at the real time scale.

From the second campaign on, a worker runs without the CPU limit until its first task starts
computing (signalled by a marker file the task writes), or for at most 10 s after registration,
and is then limited to 0.25 CPU. The first task's own computation is therefore still throttled
for most of its duration; only the interpreter start-up is not. Table C2 compares the two
campaigns on the same jobs.

**Table C2** Effect of the cold-start handling (two-day runs, three seeds, target 5 %).

| Policy | Late jobs, limit at registration | Late jobs, limit at first task | Workers, first / second | Late jobs that were the first job on a new worker (second campaign) |
|---|---|---|---|---|
| Calibrated (step size every step) | 5.53 % | 5.34 % | 23.68 / 22.75 | 4 % |
| Reactive, U* = 0.45 | 5.92 % | 2.25 % | 30.31 / 30.36 | — |
| Reactive, U* = 0.55 | 9.50 % | 5.48 % | 25.27 / 25.24 | 13 % |
| Reactive, U* = 0.70 | 30.72 % | 23.97 % | 20.34 / 20.15 | — |
| Uncalibrated Erlang C | 47.72 % | 47.05 % | 18.40 / 18.17 | 3 % |

The handling mainly helps the reactive rule, which adds many workers: at U* = 0.55 its late
fraction falls from 9.5 % to 5.5 %. The calibrated rule reaches the target in both campaigns;
with the cold start removed it needs one worker fewer, because the reserve no longer has to cover
the artefact. All results in Section 4.7 come from the second campaign. In it, jobs that were the
first on a new worker account for 4 % of the late jobs of the calibrated rule and 13 % of those
of the reactive rule. (The first campaign did not record the worker of each job, so this share
cannot be given for it.)

## C.4 Isolation from other load on the server

The server also ran an unrelated GPU workload on its performance cores. Workers were pinned to
the 16 efficiency cores and the Spark master and driver to 8 other cores, so that the remaining
cores were left to that workload. We did not measure its effect on the testbed; it is one
possible source of the service-time variation in Table C1.
