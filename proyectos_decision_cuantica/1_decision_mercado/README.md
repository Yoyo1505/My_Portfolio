# Inteligencia de decisiones sobre ETFs (investigación y simulación)

Proyecto en Python que usa cierres y volúmenes diarios de 8 ETFs de EE. UU. para proponer una asignación de cartera y comparar su desempeño fuera de muestra contra referencias simples. **No envía órdenes, no usa API keys y no es asesoría financiera.**

## Problema

Queremos saber si las señales causales de precio y volumen permiten asignar pesos entre ETFs líquidos (SPY, QQQ, IWM, TLT, GLD, XLF, XLE, XLK) con mejor relación riesgo-rendimiento que alternativas simples, después de costos de transacción y sin mirar el futuro. La pregunta incluye también si el volumen aporta información por encima del precio.

## Enfoque

1. **Datos** (`src/data.py`): cierre y volumen diarios con yfinance, unos 8 años, en caché `data/prices.csv`. Si la descarga falla, se usan datos sintéticos y todas las salidas lo indican con la etiqueta `SINTETICO`. yfinance guarda su caché de zona horaria en `data/yf_tz_cache/`, dentro del proyecto.
2. **Rasgos causales** (`src/features.py`): cada valor en la fecha t usa solo información hasta el cierre de t. Rasgos de precio: retorno de 1 día, retorno de 5 días, momentum de 20 días y volatilidad de 20 días. Rasgos de volumen: volumen relativo (volumen / media móvil de 20 días), z-score del volumen y la interacción precio-volumen (retorno × (volumen relativo − 1)).
3. **Modelo** (`src/model.py`): regresión ridge (estandarizada, alpha = 10) que predice el retorno logarítmico a 5 días. Validación walk-forward con ventana expandible, reentrenamiento cada 63 días y brecha igual al horizonte (5 días): el entrenamiento solo usa objetivos cuyo cierre futuro ocurre antes del inicio del bloque de prueba. No hay partición aleatoria.
4. **Optimización** (`src/optimize.py`): media-varianza con `scipy.optimize` (SLSQP). Restricciones: solo posiciones largas, peso máximo 30% por ETF, suma de pesos ≤ 1 (el resto es efectivo). Penaliza costos de 10 pb por unidad rotada más una penalización de rotación de 0.0002. Covarianza con los últimos 60 días de retornos.
5. **Ejecución con rezago** (`src/backtest.py`): la decisión del cierre de t se ejecuta en el cierre de t+1 y gana el retorno desde ahí, es decir, un rezago total de 2 días.
6. **Referencias y ablación**: pesos iguales (rebalanceados diariamente con el mismo costo), comprar y mantener SPY, y el mismo modelo sin rasgos de volumen.
7. **Estadística** (`src/bootstrap.py`): bootstrap por bloques circular (bloques de 21 días, 2000 remuestreos, semilla 42) sobre la diferencia de Sharpe de los retornos netos pareados.
8. **Capa de decisión** (`src/decision.py`): reglas deterministas, sin LLM ni red. Guardrails: datos obsoletos (más de 5 días antes de la fecha de referencia, mantiene la asignación previa), stop por drawdown (−20% desde el máximo de la estrategia, lleva la cartera a efectivo), y rotación máxima de 50% por decisión (recorta el cambio). El resultado se escribe en `results/decision.md` como propuesta que **requiere aprobación humana**.

Los hiperparámetros se fijaron antes de ver resultados fuera de muestra y no se ajustaron con base en ellos.

## Resultados

Datos: **reales** (yfinance, 2009 filas del 2018-12-03 al 2026-12-01). Periodo fuera de muestra: decisiones desde el 2020-12-03 hasta el 2026-12-01 (1505 días de decisión).

Métricas (`results/metrics.csv`, netas de costos):

