# 4 Results

Draft. All numbers are read from `results/` (simulation: 10 seeds unless stated; "±" is the
half-width of the 95 % confidence interval over seeds). Figures are in `paper/figures/`.
The "uncalibrated + hold" policy has not yet been run on the testbed (Section 4.7).

## 4.1 Why Erlang C sizing misses the target

Sizing the cluster by the Erlang C rule for the forecast load, with no further margin, leaves
far more jobs late than the rule is sized for: 19.6 ± 0.5 % against a 5 % target and
10.1 ± 0.3 % against 1 %, averaged over the five traces, and up to 47 % on the Google trace.
To find where the error comes from we removed one idealisation at a time (Fig. 2; five seeds).

**Fig. 2** (`fig2_decomposition`). Late jobs under Erlang C sizing without calibration, as
sources of error are removed one by one. Mean over five traces; the dashed line is the target.

Three observations follow.

1. *Early release is the largest single source.* A rule that releases nodes as soon as the
   requirement for step t + τ drops removes capacity that steps t + 1 … t + τ − 1 still need.
   Holding nodes down to the largest of the last τ requirements halves the miss
   (20.0 % → 10.4 % at the 5 % target). With a perfect forecast the effect is starker: 12.9 %
   with immediate release and 0.75 % with the hold rule.
2. *Forecast error is the second source.* With the hold rule, a Holt–Winters forecast gives
   10.4 % and an oracle 0.75 %. Removing the start-up delay, so that the forecast horizon
   shrinks from three steps to one, gives 9.3 %.
3. *The formula itself is conservative.* When the load of each step is known and capacity is
   in place on time, Erlang C over-delivers (2.2 % at a 5 % target; 2.9 % for stationary Poisson
   arrivals, because the node count is rounded up). Burstiness within a step matters only on the
   Google trace (5.6 % with the true count per step, 3.3 % after smoothing arrivals within steps).

The practical consequence is that the margin a deployment needs depends on its forecaster, its
start-up delay and its release logic, none of which the queueing formula sees. The remaining
sections evaluate a rule that learns this margin from the SLA outcome.

## 4.2 Calibration accuracy

Table 3 and Fig. 3 compare the late fraction achieved with the target.

**Table 3.** Achieved late jobs, %, exponential service times (mean ± 95 % CI over 10 seeds).

| Target | Policy | Functions (all) | Functions (HTTP) | LLM (conv.) | LLM (code) | Google | All traces |
|---|---|---|---|---|---|---|---|
| 5 % | Calibrated, Holt–Winters | 4.96 ± 0.09 | 5.25 ± 0.09 | 5.01 ± 0.20 | 4.91 ± 0.26 | 4.97 ± 0.04 | 5.02 ± 0.05 |
| 5 % | Calibrated, last value | 4.97 ± 0.05 | 5.30 ± 0.08 | 5.00 ± 0.13 | 4.91 ± 0.17 | 4.95 ± 0.03 | 5.03 ± 0.04 |
| 5 % | SLO-paced conformal | 2.53 ± 0.10 | 3.14 ± 0.12 | 2.58 ± 0.21 | 2.84 ± 0.26 | 3.92 ± 0.15 | 3.00 ± 0.08 |
| 5 % | ACI, α = ε | 0.14 ± 0.07 | 0.78 ± 0.07 | 0.03 ± 0.02 | 0.18 ± 0.15 | 1.36 ± 0.08 | 0.50 ± 0.03 |
| 5 % | Uncalibrated + hold | 4.22 ± 0.38 | 5.28 ± 0.27 | 5.61 ± 0.94 | 8.34 ± 1.06 | 26.91 ± 0.46 | 10.07 ± 0.33 |
| 5 % | Uncalibrated | 9.15 ± 0.78 | 10.98 ± 0.49 | 12.44 ± 1.23 | 18.34 ± 1.62 | 46.98 ± 0.54 | 19.58 ± 0.52 |
| 1 % | Calibrated, Holt–Winters | 0.95 ± 0.06 | 1.31 ± 0.05 | 0.84 ± 0.21 | 0.89 ± 0.21 | 0.99 ± 0.02 | 0.99 ± 0.03 |
| 1 % | Calibrated, last value | 0.97 ± 0.05 | 1.23 ± 0.05 | 0.95 ± 0.06 | 1.08 ± 0.27 | 1.08 ± 0.03 | 1.06 ± 0.05 |
| 1 % | SLO-paced conformal | 0.43 ± 0.05 | 0.87 ± 0.04 | 0.35 ± 0.09 | 0.54 ± 0.15 | 0.86 ± 0.02 | 0.61 ± 0.03 |
| 1 % | ACI, α = ε | 0.01 ± 0.01 | 0.60 ± 0.02 | 0.00 ± 0.00 | 0.01 ± 0.01 | 0.23 ± 0.07 | 0.17 ± 0.01 |
| 1 % | Uncalibrated + hold | 1.26 ± 0.20 | 2.08 ± 0.17 | 1.64 ± 0.42 | 3.29 ± 0.59 | 17.52 ± 0.37 | 5.16 ± 0.18 |
| 1 % | Uncalibrated | 2.94 ± 0.39 | 4.37 ± 0.14 | 4.23 ± 0.74 | 7.60 ± 0.92 | 31.51 ± 0.35 | 10.13 ± 0.30 |

