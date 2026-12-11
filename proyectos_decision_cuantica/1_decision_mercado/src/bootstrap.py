"""Bootstrap por bloques circular para la diferencia de Sharpe entre dos estrategias."""

import numpy as np

from src import config


def _sharpe_rows(matrix):
    """Sharpe anualizado por fila de una matriz de retornos."""
    return matrix.mean(axis=1) / matrix.std(axis=1, ddof=1) * np.sqrt(config.TRADING_DAYS)


def sharpe_diff_bootstrap(a, b, block=config.BOOT_BLOCK, n_boot=config.BOOT_N, seed=config.SEED):
    """IC 95% y P(diferencia <= 0) para Sharpe(a) - Sharpe(b) con remuestreo por bloques circular."""
    a = np.asarray(a, dtype=float)
    b = np.asarray(b, dtype=float)
    n = len(a)
    rng = np.random.default_rng(seed)
    n_blocks = int(np.ceil(n / block))
    starts = rng.integers(0, n, size=(n_boot, n_blocks))
    idx = (starts[:, :, None] + np.arange(block)[None, None, :]) % n
    idx = idx.reshape(n_boot, -1)[:, :n]
    diff = _sharpe_rows(a[idx]) - _sharpe_rows(b[idx])
    point = (a.mean() / a.std(ddof=1) - b.mean() / b.std(ddof=1)) * np.sqrt(config.TRADING_DAYS)
    return {
        "diferencia_sharpe": float(point),
        "ic95_bajo": float(np.percentile(diff, 2.5)),
        "ic95_alto": float(np.percentile(diff, 97.5)),
        "prob_diferencia_menor_igual_0": float(np.mean(diff <= 0)),
    }
