> **Superseded.** The manuscript source is `paper/latex/sections/appendix_b.tex`; this Markdown draft is kept for reference and is no longer updated.

# Appendix B  Trace preparation

Draft. Scripts: `src/download_data.sh` (raw traces, about 4 GB), `src/prep_traces.py`
(per-minute series in `data/series/`), `src/queue_sim.py` (`make_jobs`).

## B.1 Sources and extraction

**Azure Functions 2019** [Shahrad2020]. Fourteen daily files give the number of invocations of
every function in every minute. The series *Functions (all)* is the sum over all functions; the
series *Functions (HTTP)* is the sum over functions whose trigger is `http`. Both cover 20,160
minutes without gaps.

**Azure LLM inference 2024** [Stojkovic2025]. The conversation and code traces list one request
per line with a timestamp. Timestamps are floored to the minute and counted; minutes without
requests would be filled with zeros, but none occur. Each series covers 10,080 minutes.

**Google cluster trace 2011** [Reiss2011]. From the `job_events` table we count SUBMIT events
(event type 0) per minute of trace time, which starts 600 s after the origin of the timestamps.
Events with timestamp 0 are dropped: they describe jobs that existed before the trace began, not
arrivals. The series covers 41,760 minutes (29 days).

## B.2 Properties and anomalies

**Table B1** Per-minute series before rescaling.

| Series | Minutes | Mean per minute | Max / median | Minutes with no arrivals | Notes |
|---|---|---|---|---|---|
| Functions (all) | 20,160 | 619,832 | 2.0 | 0 | daily means 562–656 thousand |
| Functions (HTTP) | 20,160 | 139,485 | 5.6 | 0 | short bursts on day 9 |
| LLM (conversation) | 10,080 | 2,709 | 1.9 | 0 | |
| LLM (code) | 10,080 | 1,667 | 5.9 | 0 | |
| Google (jobs) | 41,760 | 16.0 | 11.0 | 101 | see below |

The Azure series need no cleaning. The Google series has three features that a reader of the
trace may know as anomalies. We kept all of them, because an autoscaler in production would see
them too, but they explain why this series is the hardest in every experiment.

- *Gaps.* 101 minutes have no submissions, spread over 22 of the 29 days; the longest gap is
  12 minutes (day 9). We did not check whether they are monitoring gaps or genuinely idle
  minutes, and they are left as zeros.
- *A burst day.* Day 17 has a mean of 30.9 submissions per minute, twice the typical 13–18, and
  contains the five busiest minutes of the trace (up to 154 submissions).
- *Resubmissions.* A job that is evicted or fails may be submitted again and then produces
  another SUBMIT event. We count every SUBMIT event, so resubmissions appear as arrivals. This
  matches what a scheduler sees but makes the series burstier than the stream of new jobs.

Five-minute aggregates, which the controller observes, are summarised in Table 2 of Section 3.9.

## B.3 From counts to jobs

The traces fix the shape of the load, not its scale; a series with 600,000 invocations per minute
cannot be replayed on a cluster of tens of nodes. For every series and seed:

1. The per-minute counts c_m are scaled to rates λ_m = c_m · R / c̄, where c̄ is the mean of the
   whole series and R = 10 jobs per minute in the simulations (R = 6.86 jobs per second of
   compressed time on the testbed).
2. The number of jobs in minute m is drawn from a Poisson distribution with mean λ_m, and their
   arrival times are uniform within the minute.
3. Service times are drawn independently of the arrivals: exponential with mean 2 minutes, or
   log-normal with coefficient of variation 0.5 or 2 and the same mean. In the regime-change
   experiment every service time after the change point is multiplied by 1.5.

The scale R gives a mean offered load of 20 nodes, large enough for Erlang C to matter and small
enough for ten seeds of every configuration. Because the scaling uses the mean of the whole
series, the warm-up days and the evaluation period are on the same scale.

## B.4 Warm-up and evaluation periods

The first days of each series (4 for the Azure Functions series, 2 for the LLM series, 7 for
Google) are used to choose the Holt–Winters constants by a grid search on the three-step-ahead
error and to start the controller; they are excluded from every metric. The evaluation periods
are therefore 10, 10, 5, 5 and 22 days long. The testbed replays day 1 of the LLM conversation
series as forecaster history and days 2–3 (two-day runs) or 2–6 (five-day runs) under control.

## B.5 Data availability

The raw traces are public (Azure Public Dataset; Google cluster-data). The derived per-minute
series, all scripts and the raw results of every run are in the project repository.
(TODO: give the public repository URL or archive DOI at submission.)
