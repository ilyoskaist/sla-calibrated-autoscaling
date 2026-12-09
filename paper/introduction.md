> **Superseded.** The manuscript source is `paper/latex/sections/introduction.tex`; this Markdown draft is kept for reference and is no longer updated.

# 1 Introduction

Draft. Citation keys in square brackets refer to `paper/references_status.md`; numbers come from
the files named in `paper/outline.md`. Items marked TODO must be settled before submission.

---

Elastic clusters let an operator pay only for the capacity a workload needs at each moment, and
autoscaling is the mechanism that decides how much that is [Lorido-Botran2014; Qu2018]. For
batch and interactive analytics the service level that matters to users is usually stated on
waiting time: a job should start within a time *t*\* of its submission, and at most a fraction ε of
jobs may wait longer. The operator's problem is to keep the fraction of late jobs at or below ε
with as few nodes as possible, although new nodes take several minutes to become usable and the
load changes within that time.

Two families of rules are in use. Reactive rules, such as the target-utilisation loop of the
Kubernetes Horizontal Pod Autoscaler [HPA-docs], add capacity after the load has risen, so the
start-up delay is paid in late jobs unless the utilisation target is set low enough to keep
permanent slack. Predictive rules forecast the load one start-up delay ahead and size the cluster
for the forecast [Roy2011; Calheiros2015; Bauer2019]. A forecast is never exact, so every
predictive rule adds a safety margin: a multiple of the forecast's standard error, a quantile of a
probabilistic forecast, a padding term, or a confidence level
[Shen2011; Flunkert2020; Pan2023; Hang2024]. In each case the margin is a parameter that the
operator sets. None of these parameters is the SLA itself, and the value that yields a late
fraction of ε depends on the workload, the forecaster, the service-time distribution and the
platform.

Queueing theory seems to offer a way out. The Erlang C formula gives the number of servers for
which the probability of waiting longer than *t*\* is at most ε, so a predictive rule could take
the forecast as the arrival rate and read the cluster size off the formula with no margin to tune.
Production systems do combine forecasts with such models [Zhou2023]. The formula, however, assumes
a stationary queue with a known arrival rate, and the staffing literature has long shown that
applying it period by period under time-varying demand misses delay targets [Green2001;
Green2007]. We measure the size of that miss for cluster autoscaling. On five public traces a
forecast-plus-Erlang-C rule sized for ε = 5 % leaves 19.6 % of jobs late on average, and the miss
ranges widely across traces. A step-by-step decomposition shows where it comes from. With a
perfect forecast and a scale-down rule that holds capacity for three steps, the same formula
leaves 0.75 % of jobs late; the formula is therefore conservative, and the miss is produced by
early release of nodes and by forecast error, in proportions that differ from trace to trace.
A fixed correction cannot remove an error whose size and sign depend on the workload.

This paper replaces the tuned margin by a quantity that is calibrated online against the SLA
itself. The autoscaler keeps a scalar reserve *r*, adds it to the load forecast before applying
Erlang C, and after every control step moves it by a step proportional to ℓ − ε·*n*, where *n* is
the number of jobs that started in the step and ℓ the number of them that waited longer than
*t*\*. The reserve rises while more than a fraction ε of jobs are late and falls otherwise. The
only inputs are the target ε and the job waiting times that the cluster manager already records.
Forecast error, start-up delay, mis-estimated service time and platform overheads all act on the
same observed quantity and are absorbed by the same reserve, without a model of any of them.

The update has the form of adaptive conformal inference [Gibbs2021] with the realised decision
loss in place of a coverage indicator, as in rolling risk control [Feldman2022] and conformal
decision theory [Lekeufack2023]. We are not the first to drive such a recursion with service-level
violations in an autoscaler: BACC [Liu2026] sets a conformal risk level from the observed
violation rate and a remaining-budget ceiling, and HARP [Luo2026] shifts a coverage target by an
error-budget signal. Neither states a guarantee on the achieved violation rate, and both use
asymmetric or clipped updates whose settings are chosen by the designer. Our contribution is to give the recursion a form for which a guarantee can be
proved in the queueing setting, where late jobs depend on the backlog left by earlier decisions
and feedback arrives after the start-up delay, and to test it against the alternatives on traces
and on a real cluster.

The contributions are as follows.

1. **A diagnosis of why Erlang C sizing misses a waiting-time target.** A nine-rung decomposition
   on five traces separates the effects of the formula, the forecast, the start-up delay and the
   scale-down logic, and shows that the miss comes from the last three (Section 4.1).
2. **A calibrated autoscaling rule with one meaningful input.** The rule combines a load forecast,
   Erlang C sizing, a reserve updated from the count of late jobs, an online estimate of the mean
   service time, and scale-down with a hold (Section 3). It needs no margin, confidence level or
   utilisation target.
3. **A long-run guarantee.** Under a feasibility condition on the cluster limit, the fraction of
   late jobs over *T* steps exceeds ε by at most a term that vanishes as the number of jobs grows,
   for any arrival sequence, service-time distribution and forecaster (Theorems 1 and 2). With a
   constant step size the excess is given by an exact identity, which we verify numerically on
   90 runs.
4. **A trace-driven evaluation with paired statistics.** On five traces and ten seeds the rule
   achieves 5.02 ± 0.05 % late jobs for a 5 % target and 0.99 ± 0.03 % for a 1 % target with the
   same settings. At equal service level it uses 13.5 percentage points less over-provisioning
   than utilisation-based reactive scaling. A coverage-driven conformal baseline with its level
   chosen in hindsight for each trace is 2.5 points cheaper; with its level set to ε it
   over-delivers tenfold. The budget-paced control of [Liu2026], transcribed with its published
   configuration, meets the target with a margin (4.0 %) at two to three times the
   over-provisioning.
5. **A testbed evaluation.** On an Apache Spark cluster in containers the rule, started from a
   zero reserve, leaves 5.11 ± 0.61 % of jobs late over five-day runs, although service is slower
   and start-up more variable than in the simulator. Erlang C sizing without the reserve, which
   the simulator predicts to be almost on target, leaves 27 % late, and a hand-tuned reactive rule
   uses about 11 % more worker nodes and still misses the target (7.5 %).

The paper does not claim that the calibrated rule is the cheapest policy: a rule with a parameter
chosen in hindsight can be cheaper, and a perfect forecast would save a further 18 points of
over-provisioning. What the rule offers is that the service level is met without choosing that
parameter. The guarantee is on the long-run average and says nothing about any single hour.

Section 2 reviews related work. Section 3 describes the system model, the rule, the guarantee and
the experimental method. Section 4 reports the results, Section 5 discusses limitations and
practical use, and Section 6 concludes. Proofs are in Appendix A.
