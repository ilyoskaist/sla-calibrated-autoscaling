"""Core of the trace-driven autoscaling study.

Notation follows chapter IV of the project report:
  dt = 5 min step, m = 288 steps per day, tau = start-up delay (steps),
  mu = node capacity (load units per step), U* = target utilisation,
  rule (4.10): N(t+tau) = ceil((yhat_{t+tau} + k*sigma_e) / (mu*U*)).
"""
import math
import os
import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
M = 288  # steps per day at 5-minute resolution


# ----------------------------------------------------------------- traces
def load_trace(name, mean_load=40.0, step_min=5):
    """Per-minute counts -> 5-minute load series rescaled to a given mean."""
    c = pd.read_csv(os.path.join(ROOT, "data", "series", name + ".csv"))["count"].to_numpy(float)
    n = len(c) // step_min * step_min
    y = c[:n].reshape(-1, step_min).sum(axis=1)
    return y * (mean_load / y.mean())


def synthetic_trace(days=3, lam0=40.0, A=25.0, sigma=3.0, n_bursts=6, seed=0):
    """Workload model (4.1) of the report."""
    rng = np.random.default_rng(seed)
    n = days * M
    t = np.arange(n)
    y = lam0 + A * np.sin(2 * np.pi * t / M - np.pi / 2) + rng.normal(0, sigma, n)
    for _ in range(n_bursts):
        s = rng.integers(0, n - 10)
        d = rng.integers(4, 11)            # 20-50 minutes
        y[s:s + d] += rng.uniform(20, 35)
    return np.maximum(y, 1.0)


# ------------------------------------------------------------- forecasters
# Every forecaster returns F with F[t] = forecast of y[t+h] made at step t
# from y[0..t]; NaN where no forecast is available yet.
def fc_naive(y, h):
    return y.copy()


def fc_seasonal_naive(y, h, m=M):
    F = np.full(len(y), np.nan)
    idx = np.arange(len(y)) + h - m
    ok = idx >= 0
    F[ok] = y[idx[ok]]
    return F


def fc_moving_average(y, h, w=12):
    F = np.full(len(y), np.nan)
    cs = np.cumsum(np.insert(y, 0, 0.0))
    F[w - 1:] = (cs[w:] - cs[:-w]) / w
    return F


def fc_holt(y, h, alpha=0.3, beta=0.01):
    F = np.full(len(y), np.nan)
    l, b = y[0], 0.0
    for t in range(1, len(y)):
        l_new = alpha * y[t] + (1 - alpha) * (l + b)
        b = beta * (l_new - l) + (1 - beta) * b
        l = l_new
        F[t] = l + h * b
    return F


def fc_holt_winters(y, h, alpha=0.3, beta=0.01, gamma=0.3, m=M):
    """Additive Holt-Winters (4.6)-(4.9); the first season initialises the model."""
    n = len(y)
    F = np.full(n, np.nan)
    if n <= m:
        return F
    l = y[:m].mean()
    b = 0.0
    s = (y[:m] - l).copy()          # s[i] holds the seasonal term of phase i
    for t in range(m, n):
        p = t % m
        l_new = alpha * (y[t] - s[p]) + (1 - alpha) * (l + b)
        b = beta * (l_new - l) + (1 - beta) * b
        s[p] = gamma * (y[t] - l_new) + (1 - gamma) * s[p]
        l = l_new
        F[t] = l + h * b + s[(t + h) % m]
    return F


def fc_sar(y, h, m=M, refit=36):
    """Seasonal autoregression (4.18), OLS on an expanding window, refit every 3 h."""
    n = len(y)
    F = np.full(n, np.nan)
    start = m + 2
    w = None
    for t in range(start, n):
        if (t - start) % refit == 0 and t - h > start + 20:
            tt = np.arange(start, t - h + 1)          # origins with known targets
            X = np.column_stack([np.ones(len(tt)), y[tt], y[tt - 1], y[tt - 2], y[tt + h - m]])
            w = np.linalg.lstsq(X, y[tt + h], rcond=None)[0]
        if w is not None:
            F[t] = w @ np.array([1.0, y[t], y[t - 1], y[t - 2], y[t + h - m]])
    return F


