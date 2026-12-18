"""Job-level (queueing) evaluation of autoscaling policies.

The cluster is a FCFS multi-server queue with a time-varying number of nodes;
each node runs one job at a time. The SLA is defined on the waiting time:
    P(W_q > t*) <= eps                                  (report, eq. 4.15)
Time unit: minutes. Control step: 5 minutes.
"""
import heapq
import math
from collections import deque
import numpy as np
from core import M, Cluster, forecast_errors, rolling_sigma

DT = 5.0          # control step, minutes


# ----------------------------------------------------------------- Erlang C
def erlang_c(c, a):
    """Probability of waiting in M/M/c with offered load a = lambda/mu (c > a)."""
    if c <= a:
        return 1.0
    b = 1.0
    for k in range(1, c + 1):          # Erlang B recursion
        b = a * b / (k + a * b)
    return b / (1.0 - (a / c) * (1.0 - b))


def p_wait_exceeds(c, lam, mu, tstar, cv2=1.0):
    """P(W_q > t*) for M/M/c (cv2 = 1) or the Allen-Cunneen M/G/c approximation."""
    a = lam / mu
    if c <= a:
        return 1.0
    return erlang_c(c, a) * math.exp(-2.0 * (c * mu - lam) * tstar / (1.0 + cv2))


def size_erlang(lam, mu, tstar, eps, cv2=1.0):
    """Rule (4.16): the smallest c with P(W_q > t*) <= eps."""
    if lam <= 0:
        return 1
    c = max(1, int(lam / mu) + 1)
    while p_wait_exceeds(c, lam, mu, tstar, cv2) > eps:
        c += 1
    return c


def size_util(lam, mu, ustar):
    """Rule (4.3): target utilisation."""
    return max(1, math.ceil(lam / (mu * ustar)))


# ---------------------------------------------------------------- workload
def make_jobs(counts_per_min, mean_rate, mean_service, cv=1.0, seed=0, shift=None):
    """Thin/scale a per-minute arrival-count trace to `mean_rate` jobs/min and draw
    service times (exponential for cv = 1, log-normal otherwise)."""
    rng = np.random.default_rng(seed)
    lam = counts_per_min * (mean_rate / counts_per_min.mean())
    n_min = rng.poisson(lam)
    arr = np.repeat(np.arange(len(lam), dtype=float), n_min) + rng.random(n_min.sum())
    arr.sort()
    if cv == 1.0:
        svc = rng.exponential(mean_service, len(arr))
    else:
        s2 = math.log(1.0 + cv * cv)
        svc = rng.lognormal(math.log(mean_service) - s2 / 2, math.sqrt(s2), len(arr))
    if shift is not None:                 # regime change: (time in minutes, service-time factor)
        svc = np.where(arr >= shift[0], svc * shift[1], svc)
    return arr, svc


class QueueCluster:
    """Event-driven FCFS queue advanced one control step at a time."""

    def __init__(self, arr, svc):
        self.arr, self.svc = arr, svc
        self.n = len(arr)
        self.wait = np.full(self.n, np.nan)
        self.i = 0
        self.busy = []
        self.queue = deque()
        self.now = 0.0

    def _fill(self, c, t):
        while self.queue and len(self.busy) < c:
            j = self.queue.popleft()
            self.wait[j] = t - self.arr[j]
            heapq.heappush(self.busy, t + self.svc[j])

    def advance(self, c, t_end):
        arr, svc, busy, queue = self.arr, self.svc, self.busy, self.queue
        self._fill(c, self.now)
        i, n = self.i, self.n
        while True:
            ta = arr[i] if i < n else math.inf
            tc = busy[0] if busy else math.inf
            if min(ta, tc) >= t_end:
                break
            if tc <= ta:
                heapq.heappop(busy)
                self._fill(c, tc)
            else:
                if len(busy) < c and not queue:
                    self.wait[i] = 0.0
                    heapq.heappush(busy, ta + svc[i])
                else:
                    queue.append(i)
                i += 1
        self.i = i
        self.now = t_end


