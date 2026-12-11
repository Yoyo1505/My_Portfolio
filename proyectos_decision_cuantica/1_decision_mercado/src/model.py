"""Modelo de predicción con validación walk-forward (ventana expandible y brecha igual al horizonte)."""

import pandas as pd
from sklearn.linear_model import Ridge
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler


def walk_forward_predictions(panel, features, n_dates, horizon, init_train, retrain_every, alpha):
    """Devuelve predicciones fuera de muestra (fecha x ticker) del retorno futuro a `horizon` días."""
    chunks = []
    for start in range(init_train, n_dates, retrain_every):
        stop = min(start + retrain_every, n_dates)
        train = panel[(panel["pos"] <= start - 1 - horizon) & panel["y"].notna()]
        test = panel[(panel["pos"] >= start) & (panel["pos"] < stop)]
        if train.empty or test.empty:
            continue
        model = make_pipeline(StandardScaler(), Ridge(alpha=alpha))
        model.fit(train[features].to_numpy(), train["y"].to_numpy())
        chunk = test[["date", "ticker"]].copy()
        chunk["pred"] = model.predict(test[features].to_numpy())
        chunks.append(chunk)
    stacked = pd.concat(chunks, ignore_index=True)
    return stacked.pivot(index="date", columns="ticker", values="pred").sort_index()
