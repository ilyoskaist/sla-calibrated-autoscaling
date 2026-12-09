> **Superseded.** The manuscript source is `paper/latex/sections/methods.tex`; this Markdown draft is kept for reference and is no longer updated.

# 3 Methods

Draft. Numbers in this section are read from the code and result files of the repository;
items still to be confirmed are marked TODO.

## 3.1 System model and service-level agreement

We consider a cluster of identical nodes that serves a stream of jobs. Each node runs one job
at a time; jobs that find all nodes busy wait in a single first-come-first-served queue. The
controller acts at the end of every control step of length Δ and decides how many nodes to
request or release. A requested node starts serving τ steps after the request (start-up delay);
a released node finishes its current job and leaves.

The service-level agreement (SLA) bounds the fraction of jobs that wait too long:

    P(W_q > t*) ≤ ε,                                                        (1)

where W_q is the time a job spends in the queue, t* a waiting-time threshold and ε the allowed
fraction. We call a job *late* if W_q > t*. Let n_t be the number of jobs that arrive in step t
and ℓ_t the number of them that are late. The quantity the SLA constrains is the job-weighted
late fraction V_T = Σ_{t<T} ℓ_t / Σ_{t<T} n_t. With t* ≤ Δ, ℓ_t is known exactly one step later:
every job of step t has by then either started or waited longer than t*.

Unless stated otherwise Δ = 5 min, τ = 3 steps (15 min) and t* = 1 min.

## 3.2 Workload forecast

The controller needs the number of arrivals τ steps ahead, when nodes requested now will be
ready. We use additive Holt–Winters smoothing with a daily season (m = 288 steps) and fixed
smoothing constants α = 0.3, β = 0.01, γ = 0.3; the first day initialises level and seasonal
terms. F_t denotes the forecast, made at the end of step t, of the arrivals in step t + τ.
The method does not depend on this choice: Section 4.2 repeats the experiments with a
last-value forecast, a seasonal autoregression and an oracle that knows the future count.

## 3.3 Sizing by the Erlang C delay formula

For a stationary M/M/c queue with arrival rate λ, service rate μ and offered load a = λ/μ < c,
the probability that a job has to wait is the Erlang C formula C(c, a), and

    P(W_q > t*) = C(c, a) · exp(−(cμ − λ) t*).                               (2)

The sizing rule returns the smallest number of nodes that satisfies the SLA for a given load:

    S(P; μ) = min{ c : C(c, a) · exp(−(cμ − λ) t*) ≤ ε },   λ = P / Δ,       (3)

where P is the number of arrivals per step the cluster is provisioned for. For non-exponential
service times the exponent is multiplied by 2/(1 + c_s²) (Allen–Cunneen approximation), c_s being
the coefficient of variation of the service time. Rule (3) assumes a stationary queue that has
reached steady state within a step; Section 4.1 measures how far real workloads are from that.

## 3.4 The calibrated reserve

Fig. 1 shows the control loop.

**Fig. 1** (`fig1_control_loop`). Control loop of the calibrated autoscaler. The reserve is the
only quantity driven by the service level; the forecaster and the service-rate estimate use
ordinary measurements.

A predictive rule provisions for the forecast plus a margin. We make the margin a single
scalar r_t, the *reserve*, measured in jobs per step, and provision for

    P_t = max(F_t + r_t, 0),      need_t = S(P_t; μ̂_t).                      (4)

The reserve is driven by the SLA outcome itself. At the end of step t, when the late count of
step t − 1 is known,

    r_t = max( r_{t−1} + g_t · (ℓ_{t−1} − ε n_{t−1}),  r_min ).               (5)

Each late job raises the reserve by g_t(1 − ε) and each on-time job lowers it by g_t ε, so the
reserve is stationary exactly when the late fraction equals ε. Update (5) is online gradient
descent on the pinball (quantile) loss, the recursion used by adaptive conformal inference;
the difference is the feedback signal — the number of jobs that actually broke the SLA instead
of the miscoverage of a forecast interval — and the fact that it is weighted by job counts.

The step size converts late jobs into load units:

    g = η · s / n̄,     s = max(σ̂, √F),                                       (6)

where σ̂ is the root-mean-square forecast error over the last day, √F a Poisson floor for
the error scale, n̄ a running mean of the number of jobs per step, and η a dimensionless gain.
With this normalisation a step in which all jobs are late raises the reserve by about η(1 − ε)
error scales. We use η = 0.1 throughout; Section 4.5 varies it. The step size is recomputed
once per day and held constant in between; the reason is the guarantee of Section 3.7, whose
bound contains the variation of 1/g. The floor r_min = −max_{s≤t} F_s only prevents the reserve
from drifting below the point where forecast plus reserve is zero. The reserve starts at r_0 = 0.

## 3.5 Scaling logic

Let A_t be the number of active nodes and B_t the number of nodes still starting.

- **Scale-up.** If need_t > A_t + B_t, the difference is requested immediately. There is no
  cooldown: a cooldown delays exactly the reaction the reserve relies on.