# -------------------------------------------------------------- BACC feedback law
class bacc_state:
    """Risk-tolerance control of BACC (Liu, Farkiani, Li, Crowley, arXiv:2606.20575v2, Sec. III),
    transcribed for a decision at every control step, with the Erlang C sizing of this paper in
    place of BACC's measured load profile and without its per-minute early trigger.

      score      s = (y + c) / (F + c), clipped to [1/20, 20]; history of `hist` steps (12 h)
      quantile   q = s_(j), j = min(m, ceil((m + 1)(1 - a))); demand = max(0, (F + c) q - c)
      pacing     a_pace <- clip(a_pace - eta * e, [0.2 eps, 0.9]), e = max(rolling 24 h,
                 cumulative) violation rate - eps, eta = 1.0 if e > 0 else 0.2      (eq. 9)
      ceiling    a = max(0.1 eps, min(a_pace, p_F_max / kappa))                 (eqs. 10-12)
    The accounting period is [t0, T) (the evaluation period); before t0 the ceiling is off.
    """

    def __init__(self, conf, eps, T, first, y):
        self.eps, self.T, self.first, self.y = eps, T, first, y
        self.c = conf.get("c", 1.0)
        self.hist = conf.get("hist", M // 2)
        self.roll = conf.get("roll", M)
        self.up, self.down = conf.get("up", 1.0), conf.get("down", 0.2)
        self.a_lo, self.a_hi = conf.get("a_min", 0.2 * eps), conf.get("a_max", 0.9)
        self.a_cal = conf.get("a_cal_min", 0.1 * eps)
        self.ceiling = conf.get("ceiling", True)
        self.t0 = conf.get("t0", 0)
        self.a_pace = eps
        self.a = eps
        self.scores = []
        self.late = np.zeros(T)
        self.jobs = np.zeros(T)
        self.plan_d = np.full(T, np.nan)          # calibrated demand planned for each step
        self.plan_a = np.full(T, np.nan)          # risk tolerance recorded with that plan
        self.acc = dict(N=0.0, B=0.0, K1=0.0, U1=0.0, K0=0.0, U0=0.0, A=0.0)
        self.cum0 = [0.0, 0.0]
        self.demand = 0.0

    def step(self, t, F, wait, tau, tstar):
        y, c = self.y, self.c
        if t >= tau and not np.isnan(F[t - tau]):                   # score of the completed step t
            s = (y[t] + c) / (max(F[t - tau], 0.0) + c)
            self.scores.append(min(max(s, 1 / 20), 20.0))
            self.scores = self.scores[-self.hist:]
        if t >= 1:                                                  # SLA outcome of step t - 1
            u = t - 1
            a, b = self.first[u], self.first[u + 1]
            w = wait[a:b]
            self.late[u], self.jobs[u] = np.count_nonzero(np.isnan(w) | (w > tstar)), b - a
            self.cum0[0] += self.late[u]
            self.cum0[1] += self.jobs[u]
            if u >= self.t0:
                A = self.acc
                if u == self.t0:
                    for k in A:
                        A[k] = 0.0
                    self.cum0 = [self.late[u], self.jobs[u]]
                A["N"] += self.jobs[u]
                A["B"] += self.late[u]
                if not np.isnan(self.plan_d[u]):
                    miss = y[u] > self.plan_d[u]
                    A["K1" if miss else "K0"] += self.late[u]
                    A["U1" if miss else "U0"] += self.jobs[u]
                    A["A"] += self.jobs[u] * self.plan_a[u]
            lo = max(0, t - self.roll)
            roll = self.late[lo:t].sum() / max(self.jobs[lo:t].sum(), 1.0)
            cum = self.cum0[0] / max(self.cum0[1], 1.0)
            e = max(roll, cum) - self.eps
            self.a_pace = min(max(self.a_pace - (self.up if e > 0 else self.down) * e, self.a_lo), self.a_hi)
        a = self.a_pace
        if self.ceiling and t > self.t0 and self.acc["N"] > 0:
            A, eps = self.acc, self.eps
            tk = t - self.t0
            n_rem = A["N"] / tk * (self.T - t)
            if n_rem > 0:
                v_last = self.late[t - 1] / self.jobs[t - 1] if self.jobs[t - 1] > 0 else 0.0
                rho = v_last * min(tau * A["N"] / tk, n_rem)
                u_k = min(max((eps * (A["N"] + n_rem) - A["B"] - rho) / n_rem, 0.0), 1.0)
                p1 = (A["K1"] + 0.5) / (A["U1"] + 1.0)
                p0 = (A["K0"] + 0.5) / (A["U0"] + 1.0)
                if u_k < eps and p1 > p0:
                    pf = min(max((u_k - p0) / (p1 - p0), 0.0), 1.0)
                elif u_k < p0:
                    pf = 0.0
                else:
                    pf = 1.0
                kappa = min(max((A["U1"] + 0.5) / (A["A"] + 0.5), 0.1), 10.0)
                a = max(self.a_cal, min(a, pf / kappa))
        self.a = a
        f = max(F[t], 0.0)
        if self.scores:
            sc = np.sort(self.scores)
            m = len(sc)
            q = sc[min(m, math.ceil((m + 1) * (1 - a))) - 1]
        else:
            q = 1.0
        self.demand = max(0.0, (f + c) * q - c)
        if t + tau < self.T:
            self.plan_d[t + tau] = self.demand
            self.plan_a[t + tau] = a


# -------------------------------------------------------------- closed loop
def run_policy(arr, svc, y, policy, size_fn, tau=3, F=None, k=1.0, eps=0.05, eta=1.0,
               tstar=1.0, static_n=None, stab=None, cooldown=3, sigma=None, r0=0.0, n0=None,
               mu_online=False, mu_alpha=0.05, conf=None,
               scale_every=M, scale_from=0, log=None, cluster_tau=None):
    """Closed-loop run. y[t] = arrivals in step t (the monitored signal).

    policy: 'static' | 'reactive' (sizes for the current rate) |
            'predictive' (report rule: forecast + k*sigma, cooldown) |
            'calibrated' (forecast + online-calibrated reserve) |
            'conformal' (forecast + conformal quantile of past forecast errors; the
                         miscoverage level a is adapted online, see `conf`)
    conf: {"mode": "aci", "alpha": target miscoverage, "gamma": step}  -- adaptive conformal
          inference (Gibbs & Candes 2021): a += gamma * (alpha - [y > forecast + reserve]);
          {"mode": "pace", "up": 1.0, "down": 0.2, "roll": steps, "a_min", "a_max"} -- the
          level is paced by the SLA error e = max(rolling, cumulative violation rate) - eps
          with asymmetric steps (the BACC recursion, Liu et al. 2026, without its
          fixed-period budget ceiling and with the same Erlang C sizing as the other rules);
          {"mode": "bacc", "t0": first evaluation step, ...} -- BACC's full risk-tolerance
          control as published (see class bacc_state), with Erlang C sizing.
    size_fn: jobs-per-step -> nodes.
    mu_online=True: the mean service time is re-estimated online (exponential
    moving average over the jobs of each step, two steps old so that most have
    finished) and passed to size_fn(jobs, mu), which must then accept it.
    scale_every / scale_from: the step size g = eta * scale / n_bar of the calibrated rule
    is refreshed at every step before `scale_from` and every `scale_every` steps after it
    (math.inf: frozen). The default refreshes it once a day, which keeps the
    bound of the guarantee (paper/theory.md, Theorem 2) informative. log: optional dict that receives the per-step traces
    g (step size), late and n (late jobs and jobs fed back at that step).
    tau: steps from a decision to its effect. A decision is taken at the end of step t (after
    the arrivals of step t are known); a node requested then serves from step t + tau, i.e.
    after a start-up delay of (tau - 1) control steps. It is also the forecast horizon.
    stab: length of the hold window of the calibrated and conformal rules (default: tau).
    cluster_tau: start-up offset of the cluster if it differs from the controller's tau
    (used to replay the testbed, whose workers join one step later than its controller assumed).
    Returns per-step node counts, waits per job, reserve trace.
    """
    T = len(y)
    q = QueueCluster(arr, svc)
    step_of = np.minimum((arr // DT).astype(int), T - 1)
    first = np.searchsorted(step_of, np.arange(T + 1))     # job index range of each step
    if sigma is None and F is not None:
        sigma = rolling_sigma(forecast_errors(y, F, tau))
    if n0 is None:
        n0 = static_n if policy == "static" else size_fn(max(y[0], 1.0))
    if stab is None:
        stab = tau
    cl = Cluster(n0, tau if cluster_tau is None else cluster_tau)
    N = np.zeros(T, dtype=int)
    R = np.full(T, np.nan)
    r = g = None
    f_max = 0.0
    if log is not None:
        log.update(g=np.full(T, np.nan), late=np.zeros(T), n=np.zeros(T), floor=np.zeros(T, dtype=bool))
    need_hist = []
    n_bar = max(y[:M].mean(), 1.0)
    s_bar = None
    size0 = size_fn
    for t in range(T):
        cl.tick(t)
        N[t] = cl.active
        q.advance(cl.active, (t + 1) * DT)
        if policy == "static":
            continue
        if mu_online and t >= 2 and first[t - 1] > first[t - 2]:
            m_ = svc[first[t - 2]:first[t - 1]].mean()
            s_bar = m_ if s_bar is None else s_bar + mu_alpha * (m_ - s_bar)
            size_fn = lambda jobs, _mu=1.0 / s_bar: size0(jobs, _mu)
        have_fc = F is not None and not np.isnan(F[t]) and not np.isnan(sigma[t])
        if policy == "reactive" or not have_fc:
            need = size_fn(y[t])
            total = cl.active + cl.n_pending
            if need > total:
                cl.add(t, need - total)
            elif cl.n_pending == 0 and need < 0.9 * cl.active:
                cl.remove(t, cl.active - need)
        elif policy == "predictive":
            if t - cl.last_action < cooldown:
                continue
            need = size_fn(max(F[t] + k * sigma[t], 0.0))
            total = cl.active + cl.n_pending
            if need > total:
                cl.add(t, need - total)
            elif cl.n_pending == 0 and total - need > 1:
                cl.remove(t, total - need)
        elif policy == "calibrated":
            if r is None:
                r = r0
            # Exact feedback with one step of lag: every job of step t-1 has either
            # started by now or has already waited longer than t*.
            if t >= 1:
                a, b = first[t - 1], first[t]
                w = q.wait[a:b]
                late = np.count_nonzero(np.isnan(w) | (w > tstar))
                n_bar += 0.01 * ((b - a) - n_bar)            # running mean of jobs per step
                scale = max(sigma[t], math.sqrt(max(F[t], 1.0)))
                if g is None or t < scale_from or (t - scale_from) % scale_every == 0:
                    g = eta * scale / n_bar                  # step size, in load units per late job
                # job-weighted update: sum(late) / sum(jobs) -> eps
                r += g * (late - eps * (b - a))
                f_max = max(f_max, F[t])
                if log is not None and r < -f_max:
                    log["floor"][t] = True
                r = max(r, -f_max)                           # floor: below it forecast + reserve is 0 anyway
                if log is not None:
                    log["g"][t], log["late"][t], log["n"][t] = g, late, b - a
            R[t] = r
            P = max(F[t] + r, 0.0)
            need = size_fn(P)
            need_hist.append(need)
            total = cl.active + cl.n_pending
            if need > total:
                cl.add(t, need - total)
            else:
                keep = max(need_hist[-stab:])
                if cl.n_pending == 0 and cl.active > keep:
                    cl.remove(t, cl.active - keep)
        elif policy == "conformal" and conf["mode"] == "bacc":
            if r is None:
                r = bacc_state(conf, eps, T, first, y)
            r.step(t, F, q.wait, tau, tstar)
            R[t] = r.a
            need = size_fn(r.demand)
            need_hist.append(need)
            total = cl.active + cl.n_pending
            if need > total:
                cl.add(t, need - total)
            else:
                keep = max(need_hist[-stab:])
                if cl.n_pending == 0 and cl.active > keep:
                    cl.remove(t, cl.active - keep)
        elif policy == "conformal":
            if r is None:
                r = conf.get("a0", conf.get("alpha", eps))        # r holds the level a here
                err_f = forecast_errors(y, F, tau)
                q_hist = np.full(T, np.nan)
                late_n, job_n = np.zeros(T), np.zeros(T)
            if conf["mode"] == "aci":
                if t >= tau and not np.isnan(q_hist[t - tau]):
                    miss = float(y[t] > F[t - tau] + q_hist[t - tau])
                    r += conf.get("gamma", 0.01) * (conf["alpha"] - miss)
            elif t >= 1:
                a, b = first[t - 1], first[t]
                w = q.wait[a:b]
                late_n[t], job_n[t] = np.count_nonzero(np.isnan(w) | (w > tstar)), b - a
                lo = max(0, t - conf.get("roll", 36) + 1)
                roll = late_n[lo:t + 1].sum() / max(job_n[lo:t + 1].sum(), 1.0)
                cum = late_n[:t + 1].sum() / max(job_n[:t + 1].sum(), 1.0)
                e = max(roll, cum) - eps
                r -= (conf.get("up", 1.0) if e > 0 else conf.get("down", 0.2)) * e
                r = min(max(r, conf.get("a_min", 0.001)), conf.get("a_max", 0.5))
            R[t] = r
            known = err_f[max(0, t - M + 1):t + 1]
            known = known[~np.isnan(known)]
            reserve = float(np.quantile(known, min(max(1.0 - r, 0.0), 1.0)))
            q_hist[t] = reserve
            need = size_fn(max(F[t] + reserve, 0.0))
            need_hist.append(need)
            total = cl.active + cl.n_pending
            if need > total:
                cl.add(t, need - total)
            else:
                keep = max(need_hist[-stab:])
                if cl.n_pending == 0 and cl.active > keep:
                    cl.remove(t, cl.active - keep)
        else:
            raise ValueError(policy)
    q.advance(cl.active, math.inf)
    return N, q.wait, R


def job_metrics(arr, svc, wait, N, t0_step, tstar=1.0):
    """Metrics over jobs arriving from control step t0_step on."""
    sel = arr >= t0_step * DT
    w = wait[sel]
    node_min = N[t0_step:].sum() * DT
    return {
        "viol_pct": 100.0 * (w > tstar).mean(),
        "mean_wait_s": 60.0 * w.mean(),
        "p99_wait_s": 60.0 * np.percentile(w, 99),
        "over_pct": 100.0 * node_min / svc[sel].sum() - 100.0,
        "node_hours": node_min / 60.0,
        "actions": int((np.diff(N[t0_step:]) != 0).sum()),
    }
