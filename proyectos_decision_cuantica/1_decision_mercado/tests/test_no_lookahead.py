"""Pruebas de causalidad: alterar datos futuros no debe cambiar rasgos ni predicciones pasadas."""

import numpy as np
import pandas as pd

from src.data import synthetic_prices
from src.features import ALL_FEATURES, build_panel, compute_features
from src.model import walk_forward_predictions

TICKERS = ["SPY", "QQQ", "IWM", "TLT", "GLD", "XLF", "XLE", "XLK"]


def perturb_after(prices, cut, seed=0):
    """Multiplica por factores aleatorios todas las filas posteriores a la posición `cut`."""
    rng = np.random.default_rng(seed)
    out = prices.copy()
    later = out.index > out.index[cut]
    cols = list(out.columns)
    out.loc[later, cols] = out.loc[later, cols] * rng.uniform(0.5, 1.5, size=(int(later.sum()), len(cols)))
    return out


def test_features_do_not_use_future_data():
    prices = synthetic_prices(TICKERS, years=3)
    cut = 600
    base = compute_features(prices, TICKERS)
    alt = compute_features(perturb_after(prices, cut), TICKERS)
    for name in ALL_FEATURES:
        np.testing.assert_allclose(
            base[name].iloc[: cut + 1].to_numpy(),
            alt[name].iloc[: cut + 1].to_numpy(),
            equal_nan=True,
            err_msg=name,
        )


def test_walk_forward_predictions_do_not_use_future_data():
    prices = synthetic_prices(TICKERS, years=4)
    cut = 900
    results = []
    for data in (prices, perturb_after(prices, cut)):
        panel = build_panel(data, TICKERS, horizon=5)
        results.append(
            walk_forward_predictions(
                panel,
                ALL_FEATURES,
                n_dates=len(data),
                horizon=5,
                init_train=252,
                retrain_every=63,
                alpha=10.0,
            )
        )
    past_index = results[0].index[results[0].index <= prices.index[cut]]
    assert len(past_index) > 0
    pd.testing.assert_frame_equal(results[0].loc[past_index], results[1].loc[past_index])
