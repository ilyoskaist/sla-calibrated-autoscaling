> **Superseded.** The manuscript source is `paper/latex/sections/related_work.tex`; this Markdown draft is kept for reference and is no longer updated.

# 2 Background and related work

Draft. Citation keys refer to `paper/references_status.md`, which records how far each entry has
been verified. Statements marked (TODO-check) rest on abstracts, search results or recollection
and must be confirmed against the full text before submission.

---

## 2.1 Reactive and predictive autoscaling

Surveys divide autoscalers into threshold rules, control-theoretic loops, queueing models, time
series prediction and reinforcement learning [Lorido-Botran2014; Qu2018; Kumar2026]. Reactive
rules dominate in practice. The Kubernetes Horizontal Pod Autoscaler tracks a target value of a
utilisation metric with a stabilisation window [HPA-docs], and KEDA extends the same loop to
queue-length metrics [KEDA-docs]. AutoScale [Gandhi2012] showed that a reactive policy becomes
robust to changes in request rate, request size and server speed when it scales up at once and
releases servers only after they have been idle for some time. Our scale-down hold follows the
same principle, and Section 4.1 shows that it accounts for about half of the miss of a naive
Erlang C rule.

Predictive autoscalers pair a forecaster with a sizing step. Early systems used linear and
autoregressive models [Roy2011; Calheiros2015; Islam2012], signal signatures and Markov chains
[Gong2010; Nguyen2013]; later work uses recurrent networks and transformers
[Imdoukh2020; Dang-Quang2021]. Hybrid designs keep a reactive path to correct the forecast
[Urgaonkar2008; Gandhi2011; Ali-Eldin2012; Bauer2019], and industrial systems follow that pattern:
AWS predictive scaling [AWS-docs], Autopilot at Google [Rzadca2020], Seagull at Microsoft
[Poppe2020] and AHPA at Alibaba [Zhou2023]. Comparative studies report that simple forecasters
are often as good as learned ones for this task [Christofidi2023] and that the ranking of
autoscalers depends on the workload and the metric [Papadopoulos2016; Ilyushkin2018]. We reach a
similar conclusion for the calibrated rule: with a last-value forecast it attains the same service
level at almost the same cost as with Holt-Winters (Section 4.3).

Every predictive rule has to decide how much capacity to add beyond the forecast. Four patterns
recur in the work we examined. (a) A fixed padding or utilisation target chosen by the operator
[Gong2010; HPA-docs]. (b) Padding adapted heuristically from recent prediction errors and
burstiness, as in CloudScale [Shen2011]. (c) A percentile of decayed recent usage, with a
recommender that chooses per job among candidate models differing in decay and safety margin, in
Autopilot [Rzadca2020] (TODO-check). (d) A quantile or uncertainty estimate from a probabilistic forecaster together with
a risk parameter [Flunkert2020; Luo2022; Pan2023; Hang2024]. In all four the margin or the risk
level is an input. The rule proposed here belongs with (d) in that it sizes for a forecast plus a
reserve, but the reserve is driven by the realised service level, not by the forecaster's own
uncertainty model, and its target is the SLA parameter ε.

Closest in spirit among the non-statistical approaches is SATA [Pozdniakova2024], which adjusts the
utilisation threshold of the Horizontal Pod Autoscaler according to SLA fulfilment. It is
rule-based and states no convergence property (TODO-check). Learning-based resource managers such as
FIRM [Qiu2020], Sinan [Zhang2021] and Autothrottle [Wang2024] also act on service-level
feedback, for microservice graphs and with learned models; they need training on the target
application and give no bound on the violation rate.

For data-parallel frameworks, Spark's dynamic allocation requests executors while tasks are
pending and releases them after an idle timeout [Spark-docs]; managed services react to the current
cluster state, such as idle executors or pending containers, rather than to a forecast
[Databricks2018; EMR-docs]. Research systems size a job for a runtime
target from performance models [Ferguson2012; Venkataraman2016; Thamsen2017; Scheinert2021]. They
address the duration of a single job; this paper addresses the waiting time of a stream of jobs
that share a cluster.

## 2.2 Queueing-based sizing