**Fig. 3** (`fig3_calibration`). Achieved against target late fraction for targets of 1, 2, 5
and 10 %. Lines: mean over traces; bands: range across traces.

The calibrated rule is the only one whose achieved rate follows the target: 5.02 ± 0.05 % at
5 % and 0.99 ± 0.03 % at 1 % over all traces, and between 4.91 and 5.25 % on individual traces
at the 5 % target. The same holds with a last-value forecast (5.03 ± 0.04 %), a seasonal
autoregression (4.99 %) and an oracle (4.94 %), and when the
coefficient of variation of the service time is 0.5 or 2 instead of 1 (4.58–5.27 % on
individual traces). Without calibration the same sizing rule leaves 4.2–26.9 % of jobs late at
a 5 % target depending on the trace, and its error grows with service-time variability
(Functions (all): 6.2, 9.2 and 13.3 % for c_s = 0.5, 1, 2 with immediate release).

The largest deviation of the calibrated rule is on the HTTP-triggered Functions series
(5.25 ± 0.09 % and 1.31 ± 0.05 %). The guarantee is asymptotic and this series has the
burstiest daily peaks relative to its ten-day evaluation window; Section 4.6 shows that the
deviation is within the finite-horizon bound.

## 4.3 Cost at equal SLA

Fig. 4 shows the trade-off each policy family offers; Table 4 compares the over-provisioning
needed for a 5 % late fraction on the same trace and seed.

**Fig. 4** (`fig4_frontier`). Late jobs against over-provisioning. Swept families trace a curve
as their knob varies; for the calibrated rule and the SLO-paced baseline the points are the
targets 1, 2, 5 and 10 %.

**Table 4.** Extra over-provisioning relative to the calibrated rule at a 5 % late fraction
(percentage points; positive: the calibrated rule is cheaper). Pairs: trace–seed combinations
in which both policies reach the target.

| Policy | Difference | Calibrated cheaper in | Wilcoxon p |
|---|---|---|---|
| Reactive, utilisation target | +13.5 ± 5.0 | 48 / 50 | 4·10⁻¹⁴ |
| Forecast + kσ, last value, Erlang C | +4.0 ± 1.2 | 44 / 50 | 3·10⁻⁹ |
| Forecast + kσ, Holt–Winters, Erlang C | +1.3 ± 0.7 | 31 / 50 | 0.004 |
| Reactive, Erlang C | +0.4 ± 0.9 | 28 / 40 | 0.27 |
| Calibrated, last-value forecast | −0.1 ± 1.4 | 17 / 50 | 0.25 |
| ACI, α chosen in hindsight | −2.5 ± 0.5 | 0 / 40 | 2·10⁻¹² |
| Calibrated, oracle forecast | −17.8 ± 3.8 | 0 / 50 | 2·10⁻¹⁵ |

The calibrated rule needs 35.3 ± 0.8 % over-provisioning for a 5 % late fraction. It is
clearly cheaper than reactive scaling on a utilisation target, most of all on the Google trace
(+47.8 ± 3.5 points), and slightly cheaper than the fixed-margin predictive rule even when that
rule's margin k is chosen in hindsight per trace. Reactive scaling with Erlang C sizing costs
the same where it reaches the target, but it cannot reach 5 % on the Google trace for any of
the settings tried.

