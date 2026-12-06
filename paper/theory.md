# Long-run SLA guarantee of the calibrated reserve

Draft of the theory section. Notation follows `src/queue_sim.py` (`run_policy`, policy `calibrated`).

## 1. Setting

Time is divided into control steps of length Δ, indexed t = 0, 1, 2, …

- n_t — number of jobs that arrive in step t.
- ℓ_t — number of those jobs whose queueing delay exceeds t\* ("late" jobs). We take t\* ≤ Δ, so
  ℓ_t is known exactly at the end of step t+1: by then every job of step t has either started or
  has already waited longer than t\*.
- d_t = ℓ_t − ε n_t — excess of late jobs over the allowance ε ∈ (0, 1).
- c_t — number of active nodes during step t; a node requested at the end of step s serves from
  step s+τ on (start-up delay τ ≥ 0 steps).
- F_t ≥ −B — the workload forecast used at the end of step t (any forecaster; B ≥ 0 bounds how
  negative it may be).
- S_t(·) — the sizing rule at step t (Erlang C with the current service-rate estimate),
  a non-decreasing function from load to nodes.

**Controller.** At the end of step t ≥ 1:

1. reserve update      r_t = max( r_{t−1} + g_t d_{t−1},  r_min ),   g_t > 0;
2. requirement         need_t = S_t( max(F_t + r_t, 0) );
3. scale-up            if need_t exceeds active + starting nodes, the difference is requested at once;
4. scale-down          only if no node is starting, and never below max(need_{t−2}, need_{t−1}, need_t).

In the implementation g_t = η·scale_t / n̄_t, where scale_t is a forecast-error scale and n̄_t a
running mean of jobs per step; r_min is a floor below which forecast + reserve is zero anyway.
The quantity of interest is the job-weighted violation rate

    V_T = ( Σ_{t<T} ℓ_t ) / ( Σ_{t<T} n_t ).

## 2. Assumptions

- **A1 (bounded input).** n_t ≤ n_max and 0 < g_lo ≤ g_t ≤ g_hi for all t.
- **A2 (feasibility, "eventual safety").** There are a capacity c̄ (not above the cluster limit)
  and an integer K_0 ≥ 0 such that, on the sample path considered, c_s ≥ c̄ for
  s = t−K_0, …, t implies ℓ_t ≤ ε n_t. In words: enough nodes, held long enough to drain any
  backlog, keep the late fraction of a step within the allowance.
- **A3 (sizing responds to the reserve).** There is R̄ with S_t(R̄ − B) ≥ c̄ for all t.

Nothing is assumed about the arrival process, the service-time distribution, the quality of the
forecast or stationarity. A2 is the only place where the workload enters, and it is a
feasibility condition: if it fails for every c̄ the SLA cannot be met by any controller on that
cluster.

## 3. Results

Let K = K_0 + τ and δ = g_hi (1 − ε) n_max (the largest possible increase of the reserve in one step).

**Lemma 1 (capacity follows the reserve).** If r_s ≥ R̄ for s = u−τ, …, u−1, then c_u ≥ c̄.

*Proof.* At the end of step u−τ, need ≥ S(max(F + r, 0)) ≥ S(R̄ − B) ≥ c̄ by A3 and monotonicity,
so after rule 3 active + starting ≥ c̄, and every node starting at that moment is active by step u.
During steps u−τ, …, u−1 rule 4 removes nodes only when none is starting and leaves at least
need_s ≥ c̄ active. Hence c_u ≥ c̄. ∎

**Theorem 1 (the reserve is bounded above).** Under A1–A3,

    r_t ≤ R_max := max(r_0, R̄) + (K + 1) δ    for all t.

*Proof.* Suppose not, and let t be the first step with r_t > R_max. Then r_t > r_{t−1}, so
d_{t−1} > 0, i.e. ℓ_{t−1} > ε n_{t−1}. Since the reserve rises by at most δ per step,
r_{t−j} ≥ r_t − jδ > max(r_0, R̄) + (K + 1 − j) δ ≥ R̄ for j = 1, …, K+1 (these steps exist because
r_t > r_0 + (K+1)δ forces t > K+1). So r_s ≥ R̄ for all s from t−1−K to t−2; by Lemma 1,
c_u ≥ c̄ for u = t−1−K_0, …, t−1, and A2 gives ℓ_{t−1} ≤ ε n_{t−1} — a contradiction. ∎

**Theorem 2 (SLA guarantee).** Under A1–A3, for every horizon T,

    V_T ≤ ε + R · ( 1/g_1 + W_T ) / Σ_{t<T} n_t ,

where R = R_max − r_min and W_T = Σ_{t=1}^{T−1} ( 1/g_{t+1} − 1/g_t )^+ is the upward variation
of the inverse step size.

*Proof.* The floor only raises the reserve, so r_t ≥ r_{t−1} + g_t d_{t−1}, i.e.
d_{t−1} ≤ a_t (ρ_t − ρ_{t−1}) with a_t = 1/g_t and ρ_t = r_t − r_min ∈ [0, R] (Theorem 1).
Summation by parts gives

    Σ_{t=1}^{T} a_t (ρ_t − ρ_{t−1}) = a_T ρ_T − a_1 ρ_0 + Σ_{t=1}^{T−1} ρ_t (a_t − a_{t+1})
                                    ≤ R ( a_T + Σ_{t=1}^{T−1} (a_t − a_{t+1})^+ ) = R ( a_1 + W_T ),

