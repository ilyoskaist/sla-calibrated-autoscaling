# Abstract

Draft, 259 words (limit to be checked against the journal's instructions; Springer journals
usually ask for 150–250). The testbed sentence will be updated after the five-day runs.

---

Predictive autoscalers size a cluster for a load forecast plus a safety margin, and the margin
that meets a waiting-time service level depends on the workload, the forecaster and the platform.
For an SLA that allows at most a fraction ε of jobs to wait longer than a limit, we first show
on five public traces that sizing by the Erlang C formula without a margin leaves four to ten
times as many late jobs as intended. A decomposition attributes the miss to early release of
nodes and to forecast error; the formula itself is conservative. We then replace the margin by a scalar reserve, added to the forecast and corrected after
every control step by the number of late jobs in excess of the allowance. We prove that the long-run fraction of late jobs
is at most ε plus a term that vanishes with the horizon, for any arrival sequence, service-time
distribution and forecaster, if the target is attainable within the cluster limit. In
trace-driven simulation the rule achieves 5.02 ± 0.05 % late jobs for a 5 % target and
0.99 ± 0.03 % for 1 %. At equal service level it needs 13.5
percentage points less over-provisioning than utilisation-based reactive scaling and 2.5 points
more than a conformal baseline whose level is chosen in hindsight for each trace. On an Apache
Spark cluster, started from a zero reserve, it comes within one point of the target in two days
despite effects the simulator does not model, with 11 % fewer
workers than a hand-tuned reactive rule.

**Keywords:** autoscaling · service level agreement · waiting time · Erlang C · online
calibration · conformal inference · Apache Spark