The Erlang C formula gives the delay distribution of the M/M/*c* queue, and its large-system
analysis leads to the square-root staffing rule, in which capacity equals the offered load plus a
multiple of its square root [Halfin1981; Whitt1992; Borst2004]. The step-size scale used in
Section 3.4 borrows the square-root term for the case where the forecast error is small.
Extensions cover general service times [Whitt1993] and abandonment [Garnett2002]; [Gans2003]
reviews the field.

When the arrival rate varies over time, the common practice is to apply a stationary model in
each period with that period's rate (SIPP). Green, Kolesar and Soares [Green2001] showed that
this can leave delay-probability targets unmet during a significant part of a demand cycle, and
later work proposed lagged rates, offered-load corrections based on infinite-server models and
simulation-based iteration [Green1997; Eick1993; Jennings1996; Feldman2008; Green2007;
Defraeye2016]. A second line treats uncertainty in the arrival rate itself and derives safety
staffing from its distribution [Whitt2006; Steckley2009; Bassamboo2010]. These remedies are
model-based and are computed in advance from an assumed arrival process. Staff are scheduled, not
booted, so start-up delay has no counterpart there. Our decomposition (Section 4.1) repeats the
SIPP diagnosis on cloud traces with a waiting-time-tail target and adds the two factors specific
to clusters: the start-up delay and the scale-down logic.

In cloud computing, queueing models serve mostly as steady-state performance predictors fed by a
measured or forecast rate: per-tier G/G/1 models [Urgaonkar2008], M/G/1/PS servers [Villela2007],
M/G/*m*/*m*+*r* centres [Khazaei2012], and a multi-server model inside a cost–latency
optimisation driven by a request-rate forecast [Jiang2013]. AHPA [Zhou2023] feeds a
decomposition-based forecast, with a quantile upper bound on the residual, into M/M/1 or M/M/*c*
performance models in production, with a target on mean response time. Recent work builds
queueing models of LLM inference for the same purpose [Ramani2026]. Start-up delay is analysed
exactly for stationary arrivals in the M/M/*k*/setup line [Gandhi2010; Gandhi2014] and for
serverless cold starts [Mahmoudi2022; Gias2020]. None of these works corrects the model online
from the observed service level. Chen, Liu and Hong [Chen2024] learn capacity and price online
with regret bounds, for a stationary queue with a cost objective. We keep Erlang C as the map
from load to capacity because it is monotone, has one parameter that can be estimated online, and
gives a sensible capacity before any feedback has arrived; calibration then removes the need for
the model to be right.

## 2.3 Uncertainty-aware and conformal methods

**Model-based risk constraints.** RobustScaler [Qian2022] models arrivals as a non-homogeneous
Poisson process and chooses scaling actions by stochastically constrained optimisation; its
quality-of-service guarantees are proved under that arrival model. MagicScaler [Pan2023] uses the
predictive variance of a Gaussian-process forecaster to trade cost against violation risk.
OptScaler [Zou2024] combines a proactive forecaster with a reactive estimator in a
chance-constrained optimisation with a fixed confidence level and Gaussian residuals. Hang et al.
[Hang2024] use quantile forecasts in a robust optimisation and vary the quantile over the horizon.
SLO-Scaler [Wang2026a] and AAPA [Zhang2025] gate decisions on forecast confidence intervals.
In each of these the achieved violation rate equals the nominal one only if the uncertainty model
is correct, and the confidence level remains a choice.

**Online conformal calibration.** Adaptive conformal inference (ACI) [Gibbs2021] adjusts the
level of a prediction interval by a step proportional to the difference between the observed
miscoverage indicator and its target, and guarantees the long-run miscoverage rate for any data
sequence. Later work adapts the step size [Gibbs2024; Zaffran2022; Bhatnagar2023;
Angelopoulos2024] and adds integral and predictive terms [Angelopoulos2023]. Conformal risk
control [Angelopoulos2022] replaces coverage by a general monotone loss in the exchangeable
setting; rolling risk control [Feldman2022] and conformal decision theory [Lekeufack2023] do so
online, so that the recursion acts directly on the loss of a decision. Conformal Lyapunov
optimisation [Binucci2025] embeds an online conformal risk-control update in a Lyapunov
resource-allocation loop for hierarchical edge inference, and [Wang2026b] studies online risk control with delayed feedback. The guarantee in
Section 3.7 is an instance of this argument. What has to be established for a cluster is that its
premises hold: the loss in a step (late jobs) depends on the backlog left by earlier steps, the
effect of the reserve appears only after the start-up delay, the number of jobs per step varies,
and capacity is capped. Lemma 1 and Theorem 1 deal with these points; Theorem 2 then follows the
standard telescoping argument, with job-weighted counts in place of indicators.