- **Scale-down.** Nodes are released only when no node is starting, and only down to
  max(need_{t−2}, need_{t−1}, need_t). Because need_t refers to step t + τ, releasing down to
  need_t alone would remove nodes that steps t + 1 … t + τ − 1 still require; the window of τ
  requirements holds them. Section 4.1 shows that this early release is the largest single
  source of SLA violations in rules that omit the window.

## 3.6 Online estimate of the service rate

Rule (3) needs μ. The controller keeps an exponential moving average of the mean service time
of completed jobs (weight 0.05 per step, using the jobs that arrived two steps earlier so that
most have finished) and sets μ̂_t to its reciprocal. Calibration alone would also absorb a change
in service time, since it only observes late jobs, but more slowly; Section 4.5 quantifies the
difference.

## 3.7 Long-run guarantee

Under three assumptions — bounded jobs per step and bounded step sizes; a non-decreasing sizing
rule that reaches a sufficient capacity for a large enough reserve; and feasibility, i.e. a
capacity within the cluster limit that, held for a bounded number of steps, keeps the late
fraction of a step within ε — the reserve stays bounded above and, for every horizon T,

    V_T ≤ ε + R · (1/g_1 + W_T) / Σ_{t<T} n_t,                                (7)

where R is the range of the reserve and W_T the upward variation of 1/g. With a constant step
size W_T = 0 and the excess equals (r_T − r_0)/(g Σ n) exactly, which vanishes as 1/T. Nothing
is assumed about the arrival process, the service-time distribution or the forecaster. The
statement and proof are in Appendix A; the argument instantiates the one used for adaptive
conformal inference and conformal decision theory, with a lemma that accounts for the start-up
delay and the scaling logic of Section 3.5.

## 3.8 Baselines

All policies run in the same simulator on the same jobs.

| Policy | Sizing | Margin / knob |
|---|---|---|
| Static | fixed N (peak, chosen in hindsight) | — |
| Reactive, utilisation | N = ⌈λ_t /(μ U*)⌉ from the current rate; scale-in below 0.9 N | U* ∈ {0.40, …, 0.90} |
| Reactive, Erlang C | rule (3) on the current rate | ε' ∈ {0.001, …, 0.2} |
| Predictive rule with fixed margin | forecast + k·σ̂, utilisation or Erlang C sizing, 3-step cooldown, immediate release | k ∈ {0, …, 3} |
| Uncalibrated Erlang C | rule (3) on the forecast, immediate release | target ε |
| Uncalibrated Erlang C + hold | rule (3) on the forecast with the logic of Section 3.5 and η = 0 | target ε |
| ACI + Erlang C | forecast + conformal quantile of the last day's forecast errors; the miscoverage level follows adaptive conformal inference with step 0.01 | α = ε, or swept over {0.005, …, 0.5} |
| BACC control + Erlang C | the risk-tolerance control of BACC as published: ratio scores, pacing, remaining-budget ceiling (see below) | target ε |
| SLO-paced conformal + Erlang C (ablation) | forecast + quantile of additive forecast errors; level moved by e = max(rolling 3 h, cumulative late fraction) − ε with step 1.0 when e > 0 and 0.2 otherwise, clipped to [0.001, 0.5]; no ceiling | target ε |
| Calibrated (this paper) | Sections 3.2–3.6 | target ε |

The predictive rule with fixed margin is the rule of our earlier project report
(N = ⌈(ŷ + kσ)/(μU*)⌉).

*BACC control* transcribes Section III of [Liu2026] (v2) with its published configuration, for a
decision at every control step. Each completed step gives a score s = (y + c)/(ŷ + c), clipped
to [1/20, 20], where ŷ is the forecast made τ steps earlier; the last 12 hours of scores are kept.
For a risk tolerance a the calibrated demand is (ŷ + c)·s₍ⱼ₎ − c with j = min(m, ⌈(m + 1)(1 − a)⌉).
The tolerance is paced by e = max(rolling 24-hour, cumulative violation rate) − ε with steps 1.0
(e > 0) and 0.2 (e ≤ 0) within [0.2ε, 0.9], starting from ε, and then capped by the
remaining-budget ceiling of [Liu2026, eqs. (10)–(12)] over the evaluation period, with lower
bound 0.1ε. The score constant c is not reported; we use c = 1 job per step and check c = 10
and c = 50 (about the mean load per step). Two parts of BACC are replaced: the measured
load–violation profile used for sizing becomes Erlang C rule (3), so that all rules size alike,
and the per-minute early trigger is dropped because our controller already decides at every step.
*SLO-paced conformal* is an earlier, simplified version of the same feedback law (additive scores,
a 3-hour rolling window, no ceiling), kept as an ablation. All conformal baselines and the
calibrated rule share the scale-up/hold logic.

Swept families (utilisation, k, α) are compared at equal SLA by interpolating their
cost–violation curve at the target; this gives them a knob chosen in hindsight per trace.

## 3.9 Workloads

Arrival patterns come from three public traces, giving five series (Table 2).