| Estrategia | CAGR | Volatilidad anual | Sharpe | Máx. drawdown | Rotación anual | Retorno total |
|---|---|---|---|---|---|---|
| Modelo con volumen | 4.35% | 9.15% | 0.511 | −14.67% | 2.70 | 28.97% |
| Modelo sin volumen (ablación) | 7.55% | 9.51% | 0.813 | −14.90% | 0.49 | 54.48% |
| Pesos iguales | 13.24% | 14.38% | 0.936 | −19.46% | 0.17 | 110.09% |
| Comprar y mantener SPY | 13.80% | 16.78% | 0.854 | −24.50% | 0.17 | 116.44% |

Diferencia de Sharpe del modelo con volumen menos cada referencia (`results/sharpe_bootstrap.csv`, IC 95% por bootstrap por bloques):

| Comparación | Diferencia | IC 95% | P(diferencia ≤ 0) |
|---|---|---|---|
| vs. modelo sin volumen | −0.302 | [−0.693, 0.081] | 0.928 |
| vs. pesos iguales | −0.425 | [−0.881, 0.022] | 0.969 |
| vs. comprar y mantener SPY | −0.343 | [−0.932, 0.229] | 0.874 |

**Conclusión honesta:** en este periodo, el modelo con volumen **no supera** a ninguna referencia. Tiene el Sharpe más bajo y el peor costo por rotación (2.70 de rotación anual frente a 0.17 de pesos iguales). El modelo sin volumen tampoco supera a los pesos iguales ni a SPY. Por tanto, en esta muestra no hay evidencia de que el volumen agregue valor. La propuesta actual (`results/decision.md`) está marcada como "NO supera a las referencias" y es solo informativa. Tampoco es concluyente que el modelo sea malo en general: es un solo periodo y un solo conjunto de hiperparámetros.

Última propuesta del modelo (cierre 2026-12-01, estado PROPUESTA, sin rotación respecto a la asignación previa): GLD 9.6%, IWM 0.4%, XLE 23.2%, XLK 17.3%, efectivo 49.5%. El efectivo alto refleja que la penalización de costos y rotación hace que el optimizador invierta poco.

## Cómo ejecutar

Requisitos: Python 3.13 con las dependencias de `requirements.txt`.

```powershell
cd proyectos_decision_cuantica\1_decision_mercado
pip install -r requirements.txt
python run.py            # usa la caché data/prices.csv si es real
python run.py --refresh  # vuelve a descargar desde yfinance
python -m pytest         # pruebas
```

Salidas en `results/`: `metrics.csv`, `sharpe_bootstrap.csv`, `equity.png` y `decision.md`.

## Límites

- **Un solo periodo fuera de muestra** (2020-12 a 2026-12) y 8 ETFs. Los resultados no generalizan sin más pruebas, y no se hizo validación en varios regímenes.
- **Costos simplificados**: costo lineal fijo de 10 pb por rotación, sin deslizamiento, impuestos, tasas de préstamo ni diferencias bid-ask. El efectivo no genera rendimiento.
- **Ejecución al cierre**: se usan cierres, no precios de apertura. El rezago de 2 días es un supuesto.
- **Modelo lineal simple** (ridge) con hiperparámetros fijos. No se exploró otra familia de modelos.
- **Covarianza muestral** de 60 días, sin encogimiento; puede ser inestable.
- **Comparación desigual**: los pesos del modelo dejan mucho efectivo, mientras que las referencias están totalmente invertidas. Esto penaliza al modelo en rendimiento absoluto, aunque los pesos iguales también tienen mayor volatilidad.
- **Bootstrap** por bloques asume dependencia de corto plazo fija (bloques de 21 días); es una aproximación.
- **Guardrails simples**: el stop por drawdown mira solo la estrategia propia y no tiene reentrada automática.
- **Capa de decisión**: determinista y sin LLM; el texto justificativo es una plantilla con números, no un análisis de mercado.
- No se usó ninguna API key ni archivo `.env`. Ninguna parte del proyecto envía órdenes.
