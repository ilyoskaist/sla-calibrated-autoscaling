> **Superseded.** The manuscript source is `paper/latex/sections/discussion.tex`; this Markdown draft is kept for reference and is no longer updated.

# 5 Discussion

Draft. Numbers are those of Section 4.

---

## 5.1 What calibration provides

**A service level without a knob, not the lowest cost.** The calibrated rule is accurate and is
not the cheapest policy in our comparison. Its late fraction follows the target on every trace,
with every forecaster and for every service-time variability we tried, and on a real cluster
whose behaviour the simulator did not predict. A policy with a free parameter can cost less when
that parameter is set well: adaptive conformal inference with its level chosen in hindsight is
2.5 points cheaper. That saving is available only to someone who already knows the right level,
and the level differs between traces by a factor of three; the value that suits one workload
leaves 29 % of jobs late on another. The calibrated rule gives up those 2.5 points in exchange
for needing no search. For an operator with many workloads, or one workload that changes, we
consider this the better trade.

**Why a scalar reserve costs more than a tuned quantile.** The reserve is one number added to the
forecast at every load level. Forecast errors are larger at peaks than in quiet hours, and an
interval built from recent errors widens and narrows accordingly, whereas the reserve carries the
peak margin into the quiet hours. A reserve that scales with the forecast, or a calibrated
multiplier on a forecast interval, would follow the error spread more closely. The guarantee
needs only that capacity grows with the calibrated quantity (assumption A3), so such variants are
covered by the same argument; we leave their evaluation to future work.

**The forecast matters more than the calibration method.** An oracle forecast would save 17.8
points of over-provisioning, seven times the gap between the calibrated rule and the best
conformal alternative. Holt–Winters and the last observed value give the same cost, so neither
is close to what is attainable at a horizon of three steps. Calibration makes any forecaster
safe; it does not make a poor one cheap. Because the service level is fixed by the feedback, the
over-provisioning of the calibrated rule is a fair measure of forecast quality, and a better
forecaster can be dropped in without re-tuning.

**Model mismatch is absorbed.** On the testbed, service was 7–9 % slower than nominal, start-up
time varied, and 1–2.6 % of jobs were late even with capacity to spare. Policies without
service-level feedback inherited the whole mismatch: a reactive setting that the simulator
predicted to leave 0.4 % of jobs late left 5.5 %. The calibrated rule compensated by adding
about three workers and reached the target over five days from a zero reserve. The
starkest case is Erlang C with the hold rule and no reserve: 5.9 % late in the simulator,
27 % on the cluster. For practice this may be the main result: a simulator, or a queueing model,
that is wrong by an unknown amount is still good enough to drive the rule.

**What the decomposition says about Erlang C.** The formula is often blamed when a
queueing-based autoscaler misses its target. On our traces it is conservative when its inputs
are right and capacity is in place on time. The miss comes from releasing nodes too early and
from the forecast, and the first of these is removed by a hold of one start-up delay at almost
no cost in design effort. We recommend the hold to any predictive autoscaler, calibrated or not.

## 5.2 Limitations