Two results bound what calibration can deliver. First, adaptive conformal inference with its
level α chosen in hindsight per trace is 2.5 ± 0.5 points cheaper in every pair: a quantile of
recent forecast errors tracks the load-dependent spread of the errors, which a scalar reserve
cannot. The price is the knob — the α that gives 5 % late jobs lies between about 0.15 and 0.5 depending
on the trace, and α = 0.5, which suits the Functions series (4.6 % late), leaves 29.0 % late on
the Google trace.
Second, an oracle forecast would save 17.8 ± 3.8 points, whereas replacing Holt–Winters by the
last observed value changes nothing (−0.1 ± 1.4): forecast accuracy matters, but the forecasters
compared here are equally far from what is attainable.

At a 1 % target the picture is the same with larger margins (56.6 ± 1.8 % over-provisioning
for the calibrated rule; reactive utilisation +18.2 ± 2.3 points, 33 of 33 pairs), with the
caveat that the calibrated rule exceeds 1.25 % late in 7 of 50 trace–seed pairs and is counted
as not reaching the target there.

## 4.4 Conformal baselines

Both conformal baselines share the forecaster, the sizing rule and the scaling logic of the
calibrated rule; only the calibration signal differs (Table 3, Fig. 3).

*ACI with α = ε* calibrates the coverage of the forecast interval, not the SLA. A forecast that
is exceeded in 5 % of the steps leaves far fewer than 5 % of jobs late, because Erlang C adds its
own headroom: the achieved rate is 0.50 ± 0.03 % at a 5 % target, at 66.0 % over-provisioning
against 35.3 % for the calibrated rule. Coverage and SLA are different quantities, and no value
of α maps one to the other across traces (Section 4.3).

*The SLO-paced level*, which moves the conformal level by the SLA error with a larger step when
the SLA is violated than when it is met, does respond to the right signal but settles below the
target: 3.00 ± 0.08 % at 5 % and 5.89 % at 10 %. The asymmetry and the use of the larger of the
rolling and cumulative rates make it conservative by design; with symmetric steps the rate rises
to 3.45 % but still does not reach the target, because the level is clipped and acts through a
quantile of forecast errors. Compared at equal achieved rate it costs more: 44.5 % over-provisioning
for 5.9 % late jobs against 35.3 % for 5.0 %. We stress that this baseline is our re-implementation
of the recursion, not the complete published system (Section 3.8).

## 4.5 Step size and regime change

The gain η trades tracking speed against cost. Without a regime change the achieved rate is
insensitive to it (4.90–5.07 % for η from 0.025 to 1 at a 5 % target; three seeds), while
over-provisioning rises from 34.2 % at η = 0.025 to 67.9 % at η = 1, because a large step makes
the reserve, and with it the cluster size, oscillate. We use η = 0.1 (35.8 %).

A small η is slow to follow a change. When the mean service time rises by half in the middle of
the evaluation period, the reserve alone needs about a day to absorb it: with η = 0.1, 17.1 % of
the jobs of the first 24 hours are late, and 43.1 % with η = 0.025. Estimating the service rate
online (Section 3.6) removes most of the transient — 5.9 % in the first 24 hours with η = 0.1 —
at the same cost (38.3 % against 39.1 %), and the overall rate returns to 5.07 %.

**Fig. 5** (`fig5_regime_change`). Late fraction in a six-hour moving window and the reserve
around a 1.5-fold increase of the mean service time (one run). With the online estimate the
sizing rule adapts and the reserve returns to its previous level; without it the reserve has to
absorb the whole change.

## 4.6 Check of the guarantee

Corollary 1 predicts that with a constant step size the excess of late jobs over the allowance
equals (r_T − r_0)/g exactly. In 90 runs (five traces, three seeds, two targets, three step-size
schedules) the identity behind the proof holds to rounding error. Table 5 gives the achieved
rate and the finite-horizon bound of Theorem 2 evaluated with the realised range of the reserve.

**Table 5.** Achieved late jobs and bound on the excess over the target (percentage points).

| Target | Step size refreshed | Achieved, % | Over-provisioning, % | Bound |
|---|---|---|---|---|
| 5 % | every step | 4.88 | 36.7 | 5.25 |
| 5 % | once a day | 5.03 | 36.0 | 1.14 |
| 5 % | never (frozen after warm-up) | 4.91 | 36.9 | 0.71 |
| 1 % | every step | 0.95 | 59.6 | 3.67 |
| 1 % | once a day | 1.04 | 55.5 | 0.75 |
| 1 % | never (frozen after warm-up) | 1.02 | 57.9 | 0.50 |

