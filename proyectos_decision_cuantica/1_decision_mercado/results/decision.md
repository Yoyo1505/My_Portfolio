# Decisión propuesta: REQUIERE APROBACIÓN HUMANA

Esta salida es una simulación de investigación. No envía órdenes ni es asesoría financiera.

- Fuente de datos: yfinance (datos reales de cierre y volumen)
- Último cierre usado: 2026-12-01
- Fecha de referencia: 2026-12-02
- Estado: **PROPUESTA**

## Asignación

| Activo | Peso previo | Peso modelo | Propuesta final |
|---|---|---|---|
| GLD | 9.6% | 9.6% | 9.6% |
| IWM | 0.4% | 0.4% | 0.4% |
| QQQ | 0.0% | 0.0% | 0.0% |
| SPY | 0.0% | 0.0% | 0.0% |
| TLT | 0.0% | 0.0% | 0.0% |
| XLE | 23.2% | 23.2% | 23.2% |
| XLF | 0.0% | 0.0% | 0.0% |
| XLK | 17.3% | 17.3% | 17.3% |
| Efectivo | 49.5% | 49.5% | 49.5% |

## Guardrails

- Rotación propuesta 0.0%, dentro del máximo de 50%.
- Drawdown actual -8.0% (stop en -20%): sin activación.

## Justificación

El modelo de predicción (regresión ridge walk-forward con rasgos causales de precio y volumen) estima retornos a 5 días para cada ETF; el optimizador media-varianza (gamma=10.0, peso máximo 30%, costo 10 pb por rotación) produce la asignación. Fuera de muestra, el modelo tuvo Sharpe 0.51 frente a un mejor Sharpe de referencia de 0.94. NO supera a las referencias fuera de muestra; la propuesta es solo informativa y no debe tomarse como recomendación.

## Advertencias

- Las pruebas fuera de muestra son de un solo periodo y no garantizan resultados futuros.
- Los costos y el deslizamiento son supuestos fijos; el efectivo no genera rendimiento.
- Una persona debe revisar y aprobar cualquier cambio antes de actuar.
