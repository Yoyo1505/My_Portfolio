# Decisión con IA y optimización cuántica

| Carpeta | Tema | Datos |
|---|---|---|
| `1_decision_mercado` | Precio de cierre y volumen de 8 ETFs, validación hacia adelante, optimización de cartera y capa de decisión por reglas | Reales (yfinance) |
| `2_logistica_cuantica` | Simulación logística, optimización no lineal de inventario de seguridad, QUBO/Ising y QAOA | Sintéticos |

## Cómo ejecutar

En cada carpeta:

```
python run.py
python -m pytest
```

## Resultados en una línea

- Mercado: el modelo con volumen no supera a pesos iguales ni a comprar y mantener SPY (Sharpe 0.51 contra 0.94 y 0.85).
- Logística: la política optimizada respeta el presupuesto pero cuesta más en simulación que la regla simple, que no lo respeta. Sin presupuesto, la optimizada mejora a la regla simple.
- Cuántica: QAOA se simula en una computadora clásica y no muestra ventaja cuántica.

## Siguientes pasos

1. Mercado: probar otros horizontes y periodos definidos antes de mirar resultados, y comparar a igual nivel de riesgo.
2. Logística: comparar contra una regla simple escalada para respetar el mismo presupuesto.
3. Cuántica: repetir en varias instancias, implementar el circuito en Qiskit y comparar contra el vector de estado en NumPy.
