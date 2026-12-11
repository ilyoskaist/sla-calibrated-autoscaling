# Paper outline

Target journal: Cluster Computing (Springer). Language: English. Structure: IMRaD.
Working title: **SLA-Calibrated Predictive Autoscaling: Meeting a Waiting-Time Target Without Tuning**

Alternative titles:
- Online Calibration of Predictive Autoscaling to a Waiting-Time Service Level
- Autoscaling to a Target Violation Rate: Erlang C Sizing with an Online-Calibrated Reserve

## Claims the paper makes (and what supports each)

| # | Claim | Evidence |
|---|-------|----------|
| C1 | Predictive autoscaling rules need a safety margin whose right value depends on the workload, the forecaster and the platform; a fixed margin or a fixed Erlang C target misses the waiting-time SLA by a wide and unpredictable factor. | `results/stage2_tableA_calibration.csv`, `results/erlang_decomposition.csv` |
| C2 | The miss comes from the control logic (early release of nodes) and from forecast error, not from the Erlang C formula itself. | `results/erlang_decomposition.csv` |
| C3 | A scalar reserve updated from the observed number of late jobs makes the long-run late fraction at most the target, for any arrival process, service-time distribution and forecaster, under a feasibility condition. | `paper/theory.md` (Theorems 1–2), `results/theorem_check.csv` |
| C4 | In simulation on five traces the rule reaches the target without tuning (5.02 ± 0.05 % at a 5 % target, 0.99 ± 0.03 % at 1 %); conformal baselines either over-deliver at higher cost or need a per-workload level. | `results/stats_calibration_ci.csv` |
| C5 | At equal SLA the rule is cheaper than utilisation-based reactive scaling (13.5 pp less over-provisioning) and close to the best hindsight-tuned alternative (2.5 pp more than swept ACI). | `results/stats_cost_paired.csv` |
| C6 | On a real Spark cluster the rule absorbs effects the simulator does not model and reaches the target over five-day runs (5.11 ± 0.61 %); Erlang C + hold without the reserve leaves 27 % (5.9 % in the simulator); a hand-tuned reactive rule uses ~11 % more workers and misses (7.5 %). | `results/testbed_server_v2/`, `results/stats_testbed_ci.csv` |

What the paper does **not** claim: that it is the first to feed SLA violations into a conformal-style
recursion (BACC did), that it is the cheapest policy, or that the guarantee holds over short windows.

## Sections

1. **Introduction** (~1.5 pages)
   - Elastic clusters, waiting-time SLAs, reactive vs predictive scaling.
   - The margin problem: every predictive rule carries a tuning knob (k·σ, target utilisation,
     confidence level) with no direct link to the SLA.
   - Idea in one paragraph; contributions list (C2–C6).
2. **Background and related work** (~2 pages)
   - 2.1 Reactive and predictive autoscaling; industrial autoscalers (HPA, AWS predictive scaling, Autopilot).
   - 2.2 Queueing-based sizing: Erlang C, square-root staffing, time-varying staffing (SIPP and its known failure).
   - 2.3 Uncertainty-aware and conformal methods: ACI, conformal PID, rolling risk control, conformal
     decision theory; in autoscaling: OptScaler, MagicScaler, RobustScaler, BACC, HARP.
   - 2.4 Positioning table: method × (margin source, feedback signal, guarantee, evaluation).
3. **Methods** (~4 pages) — `paper/methods.md`
   - 3.1 System model and SLA  · 3.2 Forecast  · 3.3 Erlang C sizing  · 3.4 Calibrated reserve
   - 3.5 Scaling logic  · 3.6 Online service-time estimate  · 3.7 Guarantee (theorem; proof in appendix)
   - 3.8 Baselines  · 3.9 Workloads  · 3.10 Simulator  · 3.11 Spark testbed  · 3.12 Metrics and statistics
4. **Results** (~5 pages)
   - 4.1 Why uncalibrated Erlang C sizing misses the target (decomposition ladder).
   - 4.2 Calibration accuracy across traces, forecasters and service-time variability.
   - 4.3 Cost at equal SLA (paired comparisons; frontier figure).
   - 4.4 Comparison with conformal baselines.
   - 4.5 Sensitivity to the step size; regime change in service time.
   - 4.6 Numerical check of the guarantee.
   - 4.7 Spark testbed.
5. **Discussion** (~1.5 pages)
   - What calibration buys and what it does not (accuracy vs cost; value of a better forecast).
   - Threats to validity: 60× time compression, three runs per policy on the testbed, re-implemented
     BACC control (Erlang C sizing, score constant chosen), synthetic service times, single-queue model, feasibility assumption.
   - Practical guidance: choosing η, daily refresh of the step size, cluster limits.
6. **Conclusion** (~0.3 page)

Appendix A: proofs. Appendix B: trace preparation. Appendix C: testbed calibration and cold-start handling.

## Figures and tables

- Fig. 1 Control loop (forecast → reserve → Erlang C → scale-up/hold; feedback from late jobs) — `figures/fig1_control_loop`, `src/make_fig1.py`.
- Fig. 2 Decomposition ladder (bar chart per trace, two targets).
- Fig. 3 Achieved vs target violation rate (calibrated, uncalibrated, conformal baselines).
- Fig. 4 Cost–SLA frontier per trace.
- Fig. 5 Reserve trajectory and violation rate under a service-time regime change.
- Fig. 6 Testbed: nodes and late fraction over time for calibrated vs reactive.
- Table 1 Related-work positioning. Table 2 Traces. Table 3 Calibration accuracy with CIs.
- Table 4 Cost at equal SLA, paired differences. Table 5 Guarantee check. Table 6 Testbed results.

## Open items before submission

- Testbed: done (five-day calibrated and reactive runs, uncalibrated + hold).
- BACC: done — published control transcribed (src/run_stage2_bacc.py); differences stated in 3.8 and 4.4.
- References: every entry must be checked against the publisher page; statuses were kept in the
  literature-review notes outside this repository (many were confirmed only through search results).
- Journal: confirm SCIE/Scopus status and quartile at submission; check length limits and the
  LaTeX template (sn-jnl), then convert the Markdown drafts.
- Authors (names and order to be supplied); affiliation: Samarkand State University named after
  Sharof Rashidov, Samarkand, Uzbekistan (department and postal address to be supplied);
  data/code availability statement.

## Funding statement (as supplied by the project lead)

This research was funded by the 2026 Research Fund of the Samarkand State University named after
Sharof Rashidov, grant number 1-G-2026-01.05, and by the Agency for Innovative Development under
the Ministry of Higher Education, Science and Innovation of the Republic of Uzbekistan, grant
number AL-9224093980.