def fc_oracle(y, h):
    F = np.full(len(y), np.nan)
    F[:len(y) - h] = y[h:]
    return F


def forecast_errors(y, F, h):
    """e[t] = y[t] - forecast of y[t] made h steps earlier (NaN if none)."""
    e = np.full(len(y), np.nan)
    e[h:] = y[h:] - F[:-h]
    return e


def rolling_sigma(e, window=M, min_obs=24):
    """Std of the last `window` known forecast errors at each step (RMS, zero-mean)."""
    s = pd.Series(e ** 2).rolling(window, min_periods=min_obs).mean()
    return np.sqrt(s.to_numpy())


# ---------------------------------------------------------------- policies
class Cluster:
    """Fluid cluster model: active nodes + nodes still starting up."""

    def __init__(self, n0, tau):
        self.active = n0
        self.pending = []           # list of (ready_step, count)
        self.tau = tau
        self.actions = 0
        self.last_action = -10 ** 9

    def tick(self, t):
        ready = sum(c for r, c in self.pending if r <= t)
        self.pending = [(r, c) for r, c in self.pending if r > t]
        self.active += ready

    @property
    def n_pending(self):
        return sum(c for _, c in self.pending)

    def add(self, t, k):
        if k > 0:
            self.pending.append((t + self.tau, k))
            self.actions += 1
            self.last_action = t

    def remove(self, t, k):
        k = min(k, self.active - 1)
        if k > 0:
            self.active -= k
            self.actions += 1
            self.last_action = t


def reactive_step(cl, t, y_t, mu, umax=0.8, umin=0.4, dplus=0.25, dminus=0.20, cooldown=3):
    """Threshold rule (4.4)-(4.5)."""
    if t - cl.last_action < cooldown:
        return
    u = y_t / (mu * cl.active)
    if u > umax and cl.n_pending == 0:
        cl.add(t, math.ceil(dplus * cl.active))
    elif u < umin and cl.n_pending == 0:
        cl.remove(t, max(1, math.floor(dminus * cl.active)))


def simulate(y, policy, mu=5.0, tau=3, ustar=0.7, n0=None, F=None, sigma=None, k=1.0,
             cooldown=3, static_n=None, down_gap=1, size_fn=None, reactive_kw=None):
    """Run one policy over the load series y; returns the node count per step.

    policy: 'static' | 'reactive' | 'hpa' | 'predictive'
    size_fn: optional function load -> nodes replacing ceil(load/(mu*U*)).
    """
    n = len(y)
    if size_fn is None:
        size_fn = lambda load: max(1, math.ceil(load / (mu * ustar)))
    if n0 is None:
        n0 = size_fn(y[0])
    rkw = dict(cooldown=cooldown, **(reactive_kw or {}))
    if policy == "static":
        return np.full(n, static_n, dtype=int), 0
    cl = Cluster(n0, tau)
    N = np.zeros(n, dtype=int)
    for t in range(n):
        cl.tick(t)
        N[t] = cl.active
        if policy == "reactive":
            reactive_step(cl, t, y[t], mu, **rkw)
        elif policy == "hpa":
            # Kubernetes HPA target tracking: desired = ceil(N * U / U*), 10 % tolerance
            ratio = y[t] / (mu * cl.active) / ustar
            if abs(ratio - 1.0) > 0.1:
                desired = max(1, math.ceil(cl.active * ratio))
                total = cl.active + cl.n_pending
                if desired > total:
                    cl.add(t, desired - total)
                elif desired < cl.active and cl.n_pending == 0:
                    cl.remove(t, cl.active - desired)
        elif policy == "predictive":
            if F is None or np.isnan(F[t]) or np.isnan(sigma[t]):
                reactive_step(cl, t, y[t], mu, **rkw)   # guard: no model yet
                continue
            if t - cl.last_action < cooldown:
                continue
            target = size_fn(max(F[t] + k * sigma[t], 0.0))
            total = cl.active + cl.n_pending
            if target > total:
                cl.add(t, target - total)
            elif cl.n_pending == 0 and total - target > down_gap:
                cl.remove(t, total - target)
        else:
            raise ValueError(policy)
    return N, cl.actions


