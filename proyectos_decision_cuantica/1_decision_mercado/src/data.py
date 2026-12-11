"""Descarga, caché y respaldo sintético de precios diarios."""

import numpy as np
import pandas as pd
import yfinance as yf

from src import config


def download_prices(tickers, years):
    """Descarga cierre y volumen diarios con yfinance y los alinea en un DataFrame."""
    if hasattr(yf, "set_tz_cache_location"):
        yf.set_tz_cache_location(str(config.DATA_DIR / "yf_tz_cache"))
    end = pd.Timestamp.today().normalize()
    start = end - pd.DateOffset(years=years)
    raw = yf.download(
        list(tickers),
        start=start.strftime("%Y-%m-%d"),
        end=end.strftime("%Y-%m-%d"),
        auto_adjust=True,
        progress=False,
    )
    frame = pd.DataFrame(index=raw.index)
    for ticker in tickers:
        frame[f"close_{ticker}"] = raw["Close"][ticker]
        frame[f"volume_{ticker}"] = raw["Volume"][ticker]
    frame = frame.dropna()
    frame.index.name = "date"
    if len(frame) < 1000:
        raise ValueError(f"Datos insuficientes de yfinance: {len(frame)} filas")
    return frame


def synthetic_prices(tickers, years, seed=config.SEED):
    """Genera precios y volúmenes simulados con régimen de volatilidad (solo para respaldo)."""
    rng = np.random.default_rng(seed)
    n = int(years * 252)
    k = len(tickers)
    dates = pd.bdate_range(end=pd.Timestamp.today().normalize(), periods=n)
    betas = rng.uniform(0.5, 1.5, k)
    idio = rng.uniform(0.006, 0.012, k)
    base_volume = rng.uniform(5e5, 5e6, k)
    regime = np.zeros(n, dtype=int)
    switches = rng.random(n) < 0.02
    for i in range(1, n):
        regime[i] = 1 - regime[i - 1] if switches[i] else regime[i - 1]
    scale = np.where(regime == 1, 2.0, 1.0)
    factor = rng.standard_t(5, n) * 0.008 * scale / np.sqrt(5 / 3)
    eps = rng.standard_normal((n, k)) * idio * scale[:, None]
    rets = 0.0003 + betas * factor[:, None] + eps
    close = 100.0 * np.exp(np.cumsum(rets, axis=0))
    noise = rng.standard_normal((n, k))
    z = np.zeros((n, k))
    for i in range(1, n):
        z[i] = 0.8 * z[i - 1] + 0.3 * noise[i]
    volume = base_volume * np.exp(0.2 * z + 10.0 * np.abs(rets) + 0.4 * regime[:, None])
    frame = pd.DataFrame(index=dates)
    for j, ticker in enumerate(tickers):
        frame[f"close_{ticker}"] = close[:, j]
        frame[f"volume_{ticker}"] = np.round(volume[:, j]).astype(float)
    frame.index.name = "date"
    return frame


def load_prices(refresh=False):
    """Devuelve (precios, fuente); usa la caché data/prices.csv si es real y no se pide refrescar."""
    config.DATA_DIR.mkdir(parents=True, exist_ok=True)
    if config.PRICES_PATH.exists() and config.SOURCE_PATH.exists() and not refresh:
        cached_source = config.SOURCE_PATH.read_text(encoding="utf-8").strip()
        if cached_source == config.SOURCE_REAL:
            frame = pd.read_csv(config.PRICES_PATH, index_col=0, parse_dates=True)
            return frame, config.SOURCE_REAL
    try:
        frame = download_prices(config.TICKERS, config.YEARS)
        source = config.SOURCE_REAL
    except Exception as exc:
        print(f"Descarga fallida ({type(exc).__name__}: {exc}). Se usan datos SINTETICOS.")
        frame = synthetic_prices(config.TICKERS, config.YEARS)
        source = config.SOURCE_SYNTH
    frame.to_csv(config.PRICES_PATH)
    config.SOURCE_PATH.write_text(source, encoding="utf-8")
    return frame, source