| Series | Source | Length | Peak / mean (5-min) | CV of 5-min counts | Warm-up |
|---|---|---|---|---|---|
| Azure Functions, all triggers | Azure Functions 2019 (Shahrad et al., USENIX ATC 2020) | 14 days | 1.84 | 0.10 | 4 days |
| Azure Functions, HTTP | same, HTTP-triggered functions | 14 days | 4.61 | 0.14 | 4 days |
| Azure LLM, conversation | Azure LLM inference 2024 (Stojkovic et al., HPCA 2025) | 7 days | 1.81 | 0.30 | 2 days |
| Azure LLM, code | same | 7 days | 3.30 | 0.85 | 2 days |
| Google cluster, jobs | Google cluster trace 2011 (Reiss et al.), job submissions | 29 days | 4.91 | 0.47 | 7 days |

Each trace is reduced to arrival counts per minute. The simulator needs individual jobs at a
load a small cluster can serve, so the counts are rescaled to a mean of 10 jobs per minute and
arrivals are drawn as a Poisson process whose rate follows the rescaled counts minute by minute;
within a minute arrival times are uniform. This keeps the shape of the real load (daily cycle,
ramps, bursts at minute resolution) and adds Poisson noise below that resolution; it is an
assumption, since the Azure Functions trace does not record individual arrival times.
Service times are independent of the trace: exponential with mean 2 min, so the mean offered
load is 20 nodes; log-normal service times with coefficient of variation 0.5 and 2 are used as
a sensitivity check. The first days of each series (Table 2) warm up the forecaster and the
controller and are excluded from all metrics. Appendix B describes the extraction, the
anomalies of the Google series (gaps, a burst day, resubmissions), which were kept, and the
generation of jobs.

## 3.10 Simulator

The simulator is an event-driven FCFS multi-server queue advanced one control step at a time.
Within a step the number of nodes is constant; when it decreases, running jobs complete and no
new job starts until fewer nodes are busy than allowed. It was validated against the analytic
value (2) for stationary input and reproduces the Erlang C table of our earlier report. Every
configuration is run with 10 independent seeds for arrivals and service times.

## 3.11 Spark testbed

To test the controller against a real scheduler, real process start-up and measurement noise,
we run it on an Apache Spark 3.5.3 standalone cluster in Docker on one server (Intel Core
i9-14900KF, 32 logical CPUs, 123 GB RAM, Ubuntu 26.04).

- **Cluster.** One master, one driver (PySpark, FIFO scheduling) and up to 48 workers. Each
  worker offers one core and is limited to 0.25 CPU by the container runtime; workers are pinned
  to 16 efficiency cores, master and driver to 8 other cores.
- **Jobs.** Each job is one Spark job with a single task that runs a pure-Python k-means
  iteration whose size sets its duration. The queueing delay is the time from submission to the
  moment the task starts computing on a worker.
- **Time compression.** One trace minute is replayed in one second: Δ = 5 s, τ = 15 s,
  mean service time 2 s, t* = 1 s. The arrival pattern is the Azure LLM conversation series,
  one day of history and two or five days of control (576 or 1,440 steps), at a mean of
  6.86 jobs per second.
- **Start-up.** A requested worker container is launched so that it registers about τΔ after
  the request; a calibration run measures the real container and JVM start-up, which is
  subtracted from the emulated delay.
- **Cold start.** The first task on a fresh executor pays a JVM and Python start-up of a few
  hundred milliseconds of CPU. Under the 0.25-CPU limit and 60× compression this would amount to
  several trace minutes, which no uncompressed deployment sees, so the CPU limit is applied when
  the first task starts computing. Without this, most violations of every policy came from first
  tasks on new workers (Appendix C).
- **Controller.** A host-side process reads arrivals, start and completion events, computes the
  decision with the same code as the simulator and adds or removes worker containers.
- **Runs.** Each policy is run three times with different seeds; the first 60 steps of each run
  are excluded. Per-machine calibration fixes the task size that gives the nominal service time.

Policies on the testbed: the calibrated rule and reactive utilisation scaling with U* = 0.55
over five days; and over two days the calibrated rule (step size refreshed once a day or at every
step), Erlang C without calibration with and without the hold rule, and reactive utilisation
scaling with U* ∈ {0.45, 0.55, 0.70}.

## 3.12 Metrics and statistical analysis

- **SLA violation**: percentage of jobs with W_q > t* among jobs arriving after the warm-up.
- **Over-provisioning**: node time divided by the total service time of those jobs, minus one.
  Zero means every node was busy all the time; the metric is independent of the cluster scale.
- **Cost at equal SLA**: the over-provisioning a policy needs to reach a given violation rate
  (for calibrated policies the run with ε equal to that rate, counted as reached if the achieved
  rate is at most 1.25 times the target; for swept policies by log-linear interpolation).

Means are reported with 95 % confidence intervals (Student t over seeds). Policies are compared
on the same trace and seed; differences are tested with the Wilcoxon signed-rank test over all
trace–seed pairs. On the testbed, with three runs per policy, individual values are reported
next to the intervals and statistical conclusions rest on the simulation.