**The guarantee is asymptotic.** Theorem 2 bounds the late fraction over the whole run; the
excess decays as 1/*T*. Over our evaluation windows of 5 to 22 days the achieved rate is within a
few tenths of a point of the target, and at a 1 % target it exceeds 1.25 % in 7 of 50 trace–seed
pairs. Within a single day the late fraction can be well above ε, as in the first hours of a run
that starts from a zero reserve or after a regime change. A contract stated per day or per hour
needs a correspondingly smaller target or a non-zero initial reserve.

**Feasibility is assumed.** The proof requires that a sufficiently large reserve makes late jobs
stop within a bounded number of steps (assumption A2). If the cluster limit is below what the
load needs, or if jobs are late for reasons that capacity cannot cure, the reserve grows without
effect. In deployment the reserve should be capped and an alarm raised when it stays at the cap.
The platform jitter on the testbed is a mild case: a floor of 1–2.6 % late jobs is compatible
with a 5 % target and would not be with a 1 % target.

**Time compression on the testbed.** The testbed runs the trace 60 times faster than real time,
with a control step of 5 s, a start-up allowance of 15 s and a waiting-time limit of 1 s. At that
scale scheduling delays of tens of milliseconds are a visible share of the limit, and container
start-up is variable relative to the allowance. Both effects would be smaller in proportion at
the real time scale, so the testbed probably overstates platform effects. This strengthens the
finding that the rule absorbs them and weakens any claim about their size in production.

**Few testbed runs.** Each policy was run three times. The confidence intervals on the late
fraction are wide for the reactive rule (7.5 ± 3.9 % over five days), so the testbed does not
show that the calibrated rule gives better service. It shows that the reactive rule is not
better while using 2.5 ± 1.0 more workers, more in every seed.
The runs last five days of trace time at most (two for most baselines); the late fraction over
the whole run is on target, but over a single day it still varies between 3 and 8 %.

**Baselines.** The BACC baseline transcribes its published risk-tolerance control, but inside our
sizing and scaling logic: Erlang C replaces its measured load profile, decisions are taken every
control step, and its score constant, which the paper does not report, had to be chosen; the cost
varies by a factor of almost two over the values tried. The conclusion concerns the calibration
and is not a verdict on the complete system, whose profile-based sizing may suit its own
platform better. OptScaler, MagicScaler and RobustScaler were not re-implemented;
their margins are set by a confidence or risk level, and the fixed-margin and conformal
baselines stand in for that class.

**Workload model.** Arrival counts come from public traces, but job service times are synthetic:
exponential, or with a coefficient of variation of 0.5 or 2, and independent of the load. Jobs
are single-stage and interchangeable, each occupying one node, and are served first come, first
served from one queue. Real analytics jobs have several stages, data-dependent durations and
priorities. The rule itself uses none of these assumptions, since it needs only the count of
late jobs, but the cost figures might change.

**Scope of the service level.** The target is a fraction of jobs over all jobs. It does not
protect a particular tenant or job class; a per-class target would need one reserve per class
and a rule for sharing capacity. Scaling is horizontal and homogeneous, and cost is measured in
node-time without prices, spot interruptions or minimum billing periods.

## 5.3 Practical guidance

*Inputs.* The rule needs the target ε, the waiting-time limit *t*\*, the control step and the
start-up delay in steps. Job submission and start times are recorded by any cluster manager.

*Step-size scale η.* We used η = 0.1 throughout. Between 0.025 and 1 the achieved rate does not
depend on it; cost does, rising from 34 % to 68 % over-provisioning as η grows, because a large
step makes the cluster size oscillate. A small η reacts slowly to a change of regime. Values
between 0.05 and 0.2 are a reasonable range, and the online service-time estimate should be kept
on, since it removes most of the transient after a change at no cost.

*Refresh of the step size.* The step size should be recomputed from the load statistics once a
day and held in between. A step size that changes at every step gives the same behaviour in our
runs but a bound four to five times looser.

*Start-up.* A run that starts with a zero reserve is late in its first hours. Starting from the
reserve reached in an earlier period, or from a fixed-margin value, avoids this; Theorem 2 holds
for any initial value.

*Scale-down.* Capacity should be released only down to the largest requirement of the last τ
steps. Without the hold the reserve has to compensate for early release and the cost is higher.

*Limits.* The reserve should have a floor, so that a long quiet period does not drive it far
below zero, and a cap with an alarm, as discussed above.

## 5.4 Future work

Three directions follow from the limitations. A reserve that depends on the load level or on the
hour of day, with one calibrated coefficient, should recover part of the 2.5 points lost to a
tuned quantile. Per-class reserves would extend the guarantee to several job classes with
different targets. A deployment at real time scale on a production scheduler, with multi-stage
jobs, would settle how much of the testbed's platform effect remains without time compression.

---

# 6 Conclusion

Predictive autoscalers carry a safety margin that someone has to tune, and the value that meets
a waiting-time service level depends on the workload, the forecaster and the platform. We showed
on five public traces that sizing by Erlang C with no margin leaves four to ten times as many
late jobs as intended, and that the cause is early release of nodes and forecast error, not the
formula. We replaced the margin by a reserve that is corrected after every step by the number of
late jobs in excess of the allowance. For this rule we proved that the long-run late fraction
approaches the target for any arrival sequence, service-time distribution and forecaster,
provided the target is attainable within the cluster limit. In simulation the rule achieved
5.02 ± 0.05 % late jobs for a 5 % target and 0.99 ± 0.03 % for 1 % with the same settings on all
traces, at 13.5 points less over-provisioning than reactive utilisation-based scaling and
2.5 points more than a conformal baseline tuned in hindsight for each trace. On a Spark cluster
it compensated for slower service and variable start-up that the simulator did not
model, reaching 5.11 ± 0.61 % over five-day runs from a zero reserve, where the same sizing
without the reserve left 27 % late and a hand-tuned reactive rule used 11 % more workers.
The rule needs the target and the job waiting times and nothing else, which makes it suitable
where workloads are many or change over time. Its cost is set by the quality of the forecast,
and a perfect forecast would halve its over-provisioning; better forecasting and a
load-dependent reserve are the natural next steps.
