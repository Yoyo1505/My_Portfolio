# Investigación de operaciones + ciencia de datos

Datos **sintéticos** en los dos proyectos.

| Proyecto | Qué hace | Ejecutar |
|---|---|---|
| `proyecto_01_finanzas_climaticas` | Predice retorno y CO2 evitado (gradient boosting) y elige proyectos con un MILP | `python main.py` |
| `proyecto_02_asignacion_capital` | Escenarios Monte Carlo y asignación de capital con MILP y CVaR 95 % | `python main.py` |

Los archivos `01_*.html` y `02_*.html` son demos simplificadas (regla greedy en el navegador), no el optimizador de Python.

Requiere `numpy`, `pandas`, `scipy` y `scikit-learn`.

## Pendientes

- [ ] Reportar métricas fuera de muestra: hoy se predice también sobre las filas de entrenamiento (en el 02, sobre las 12).
- [ ] Proyecto 01: el R² del retorno es 0.18; revisar variables o tamaño de muestra.
- [ ] Hacer que los HTML usen los resultados de `main.py`.
