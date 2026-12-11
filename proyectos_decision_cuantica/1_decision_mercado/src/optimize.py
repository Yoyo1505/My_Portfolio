"""Optimización media-varianza con SciPy: solo largo, peso máximo, costos y penalización de rotación."""

import numpy as np
import pandas as pd
from scipy.optimize import minimize


def solve_weights(mu, cov, w_prev, gamma, max_weight, cost_bps, turnover_penalty):
    """Resuelve max mu'w - gamma/2 w'Cw - c*|w - w_prev|_1 con 0<=w<=max_weight y suma<=1."""
    n = len(mu)
    c = cost_bps / 1e4 + turnover_penalty
    eye = np.eye(n)
    ones = np.ones(n)

    def objective(x):
        w, t = x[:n], x[n:]
        return -(mu @ w - 0.5 * gamma * w @ cov @ w - c * t.sum())

    def gradient(x):
        w = x[:n]
        return np.concatenate([-(mu - gamma * cov @ w), np.full(n, c)])

    constraints = [
        {
            "type": "ineq",
            "fun": lambda x: x[n:] - (x[:n] - w_prev),
            "jac": lambda x: np.hstack([-eye, eye]),
        },
        {
            "type": "ineq",
            "fun": lambda x: x[n:] + (x[:n] - w_prev),
            "jac": lambda x: np.hstack([eye, eye]),
        },
        {
            "type": "ineq",
            "fun": lambda x: 1.0 - x[:n].sum(),
            "jac": lambda x: np.concatenate([-ones, np.zeros(n)]),
        },
    ]
    bounds = [(0.0, max_weight)] * n + [(0.0, None)] * n
    x0 = np.concatenate([w_prev, np.zeros(n)])
    result = minimize(
        objective,
        x0,
        jac=gradient,
        bounds=bounds,
        constraints=constraints,
        method="SLSQP",
        options={"maxiter": 500, "ftol": 1e-12},
    )
    if not result.success or not np.all(np.isfinite(result.x)):
        return w_prev.copy(), False
    return np.clip(result.x[:n], 0.0, max_weight), True


def optimize_path(mu_df, ret_df, cov_window, gamma, max_weight, cost_bps, turnover_penalty, horizon):
    """Calcula pesos diarios causales; mu viene de predicciones y la covarianza de rendimientos pasados."""
    tickers = list(mu_df.columns)
    n = len(tickers)
    w_prev = np.zeros(n)
    rows = []
    failures = 0
    for date in mu_df.index:
        pos = ret_df.index.get_loc(date)
        window = ret_df.iloc[pos - cov_window + 1 : pos + 1][tickers].to_numpy()
        cov = np.cov(window, rowvar=False, ddof=1) + 1e-8 * np.eye(n)
        mu = mu_df.loc[date].to_numpy() / horizon
        w, ok = solve_weights(mu, cov, w_prev, gamma, max_weight, cost_bps, turnover_penalty)
        failures += 0 if ok else 1
        rows.append(w)
        w_prev = w
    weights = pd.DataFrame(rows, index=mu_df.index, columns=tickers)
    return weights, failures
