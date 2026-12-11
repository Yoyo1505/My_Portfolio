"""Pruebas de datos, optimizador, backtest, bootstrap y guardrails de decisión."""

import numpy as np
import pandas as pd
import pytest

from src import config
from src.backtest import backtest, performance
from src.bootstrap import sharpe_diff_bootstrap
from src.data import synthetic_prices
from src.decision import evaluate, render_markdown
from src.optimize import solve_weights

TICKERS = ["SPY", "QQQ", "IWM", "TLT"]


def test_synthetic_prices_have_expected_columns():
    prices = synthetic_prices(TICKERS, years=2)
    assert len(prices) == 504
    assert {f"close_{t}" for t in TICKERS} <= set(prices.columns)
    assert {f"volume_{t}" for t in TICKERS} <= set(prices.columns)
    assert (prices > 0).all().all()


def test_solver_respects_long_only_cap_and_budget():
    rng = np.random.default_rng(1)
    n = 5
    mu = rng.normal(0.0005, 0.0005, n)
    a = rng.normal(size=(n, n))
    cov = a @ a.T / n * 1e-4 + 1e-6 * np.eye(n)
    w_prev = np.full(n, 0.1)
    w, ok = solve_weights(mu, cov, w_prev, 10.0, 0.3, 10.0, 0.0002)
    assert ok
    assert np.all(w >= -1e-9)
    assert np.all(w <= 0.3 + 1e-9)
    assert w.sum() <= 1 + 1e-9


def test_turnover_penalty_reduces_trading():
    mu = np.array([0.001, 0.0002, 0.0002])
    cov = np.eye(3) * 1e-4
    w_prev = np.array([0.0, 0.3, 0.3])
    w_free, _ = solve_weights(mu, cov, w_prev, 10.0, 0.5, 0.0, 0.0)
    w_pen, _ = solve_weights(mu, cov, w_prev, 10.0, 0.5, 10.0, 0.01)
    assert np.abs(w_pen - w_prev).sum() < np.abs(w_free - w_prev).sum()


def test_backtest_applies_two_day_lag():
    idx = pd.bdate_range("2024-01-01", periods=6)
    returns = pd.DataFrame({"A": [0.0, 0.01, 0.02, 0.03, 0.04, 0.05], "B": 0.0}, index=idx)
    weights = pd.DataFrame({"A": [1.0, 0.0, 0.0, 0.0, 0.0, 0.0], "B": 0.0}, index=idx)
    result = backtest(weights, returns, cost_bps=0.0, lag=2)
    assert result["net"].iloc[2] == pytest.approx(0.02)
    assert result["net"].iloc[1] == pytest.approx(0.0)
    assert result["net"].iloc[3] == pytest.approx(0.0)


def test_costs_reduce_net_return():
    idx = pd.bdate_range("2024-01-01", periods=5)
    returns = pd.DataFrame({"A": 0.01, "B": 0.0}, index=idx)
    weights = pd.DataFrame({"A": 0.5, "B": 0.0}, index=idx)
    free = backtest(weights, returns, cost_bps=0.0, lag=1)["net"]
    costly = backtest(weights, returns, cost_bps=100.0, lag=1)["net"]
    assert (costly <= free + 1e-12).all()
    assert costly.iloc[1] < free.iloc[1]


def test_performance_max_drawdown():
    net = pd.Series([0.1, -0.5, 0.2])
    metrics = performance(net, pd.Series([0.0, 0.0, 0.0]))
    assert metrics["max_drawdown"] == pytest.approx(-0.5)


def test_bootstrap_identical_series_gives_zero_difference():
    rng = np.random.default_rng(3)
    x = rng.normal(0.0005, 0.01, 500)
    res = sharpe_diff_bootstrap(x, x, n_boot=200)
    assert res["diferencia_sharpe"] == pytest.approx(0.0)
    assert res["ic95_bajo"] == pytest.approx(0.0)
    assert res["ic95_alto"] == pytest.approx(0.0)


def _decision_inputs(last_date, drawdown_returns):
    weights_new = pd.Series({"SPY": 0.4, "QQQ": 0.2, "TLT": 0.0})
    weights_prev = pd.Series({"SPY": 0.1, "QQQ": 0.1, "TLT": 0.1})
    net = pd.Series(drawdown_returns, index=pd.bdate_range(end=last_date, periods=len(drawdown_returns)))
    return weights_new, weights_prev, net


def test_guardrail_stale_data_keeps_previous_weights():
    last = pd.Timestamp("2026-01-02")
    new, prev, net = _decision_inputs(last, [0.01, 0.01])
    res = evaluate(new, prev, net, last, pd.Timestamp("2026-03-01"))
    assert res["status"] == "BLOQUEADO_DATOS_OBSOLETOS"
    pd.testing.assert_series_equal(res["proposal"], prev, check_names=False)


def test_guardrail_drawdown_stop_moves_to_cash():
    last = pd.Timestamp("2026-06-01")
    new, prev, net = _decision_inputs(last, [0.0, -0.15, -0.10])
    res = evaluate(new, prev, net, last, last)
    assert res["status"] == "STOP_DRAWDOWN"
    assert res["proposal"].sum() == pytest.approx(0.0)


def test_guardrail_caps_turnover():
    last = pd.Timestamp("2026-06-01")
    new, prev, net = _decision_inputs(last, [0.01, 0.0])
    res = evaluate(new, prev, net, last, last)
    assert res["status"] == "PROPUESTA"
    assert res["turnover_final"] <= config.MAX_TURNOVER + 1e-9


def test_decision_markdown_requires_human_approval():
    last = pd.Timestamp("2026-06-01")
    new, prev, net = _decision_inputs(last, [0.01, 0.0])
    res = evaluate(new, prev, net, last, last)
    text = render_markdown(res, new, prev, "prueba", True, last, last, "resumen")
    assert "REQUIERE APROBACIÓN HUMANA" in text
    assert "SINTÉTICOS" in text