# ----------------------------------------------------------------- metrics
def metrics(y, N, mu=5.0, price=0.192, dt_h=5 / 60, sl=slice(None), actions=None):
    y, N = y[sl], N[sl]
    cap = mu * N
    over = y > cap
    return {
        "sla_viol_pct": 100.0 * over.mean(),
        "unserved_pct": 100.0 * np.maximum(y - cap, 0).sum() / y.sum(),
        "util_pct": 100.0 * (np.minimum(y, cap) / cap).mean(),
        "node_hours": N.sum() * dt_h,
        "cost_usd": N.sum() * dt_h * price,
        "actions": actions if actions is not None else int((np.diff(N) != 0).sum()),
    }


def accuracy(y, F, h, sl):
    """WAPE (sum|e|/sum y, robust to zero load) / RMSE of h-step forecasts over the evaluation slice."""
    e = forecast_errors(y, F, h)[sl]
    yy = y[sl]
    ok = ~np.isnan(e)
    return {"wape": 100 * np.abs(e[ok]).sum() / yy[ok].sum(),
            "rmse": float(np.sqrt(np.mean(e[ok] ** 2)))}


# ------------------------------------------------- SLA-calibrated controller
def simulate_calibrated(y, F, sigma, eps=0.01, eta=1.0, mu=5.0, tau=3, stab=3,
                        size_fn=None, r0=1.0, reactive_kw=None, feedback="forecast"):
    """Predictive controller whose reserve r_t is calibrated online to a target
    SLA-violation rate eps (quantile tracking):

        P_t = yhat_{t+tau} + r_t,   N = ceil(P_t / mu)
        r_{t+1} = r_t + eta * sigma_t * (1[y_t > P_{t-tau}] - eps)

    feedback="forecast" counts a miss when the load exceeds the provisioned-for
    load P (conservative: the real violation rate stays below eps);
    feedback="capacity" counts real violations y_t > mu*N_t (rate tracks eps).
    Scale-up requests are issued without cooldown; scale-down is allowed only to
    the largest requirement seen in the last `stab` steps (stabilisation window)
    and never below what the current load needs.
    Returns (N, actions, r_trace).
    """
    n = len(y)
    if size_fn is None:
        size_fn = lambda load: max(1, math.ceil(load / mu))
    cl = Cluster(max(1, math.ceil(y[0] / (mu * 0.7))), tau)
    N = np.zeros(n, dtype=int)
    P = np.full(n, np.nan)
    R = np.full(n, np.nan)
    r = None
    need_hist = []
    for t in range(n):
        cl.tick(t)
        N[t] = cl.active
        if np.isnan(F[t]) or np.isnan(sigma[t]):
            reactive_step(cl, t, y[t], mu, **(reactive_kw or {}))
            continue
        if r is None:
            r = r0 * sigma[t]
        if t >= tau and not np.isnan(P[t - tau]):
            if feedback == "forecast":      # miss of the provisioned-for load
                miss = y[t] > P[t - tau]
            else:                           # "capacity": actual SLA violation
                miss = y[t] > mu * N[t]
            r += eta * sigma[t] * ((1.0 if miss else 0.0) - eps)
        P[t] = max(F[t] + r, 0.0)
        R[t] = r
        need = max(size_fn(P[t]), size_fn(y[t]))
        need_hist.append(need)
        total = cl.active + cl.n_pending
        if need > total:
            cl.add(t, need - total)
        else:
            keep = max(need_hist[-stab:]) if stab > 0 else need
            if cl.n_pending == 0 and cl.active > keep:
                cl.remove(t, cl.active - keep)
    return N, cl.actions, R
