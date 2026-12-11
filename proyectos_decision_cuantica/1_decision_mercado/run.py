"""Ejecuta el pipeline completo: datos, modelos walk-forward, optimización, backtest, decisión y resultados."""

import argparse
import sys
from datetime import datetime

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from src import config
from src.backtest import backtest, performance
from src.bootstrap import sharpe_diff_bootstrap
from src.data import load_prices
from src.decision import evaluate, render_markdown
from src.features import ALL_FEATURES, PRICE_FEATURES, build_panel, compute_features, split_prices
from src.model import walk_forward_predictions
from src.optimize import optimize_path


def equal_weight(index, tickers):
    """Pesos constantes iguales entre todos los ETFs."""
    return pd.DataFrame(1.0 / len(tickers), index=index, columns=tickers)


def buy_and_hold(index, tickers, ticker):
    """Pesos constantes con 100% en un solo ETF."""
    weights = pd.DataFrame(0.0, index=index, columns=tickers)
    weights[ticker] = 1.0
    return weights


def optimized_strategy(prices, features, tickers, panel):
    """Predicciones walk-forward y pesos optimizados para un conjunto de rasgos."""
    n_dates = len(prices)
    preds = walk_forward_predictions(
        panel, features, n_dates, config.HORIZON, config.INIT_TRAIN, config.RETRAIN_EVERY, config.RIDGE_ALPHA
    )
    returns = np.log(split_prices(prices, tickers)[0]).diff()
    weights, failures = optimize_path(
        preds,
        returns,
        config.COV_WINDOW,
        config.GAMMA,
        config.MAX_WEIGHT,
        config.COST_BPS,
        config.TURNOVER_PENALTY,
        config.HORIZON,
    )
    return weights, failures


def main():
    """Corre todo el pipeline y escribe results/."""
    parser = argparse.ArgumentParser(description="Pipeline de decisión de cartera sobre ETFs")
    parser.add_argument("--refresh", action="store_true", help="Vuelve a descargar datos de yfinance")
    args = parser.parse_args()
    config.RESULTS_DIR.mkdir(parents=True, exist_ok=True)

    prices, source = load_prices(refresh=args.refresh)
    is_synthetic = source == config.SOURCE_SYNTH
    label = config.LABEL_SYNTH if is_synthetic else config.LABEL_REAL
    tickers = config.TICKERS
    print(f"Fuente de datos: {label}. Filas: {len(prices)}, rango {prices.index[0]:%Y-%m-%d} a {prices.index[-1]:%Y-%m-%d}")

    close, _ = split_prices(prices, tickers)
    returns_simple = close.pct_change()
    panel = build_panel(prices, tickers, config.HORIZON)

    w_full, fail_full = optimized_strategy(prices, ALL_FEATURES, tickers, panel)
    w_ablation, fail_abl = optimized_strategy(prices, PRICE_FEATURES, tickers, panel)
    index = w_full.index
    w_ew = equal_weight(index, tickers)
    w_spy = buy_and_hold(index, tickers, config.MARKET)
    print(f"Fallos de solver (se conserva peso previo): modelo {fail_full}, sin volumen {fail_abl}")

    strategies = {
        "Modelo con volumen": w_full,
        "Modelo sin volumen (ablacion)": w_ablation,
        "Pesos iguales": w_ew,
        "Comprar y mantener SPY": w_spy,
    }
    bt = {}
    rows = []
    for name, weights in strategies.items():
        result = backtest(weights, returns_simple, config.COST_BPS, config.EXEC_LAG)
        bt[name] = result
        metrics = performance(result["net"], result["turnover"])
        rows.append({"estrategia": name, "datos": source, **metrics})
    metrics_df = pd.DataFrame(rows)
    metrics_df.to_csv(config.RESULTS_DIR / "metrics.csv", index=False)

    model_net = bt["Modelo con volumen"]["net"]
    boot_rows = []
    for other in ["Modelo sin volumen (ablacion)", "Pesos iguales", "Comprar y mantener SPY"]:
        res = sharpe_diff_bootstrap(model_net.to_numpy(), bt[other]["net"].to_numpy())
        boot_rows.append({"comparacion": f"Modelo con volumen - {other}", **res})
    boot_df = pd.DataFrame(boot_rows)
    boot_df.to_csv(config.RESULTS_DIR / "sharpe_bootstrap.csv", index=False)

    fig, ax = plt.subplots(figsize=(10, 6))
    for name in strategies:
        ax.plot((1 + bt[name]["net"]).cumprod().index, (1 + bt[name]["net"]).cumprod().to_numpy(), label=name)
    title = "Curva de capital fuera de muestra"
    if is_synthetic:
        title += " - DATOS SINTETICOS"
    ax.set_title(title)
    ax.set_ylabel("Capital (base 1)")
    ax.legend()
    ax.grid(alpha=0.3)
    fig.tight_layout()
    fig.savefig(config.RESULTS_DIR / "equity.png", dpi=120)
    plt.close(fig)

    last_w = w_full.iloc[-1]
    prev_w = w_full.iloc[-2]
    result = evaluate(last_w, prev_w, model_net, prices.index[-1], pd.Timestamp(datetime.now().date()))
    best_baseline = max(
        metrics_df.loc[metrics_df["estrategia"] != "Modelo con volumen", "sharpe"]
    )
    model_row = metrics_df[metrics_df["estrategia"] == "Modelo con volumen"].iloc[0]
    beats = model_row["sharpe"] > best_baseline
    vs_all = boot_df.iloc[2]
    significant = vs_all["ic95_bajo"] > 0
    summary = (
        f"El modelo de predicción (regresión ridge walk-forward con rasgos causales de precio y volumen) estima "
        f"retornos a {config.HORIZON} días para cada ETF; el optimizador media-varianza (gamma={config.GAMMA}, "
        f"peso máximo {config.MAX_WEIGHT:.0%}, costo {config.COST_BPS:.0f} pb por rotación) produce la asignación. "
        f"Fuera de muestra, el modelo tuvo Sharpe {model_row['sharpe']:.2f} frente a un mejor Sharpe de referencia de "
        f"{best_baseline:.2f}. "
    )
    if beats and significant:
        summary += "Supera a las referencias y el IC 95% de la diferencia contra SPY excluye cero."
    elif beats:
        summary += "Supera a las referencias en Sharpe puntual, pero el IC 95% de la diferencia contra SPY incluye cero: no es concluyente."
    else:
        summary += "NO supera a las referencias fuera de muestra; la propuesta es solo informativa y no debe tomarse como recomendación."
    decision_md = render_markdown(
        result, last_w, prev_w, label, is_synthetic, prices.index[-1], pd.Timestamp(datetime.now().date()), summary
    )
    (config.RESULTS_DIR / "decision.md").write_text(decision_md, encoding="utf-8")

    print(metrics_df.round(4).to_string(index=False))
    print(boot_df.round(4).to_string(index=False))
    print(f"Estado de la decisión: {result['status']}. Archivos escritos en {config.RESULTS_DIR}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
