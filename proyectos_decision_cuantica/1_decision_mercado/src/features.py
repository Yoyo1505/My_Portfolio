"""Rasgos causales (solo usan información hasta el cierre del día t) y panel de entrenamiento."""

import numpy as np
import pandas as pd

PRICE_FEATURES = ["ret1", "ret5", "mom20", "vol20"]
VOLUME_FEATURES = ["relvol", "volz", "pv"]
ALL_FEATURES = PRICE_FEATURES + VOLUME_FEATURES


def split_prices(prices, tickers):
    """Separa cierres y volúmenes en matrices fecha x ticker."""
    close = prices[[f"close_{t}" for t in tickers]].copy()
    close.columns = list(tickers)
    volume = prices[[f"volume_{t}" for t in tickers]].copy()
    volume.columns = list(tickers)
    return close, volume


def compute_features(prices, tickers):
    """Calcula rasgos de precio y volumen con ventanas que terminan en t."""
    close, volume = split_prices(prices, tickers)
    ret1 = np.log(close).diff()
    volume_mean = volume.rolling(20).mean()
    volume_std = volume.rolling(20).std()
    relvol = volume / volume_mean
    return {
        "ret1": ret1,
        "ret5": np.log(close / close.shift(5)),
        "mom20": np.log(close / close.shift(20)),
        "vol20": ret1.rolling(20).std(),
        "relvol": relvol,
        "volz": (volume - volume_mean) / volume_std,
        "pv": ret1 * (relvol - 1.0),
    }


def build_panel(prices, tickers, horizon):
    """Panel largo (fecha, ticker) con rasgos causales y objetivo de retorno futuro a `horizon` días."""
    close, _ = split_prices(prices, tickers)
    feats = compute_features(prices, tickers)
    forward = np.log(close.shift(-horizon) / close)
    n_dates, n_tickers = close.shape
    date_idx = np.repeat(np.arange(n_dates), n_tickers)
    ticker_idx = np.tile(np.arange(n_tickers), n_dates)
    panel = pd.DataFrame(
        {
            "pos": date_idx,
            "date": close.index[date_idx],
            "ticker": np.asarray(list(tickers))[ticker_idx],
        }
    )
    for name in ALL_FEATURES:
        panel[name] = feats[name].to_numpy().reshape(-1)
    panel["y"] = forward.to_numpy().reshape(-1)
    return panel.dropna(subset=ALL_FEATURES).reset_index(drop=True)