the last equality because a_T − a_1 = Σ (a_{t+1} − a_t). Hence Σ_{t<T} ℓ_t − ε Σ_{t<T} n_t ≤ R (a_1 + W_T);
divide by Σ n_t. ∎

**Corollary 1 (constant step size).** If g_t ≡ g, then W_T = 0, no floor is needed, and

    Σ_{t<T} ℓ_t − ε Σ_{t<T} n_t = ( r_T − r_0 ) / g        (exact identity),
    V_T ≤ ε + ( R_max − r_0 ) / ( g Σ_{t<T} n_t ) = ε + O(1/T).

**Corollary 2 (step size refreshed J times).** If g_t changes at most J times up to T, then
W_T ≤ J (1/g_lo − 1/g_hi). Refreshing the scale once per day keeps the extra term a factor
"steps per day" (288 here) smaller than refreshing it at every step.

**Remark 1 (two-sided statement).** The guarantee is one-sided, which is what an SLA requires.
If, in addition, a persistently low reserve makes ℓ_t ≥ ε n_t (the load is high enough for the
constraint to bind), the same argument bounds the reserve from below and V_T → ε: the controller
does not over-deliver in the long run. When the constraint does not bind even at minimum
capacity there is nothing to save.

**Remark 2 (what the theorem does not say).** (i) It is a long-run statement; over a short window
the violation rate can exceed ε by R(1/g_1 + W_T)/Σn, which is why Section 4 reports that term.
(ii) A2 is a condition on the sample path; it excludes a cluster limit below c̄ and workloads
whose backlog cannot be drained in bounded time. (iii) Exact one-step feedback needs t\* ≤ Δ;
with longer t\* the feedback of step t is delayed by ⌈t\*/Δ⌉ steps, which enlarges K only.
(iv) The bound says nothing about cost; cost is an empirical question.

## 4. Relation to prior results

The update is online gradient descent on the pinball loss (quantile tracking), as in adaptive
conformal inference (Gibbs and Candès, 2021), and the argument "bounded iterate ⇒ telescoping sum
⇒ long-run rate" is the one used there, in rolling risk control (Feldman et al., 2022) and in
conformal decision theory (Lekeufack et al., 2024). Theorem 2 instantiates that argument for a
queueing system; the points that need separate treatment are:

1. the loss fed back is the number of late jobs of a step, unbounded in [0, 1] terms and weighted
   by job counts, so the guarantee is on the job-weighted rate V_T (the SLA as customers see it)
   rather than on a per-step average;
2. capacity reacts to the reserve only after the start-up delay and after the backlog has drained;
   this is absorbed in K = K_0 + τ through Lemma 1, which uses the specific scale-up/scale-down rules;
3. the step size varies with the workload scale; its effect is the explicit term W_T.

Autoscalers that feed observed SLO violations into a conformal level (BACC; HARP) state no
violation-rate guarantee; BACC explicitly disclaims one, and HARP proves only a tracking-regret
bound for its policy arbiter.

## 5. Numerical check (`src/check_theorem.py`, `results/theorem_check.csv`)

Five traces × 3 seeds, exponential service, targets 5 % and 1 %; step size refreshed every step,
once a day, or frozen after the warm-up period. "Bound" is R(1/g_1 + W_T)/Σn with R the realised
range of the reserve (an a-posteriori value; R_max itself depends on the unknown c̄ and K_0).

| target | step size   | achieved, % | over-provisioning, % | bound on the excess, pct. points |
|--------|-------------|-------------|----------------------|----------------------------------|
| 5 %    | every step  | 4.88        | 36.7                 | 5.25                             |
| 5 %    | once a day  | 5.03        | 36.0                 | 1.14                             |
| 5 %    | frozen      | 4.91        | 36.9                 | 0.71                             |
| 1 %    | every step  | 0.95        | 59.6                 | 3.67                             |
| 1 %    | once a day  | 1.04        | 55.5                 | 0.75                             |
| 1 %    | frozen      | 1.02        | 57.9                 | 0.50                             |

- The identity behind the proof holds to rounding error (max. deviation 1e-11 jobs) in all 90 runs.
- With a frozen step size the exact excess (r_T − r_0)/(g Σn) is between −0.47 and +0.25 pct. points over the 30 runs.
- The three schedules give the same SLA and cost, but only the daily and frozen ones have an
  informative bound; refreshing the scale at every step makes the bound vacuous (W_T large)
  although the achieved rate is the same.
- Largest per-trace mean for the daily schedule: 1.25 % at the 1 % target and 5.19 % at the 5 %
  target (Azure Functions HTTP). In every one of the 90 runs the achieved rate is below
  target + bound (smallest margin 0.18 pct. points).

**Consequence for the method.** The scale should be refreshed once per day rather than at every
step. The results reported so far (stages 1–3 and the server testbed) used the every-step
schedule and have to be regenerated with the daily one for the paper; the check above indicates
that the numbers will change within seed noise.