**Conformal methods in autoscaling.** Applications appeared only recently. RSR [Majd2026] builds
conformal intervals for virtual-machine right-sizing; the level is fixed and there is no feedback
from the service level. BACC [Liu2026] is the closest system. It treats a fixed-period SLO as a
violation budget, calibrates a peak-demand ratio score around an arbitrary forecaster, and sets
the conformal risk tolerance by an ACI-form recursion driven by the observed violation rate: the
larger of a rolling and a cumulative rate minus the budget, with a step of 1.0 for tightening and
0.2 for relaxing, within fixed bounds. A ceiling computed from the budget remaining in the period
lowers the tolerance further, and a measured load–violation profile converts demand into
replicas. It is evaluated on five Azure Functions 2019 series in simulation and on Kubernetes,
and its authors state that these estimates "do not guarantee compliance for every workload". HARP [Luo2026] arbitrates between a reactive and a
predictive policy with an online-learning rule and widens an ACI margin when the error budget is
being consumed; its analysis bounds the regret of the arbitration, not the violation rate, and
its evaluation is by simulation.

The rule proposed here differs from BACC in three respects. First, the recursion is symmetric:
the up-step and the down-step are in the ratio (1 − ε) : ε, which is what makes ε the fixed point
and permits a proof, whereas a maximum of two rates and unequal steps bias the outcome below the
budget (in our transcription the achieved rate is 4.0 % for a 5 % target, Section 4.4).
Second, the calibrated quantity is an additive reserve in load units with no upper clip, not a
quantile level in a bounded range, so the correction is not limited by the spread of past
forecast scores. Third, the sizing step is a queueing formula for a waiting-time target, and the
evaluation includes a real cluster. Our baseline transcribes BACC's risk-tolerance control with
its published configuration but sizes by Erlang C instead of a measured profile (Section 3.8), so
the comparison concerns the calibration, not the complete system.

## 2.4 Positioning

Table 1 summarises the comparison. "Tuned" means that the operator supplies a parameter other
than the SLA target whose appropriate value depends on the workload.

**Table 1** Margin source, feedback signal and guarantee in representative autoscalers

| Method | Source of the margin | Feedback signal | Tuned parameter | Guarantee on violation rate | Evaluation |
|---|---|---|---|---|---|
| HPA-style reactive [HPA-docs] | Utilisation target | Utilisation | Target | None | — |
| AutoScale [Gandhi2012] | Delayed release of idle servers | Load | Idle timeout | None | Testbed |
| CloudScale [Shen2011] | Padding from past errors and burstiness | Prediction error | Padding rule | None | Testbed |
| AHPA [Zhou2023] | Queueing model on quantile-upper-bound forecast | None (downgrade protection) | Target mean response time | None | Production |
| RobustScaler [Qian2022] | Chance constraint | None | Risk level | Under NHPP arrivals with known intensity | Traces |
| MagicScaler [Pan2023] | GP predictive uncertainty, stochastic constraint | None | Cost–risk trade-off | None | Traces |
| OptScaler [Zou2024] | Chance constraint | Online (Widrow–Hoff) reactive estimator | Confidence level | Per-step, under its error model | Traces, production |
| ACI + sizing (baseline) [Gibbs2021] | Conformal interval | Forecast coverage | Level α | On coverage, not on the SLA | This paper |
| BACC [Liu2026] | Conformal level, budget ceiling | SLO violation rate | Steps, bounds, windows, score constant (one setting for all traces) | None (stated) | Traces, Kubernetes |
| HARP [Luo2026] | ACI margin, policy arbitration | Coverage, error budget | Several | Regret of arbitration | Simulation |
| This paper | Additive reserve + Erlang C | Late-job count | None beyond ε (step scale η has a default) | Long-run, distribution-free (Theorem 2) | Traces, Spark testbed |

Entries for AHPA, RobustScaler and OptScaler were checked against the full texts; the guarantee
and evaluation entries for MagicScaler rest on the abstract (TODO-check).
