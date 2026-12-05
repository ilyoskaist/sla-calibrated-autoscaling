"""ARIMA, Prophet and LSTM baselines. Forecasts are cached in results/forecasts/.

F[t] = forecast of y[t+h] made at step t. During the training prefix the first
fitted model is used (in-sample); afterwards models are refitted on past data only.
Usage: python heavy_forecasts.py <method> <trace>
"""
import logging
import os
import sys
import warnings
import numpy as np
import pandas as pd
from core import *
from run_stage1 import TRACES, H, FC_DIR

warnings.filterwarnings("ignore")


def fc_arima(y, h, train_days, hist_days=7, window=2 * M):
    from statsmodels.tsa.arima.model import ARIMA
    n = len(y)
    F = np.full(n, np.nan)
    t0 = train_days * M

    def fit(end):
        seg = y[max(0, end - hist_days * M):end]
        best = None
        for order in ((1, 1, 1), (2, 1, 2), (3, 1, 1), (2, 1, 1)):
            try:
                r = ARIMA(seg, order=order).fit()
                if best is None or r.aic < best.aic:
                    best = r
            except Exception:
                pass
        return best

    res = fit(t0)
    for t in range(M, n):
        if t >= t0 and (t - t0) % M == 0:
            new = fit(t)
            res = new or res
        seg = y[max(0, t + 1 - window):t + 1]
        F[t] = res.apply(seg).forecast(h)[-1]
    return np.maximum(F, 0)


def fc_prophet(y, h, train_days, hist_days=7, refit=36):
    from prophet import Prophet
    logging.getLogger("cmdstanpy").setLevel(logging.ERROR)
    logging.getLogger("prophet").setLevel(logging.ERROR)
    n = len(y)
    F = np.full(n, np.nan)
    ts = pd.date_range("2020-01-06", periods=n + h + refit, freq="5min")
    for t in range(M, n, refit):
        a = max(0, t - hist_days * M)
        df = pd.DataFrame({"ds": ts[a:t + 1], "y": y[a:t + 1]})
        m = Prophet(daily_seasonality=True, weekly_seasonality=(t - a) >= 14 * M,
                    yearly_seasonality=False, changepoint_prior_scale=0.05)
        m.fit(df)
        end = min(n, t + refit)
        fut = pd.DataFrame({"ds": ts[t + h:end + h]})
        F[t:end] = m.predict(fut)["yhat"].to_numpy()
    return np.maximum(F, 0)


def fc_lstm(y, h, train_days, win=24, hidden=32, seed=0):
    import torch
    from torch import nn
    torch.manual_seed(seed)
    torch.set_num_threads(1)
    n = len(y)
    F = np.full(n, np.nan)
    t0 = train_days * M
    mu_, sd_ = y[:t0].mean(), y[:t0].std() + 1e-9
    z = (y - mu_) / sd_
    ph = 2 * np.pi * (np.arange(n + h) % M) / M

    def feats(origins):
        """Input window ending at each origin + time-of-day of the target step."""
        idx = origins[:, None] - np.arange(win - 1, -1, -1)[None, :]
        x = np.stack([z[idx],
                      np.sin(ph[origins + h])[:, None].repeat(win, 1),
                      np.cos(ph[origins + h])[:, None].repeat(win, 1)], axis=2)
        return torch.tensor(x, dtype=torch.float32)

    class Net(nn.Module):
        def __init__(self):
            super().__init__()
            self.lstm = nn.LSTM(3, hidden, batch_first=True)
            self.out = nn.Linear(hidden, 1)

        def forward(self, x):
            o, _ = self.lstm(x)
            return self.out(o[:, -1]).squeeze(1)

    net = Net()
    opt = torch.optim.Adam(net.parameters(), lr=3e-3)

    def train(end, epochs):
        org = np.arange(win - 1, end - h)          # targets y[org+h] are known before `end`
        X, Y = feats(org), torch.tensor(z[org + h], dtype=torch.float32)
        net.train()
        for _ in range(epochs):
            perm = torch.randperm(len(org))
            for i in range(0, len(org), 128):
                b = perm[i:i + 128]
                opt.zero_grad()
                loss = nn.functional.mse_loss(net(X[b]), Y[b])
                loss.backward()
                opt.step()

    def predict(a, b):
        net.eval()
        with torch.no_grad():
            F[a:b] = net(feats(np.arange(a, b))).numpy() * sd_ + mu_

    train(t0, 40)
    predict(win - 1, t0)
    for t in range(t0, n, M):
        if t > t0:
            train(t, 5)                           # daily fine-tuning on all past data
        predict(t, min(n, t + M))
    return np.maximum(F, 0)


if __name__ == "__main__":
    method, name = sys.argv[1], sys.argv[2]
    y = load_trace(name)
    fn = {"ARIMA": fc_arima, "Prophet": fc_prophet, "LSTM": fc_lstm}[method]
    F = fn(y, H, TRACES[name])
    np.save(os.path.join(FC_DIR, f"{name}__{method}.npy"), F)
    sl = slice(TRACES[name] * M, len(y) - H)
    print(method, name, accuracy(y, F, H, sl))
