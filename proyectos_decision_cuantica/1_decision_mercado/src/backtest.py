"""Backtest con rezago de ejecución, costos por rotación y métricas de desempeño."""

import numpy as np
import pandas as pd

from src import config


def backtest(weights, returns, cost_bps, lag):
    """Ejecuta pesos decididos al cierre de t desde t+lag; devuelve retorno neto y rotación diaria."""
    held = weights.shift(lag).fillna(0.0)
    asset_rets = returns.loc[held.index, weights.columns]
    gross = (held * asset_rets).sum(axis=1)
    turnover = held.diff().abs().sum(axis=1)
    turnover.iloc[0] = held.iloc[0].abs().sum()
    net = gross - cost_bps / 1e4 * turnover
    return pd.DataFrame({"net": net, "turnover": turnover})


def performance(net, turnover):
    """Calcula CAGR, volatilidad, Sharpe, máximo drawdown y rotación anual."""
    years = len(net) / config.TRADING_DAYS
    equity = (1 + net).cumprod()
    std = net.std(ddof=1)
    return {
        "CAGR": float(equity.iloc[-1] ** (1 / years) - 1),
        "volatilidad_anual": float(std * np.sqrt(config.TRADING_DAYS)),
        "sharpe": float(net.mean() / std * np.sqrt(config.TRADING_DAYS)),
        "max_drawdown": float((equity / equity.cummax() - 1).min()),
        "rotacion_anual": float(turnover.sum() / years),
        "retorno_total": float(equity.iloc[-1] - 1),
    }