The three schedules behave alike, but only a slowly varying step size has an informative bound;
this is why the step size is refreshed once a day. In every run the achieved rate is below
target plus bound. With a frozen step size the exact excess ranges from −0.47 to +0.25 points,
which is the size of the deviations in Table 3: over evaluation windows of 5 to 22 days the
late fraction is within a few tenths of a point of the target, and the gap closes as 1/T.

## 4.7 Spark testbed

Table 6 gives the testbed results for a 5 % target (three runs per policy, about 17,900 jobs
per run after warm-up). The calibrated rule was run in two variants: with the step size
refreshed once a day, as in the simulations, and with the step size refreshed at every step.

**Table 6.** Spark testbed, target 5 %: mean ± 95 % CI over three runs, and the individual runs.

| Policy | Late jobs, % | Runs | Mean workers | Over-provisioning, % | Same policy in the simulator, % late |
|---|---|---|---|---|---|
| Calibrated, daily refresh | 5.92 ± 1.26 | 5.39, 5.96, 6.41 | 22.35 ± 0.68 | 45.6 ± 1.6 | 5.23 |
| Calibrated, refresh every step | 5.34 ± 2.10 | 4.38, 5.67, 5.97 | 22.75 ± 0.87 | 48.4 ± 4.1 | 5.20 |
| Reactive, U* = 0.45 | 2.25 ± 2.72 | 1.02, 2.62, 3.12 | 30.36 ± 0.24 | 93.6 ± 5.5 | 0.18 |
| Reactive, U* = 0.55 | 5.48 ± 3.22 | 4.35, 5.18, 6.89 | 25.24 ± 0.51 | 61.2 ± 2.5 | 0.42 |
| Reactive, U* = 0.70 | 23.97 ± 6.48 | 23.14, 26.90, 21.88 | 20.15 ± 0.24 | 28.8 ± 4.0 | 3.27 |
| Uncalibrated Erlang C | 47.05 ± 11.82 | 44.76, 52.52, 43.87 | 18.17 ± 0.11 | 17.4 ± 2.3 | 17.71 |

**Fig. 6** (`fig6_testbed`). One testbed run of the calibrated rule (daily refresh) and of
reactive scaling with U* = 0.55 on the same workload: arrivals, active workers and late fraction
in a six-hour window.

With the daily refresh the calibrated rule leaves 5.92 % of jobs late over the two-day run,
0.9 points above the target and above it in each of the three runs (5.4–6.4 %); the confidence
interval, 4.7–7.2 %, contains the target. The excess is the finite-horizon term of Theorem 2.
Each run starts with a zero reserve, which has to rise to about 5–7 load units before the
cluster is large enough, and the jobs that are late while it rises are counted. Split by day,
the late fraction is 7.4 % on the first day after warm-up and 4.6 % on the second (2.7, 5.4 and
5.7 % in the three runs). The variant that refreshes the step size at every step behaves the
same way (6.6 % and 4.2 %) and ends closer to the target over the whole run, 5.34 %, at 0.4
more workers. Over two days the testbed therefore shows convergence towards the target, not
yet the target itself; the simulations, which run for 5 to 22 days, show the remaining gap
closing (Section 4.6).

The rule gets there with 22.4 workers where the simulator needs 19.3 for the same jobs. The
difference is what the simulator does not model: service takes 7 % longer than nominal on the
throttled workers, start-up time varies, and 1–2.6 % of jobs are late even in steps with
sufficient capacity because of scheduling and executor jitter. The reserve absorbs all of this
without being told, which is the point of calibrating on the SLA outcome and not on a model.
The policies without feedback inherit the mismatch in full: reactive scaling that the simulator
predicts to leave 0.4 % of jobs late leaves 5.5 %, and Erlang C sizing without calibration
leaves 47 %.

Reactive scaling with U* = 0.55 has a similar late fraction (5.48 %; 6.5 % on the first day and
4.6 % on the second) and uses 2.89 ± 0.33 more workers than the calibrated rule with the daily
refresh, about 13 %, consistently in all three seeds. With three runs the intervals on the late
fraction are wide, so the two policies cannot be told apart on that measure; the difference in
workers is clear. The reactive setting was also found by trying three values of U* on this
workload, whereas the calibrated rule was given only the target.

TODO: add Erlang C without calibration but with the hold rule.
