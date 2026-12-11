"""Capa de decisión determinista con guardrails; no usa LLM ni red. Requiere aprobación humana."""

import pandas as pd

from src import config


def current_drawdown(net_returns):
    """Drawdown actual de la curva de capital de la estrategia."""
    equity = (1 + net_returns).cumprod()
    return float(equity.iloc[-1] / equity.cummax().iloc[-1] - 1)


def evaluate(weights_new, weights_prev, net_returns, last_price_date, ref_date):
    """Aplica guardrails (datos obsoletos, stop por drawdown, rotación máxima) a la propuesta."""
    notes = []
    stale_days = (ref_date - last_price_date).days
    drawdown = current_drawdown(net_returns)
    if stale_days > config.STALE_DAYS:
        status = "BLOQUEADO_DATOS_OBSOLETOS"
        proposal = weights_prev.copy()
        notes.append(
            f"Datos obsoletos: último cierre {last_price_date:%Y-%m-%d}, {stale_days} días antes de la fecha de referencia "
            f"(límite {config.STALE_DAYS}). Se mantiene la asignación previa."
        )
    elif drawdown <= config.DD_STOP:
        status = "STOP_DRAWDOWN"
        proposal = pd.Series(0.0, index=weights_new.index)
        notes.append(
            f"Drawdown actual de la estrategia {drawdown:.1%} alcanza el límite de {config.DD_STOP:.0%}. "
            "Propuesta: llevar la cartera a efectivo."
        )
    else:
        status = "PROPUESTA"
        delta = weights_new - weights_prev
        turnover = float(delta.abs().sum())
        if turnover > config.MAX_TURNOVER:
            scale = config.MAX_TURNOVER / turnover
            proposal = weights_prev + delta * scale
            notes.append(
                f"La rotación propuesta ({turnover:.1%}) excede el máximo de {config.MAX_TURNOVER:.0%}; "
                f"el cambio se recorta al {scale:.0%} del movimiento original."
            )
        else:
            proposal = weights_new.copy()
            notes.append(f"Rotación propuesta {turnover:.1%}, dentro del máximo de {config.MAX_TURNOVER:.0%}.")
        notes.append(f"Drawdown actual {drawdown:.1%} (stop en {config.DD_STOP:.0%}): sin activación.")
    proposal = proposal.clip(lower=0.0)
    return {
        "status": status,
        "proposal": proposal,
        "notes": notes,
        "drawdown": drawdown,
        "stale_days": stale_days,
        "turnover_final": float((proposal - weights_prev).abs().sum()),
    }


def render_markdown(result, weights_new, weights_prev, source_label, is_synthetic, last_price_date, ref_date, summary):
    """Genera decision.md en español con la propuesta, guardrails y justificación."""
    proposal = result["proposal"]
    lines = [
        "# Decisión propuesta: REQUIERE APROBACIÓN HUMANA",
        "",
        "Esta salida es una simulación de investigación. No envía órdenes ni es asesoría financiera.",
        "",
    ]
    if is_synthetic:
        lines += ["> **AVISO: los datos son SINTÉTICOS, no precios reales de mercado.**", ""]
    lines += [
        f"- Fuente de datos: {source_label}",
        f"- Último cierre usado: {last_price_date:%Y-%m-%d}",
        f"- Fecha de referencia: {ref_date:%Y-%m-%d}",
        f"- Estado: **{result['status']}**",
        "",
        "## Asignación",
        "",
        "| Activo | Peso previo | Peso modelo | Propuesta final |",
        "|---|---|---|---|",
    ]
    for ticker in proposal.index:
        lines.append(
            f"| {ticker} | {weights_prev[ticker]:.1%} | {weights_new[ticker]:.1%} | {proposal[ticker]:.1%} |"
        )
    cash = 1.0 - proposal.sum()
    lines.append(f"| Efectivo | {1 - weights_prev.sum():.1%} | {1 - weights_new.sum():.1%} | {cash:.1%} |")
    lines += ["", "## Guardrails", ""]
    lines += [f"- {note}" for note in result["notes"]]
    lines += ["", "## Justificación", "", summary, ""]
    lines += [
        "## Advertencias",
        "",
        "- Las pruebas fuera de muestra son de un solo periodo y no garantizan resultados futuros.",
        "- Los costos y el deslizamiento son supuestos fijos; el efectivo no genera rendimiento.",
        "- Una persona debe revisar y aprobar cualquier cambio antes de actuar.",
        "",
    ]
    return "\n".join(lines)
