# Logística cuántica sintética: simulación, optimización no lineal y QUBO/QAOA clásico

Proyecto pequeño y reproducible con **datos sintéticos** (semillas fijas, etiquetados como tales).
La parte C es una **simulación clásica** de QAOA con vector de estado en numpy. **No demuestra ninguna ventaja cuántica.**

## Problema

Tres partes encadenadas:

- **A. Simulación (mundo de la red).** Una red de 3 centros de distribución (CD) y 12 tiendas con demanda Poisson, tiempos de entrega con congestión tipo BPR y un retraso aleatorio, camiones y pérdida de ventas. Se usan 30 réplicas con intervalos de confianza al 95 %.
- **B. Optimización no lineal.** Elegir el stock de seguridad por tienda minimizando un costo aproximado (inventario + faltantes con demanda normal/mezcla), sujeto a un presupuesto por CD. Se compara contra una política base clásica (z = 1.65) evaluando en 40 semillas nuevas (10000–10039) que no se usaron para optimizar.
- **C. Cuántica (simulada).** Apertura de 4 de 12 centros candidatos como QUBO (12 variables binarias), mapeo a Hamiltoniano de Ising, y tres solucionadores: fuerza bruta exacta, recocido simulado y QAOA con p = 1, 2, 3 (estado vectorial en numpy + L-BFGS-B).

## Enfoque

### Parte A: modelo del mundo (`src/network.py`)

Paso diario `t` (365 días, calentamiento de 60 días excluido de costos):

1. Llegan los envíos programados para `t`.
2. Cada CD se reabastece del proveedor hasta `W = 400` unidades (fuente ilimitada, registrada en la bitácora).
3. Demanda `D_i,t ~ Poisson(mu_i)`. Venta `served = min(D, I_i)`, pérdida `lost = D - served` (sin pedidos pendientes).
4. Política base-stock con revisión diaria: `S_i = mu_i (L_i + q) + ss_i`, con `q = 0.2` (retraso esperado) y pedido `q_i = max(0, S_i - (I_i + pipeline_i))`, despachado desde el CD con inventario disponible.
5. Lead time por tienda con congestión BPR sobre el flujo agregado del CD, y retraso Bernoulli:

   `L_i = max(1, round(L0_i * (1 + alpha * rho_w^beta))) + B_i`, con `rho_w = (sum_{j en w} mu_j) / C_w`, `alpha = 0.15`, `beta = 4`, `B_i ~ Bernoulli(0.2)`.

   La capacidad se fija como `C_w = (flujo medio de w) / 1.25`, así que `rho_w = 1.25` a flujo libre.

Costos (por periodo medido):

`C = sum_t [ h_s * sum_i I_i,t + h_w * sum_w I_w,t + sum_i c_i * lost_i,t + c_camion * camiones_t ]`

con `h_s = 0.5`, `h_w = 0.05`, `c_camion = 15`, camiones = `ceil(q / 30)`, y `p_i ~ U(4, 8)` como costo de faltante.

Conservación de inventario (verificada día a día, error máximo `6.8e-13`):

`I_total,t = I_total,t-1 + supply_t - served_t`

### Parte B: optimización no lineal (`src/optim.py`)

Variables: `s_i` (stock de seguridad, 12 variables, `0 <= s_i <= 60`).

Lead time y demanda durante el lead time, con `q = 0.2`:

- `m_i = mu_i (L_i + q)`, `sigma_i^2 = m_i + mu_i^2 q (1 - q)`.
- Mezcla de dos normales (lead `L_i` con prob `1-q`, `L_i+1` con prob `q`): `X_i | d ~ N(mu_i (L_i + d), mu_i (L_i + d))`.
- Pérdida esperada por periodo: `G_i(s) = sum_{d in {0,1}} pi_d * sigma_d * L(z_d)`, con `L(z) = phi(z) - z (1 - Phi(z))`, `z_d = (mu_i (L_i + q) + s_i - mu_i (L_i + d)) / sigma_d`, `pi_0 = 1 - q`, `pi_1 = q`.

Costo aproximado por día:

`F(s) = sum_i [ h_i (s_i + G_i(s)) + p_i G_i(s) ]`

Restricciones: `sum_{i en w} s_i <= 30` para cada CD `w` (SLSQP con restricciones de desigualdad).

`F` es convexa en `s` (cada `G_i` es suma ponderada de `sigma L(z)`, convexa en `s`), así que el multistart (6 inicios) sirve para verificar la convergencia, no para escapar de mínimos locales.

Política base: `s_i = 1.65 * sigma_i`, sin considerar costos ni presupuesto.

Validación: la aproximación se contrasta con el simulador en `results/partB_calibracion_aproximacion.csv`. La optimización no usa ninguna semilla de simulación; la evaluación de Parte B usa las semillas 10000–10039.

### Parte C: QUBO, Ising y QAOA (`src/qubo.py`, `src/qaoa.py`)

**QUBO.** Variables `x_j in {0,1}` (sitio `j` abierto). Con costos fijos `f_j`, traslape de zonas `O_jl = 0.5 * 25 * exp(-d_jl / 25)` y penalización `lambda = 60` por cardinalidad `k = 4`:

`E(x) = sum_j f_j x_j + lambda (sum_j x_j - k)^2 + sum_{j<l} O_jl x_j x_l`

Expandiendo `x_j^2 = x_j` queda `E(x) = c0 + a.x + sum_{j<l} B_jl x_j x_l` con

- `a_j = f_j + lambda (1 - 2k)`
- `B_jl = 2 lambda + O_jl`
- `c0 = lambda k^2`

**Ising.** Con `z_j = 1 - 2 x_j` (x = 0 corresponde a z = +1):

`H(z) = offset + sum_j h_j z_j + sum_{j<l} J_jl z_j z_l`

con `offset = c0 + sum_j a_j / 2 + sum_{j<l} B_jl / 4`, `h_j = -a_j/2 - (1/4) sum_{l != j} B_{jl}`, `J_jl = B_jl / 4`. El test verifica `E(x) = H(1 - 2x)` para las 4096 cadenas.

**QAOA.** Estado `|psi(gamma, beta)> = prod_{p} [ exp(-i beta_p sum_j X_j) exp(-i gamma_p H) ] |+>^{12}`, con funcional de energía

`F(theta) = <psi(theta)| H |psi(theta)> = sum_x |psi_x|^2 H(x)`

minimizado con L-BFGS-B (multistart de 5 inicios, `gamma ~ U(0, pi)`, `beta ~ U(0, pi/2)`). Para estabilidad numérica `H` se normaliza a `[0, 1]`; es una transformación afín, así que el minimizador no cambia.

**Métricas.** Con `E_min` y `E_max` tomados sobre todas las 4096 cadenas:

- Razón de aproximación: `r = (E_max - <H>) / (E_max - E_min)`. Vale 1 en el óptimo y 0 en el peor estado.
- `P(optimo)` exacta = suma de `|psi_x|^2` sobre estados óptimos. Comparada con la uniforme `|O| / 2^n`.
- `P(optimo)` muestreada con 4096 disparos.
- Factibilidad: masa de probabilidad sobre estados con `sum_j x_j = k`.

## Resultados

Todos los valores provienen de la última ejecución de `run.py` (`results/`). Los tiempos son de esta máquina y varían entre ejecuciones.

### Parte A: simulación (30 réplicas, semillas 1–30, 365 días, calentamiento 60)

| política | costo tienda (media ± IC95) | fill rate | unidades perdidas | stock de seguridad total |
|---|---|---|---|---|
| sin stock de seguridad | 44 250.78 ± 378.72 | 0.8506 ± 0.0014 | 6 419.55 ± 71.02 | 0 |
| base z = 1.65 | 27 596.52 ± 139.62 | 0.9771 ± 0.0006 | 982.55 ± 28.08 | 136.75 |

Error máximo de conservación de inventario: `6.8e-13`. Stock mínimo observado: `0`.

### Parte B: optimización vs base (40 semillas nuevas 10000–10039)

Los 6 inicios multistart convergen al mismo valor (`F = 101.077122`, con presupuesto), coherente con la convexidad.

Stock de seguridad optimizado con presupuesto por tienda: `[3.13, 8.69, 9.05, 9.45, 12.25, 9.00, 6.98, 7.45, 5.21, 5.16, 4.58, 9.06]`. Total 90.00; los tres CD tienen carga 30.00 (restricción activa en los tres).

| política | costo aprox. por día | costo tienda en el periodo (sim, media ± IC95) | fill rate | stock total | exceso sobre presupuesto |
|---|---|---|---|---|---|
| base z = 1.65 | 91.68 | 27 410.38 ± 156.61 | 0.9777 ± 0.0007 | 136.75 | 46.75 |
| optimizada con presupuesto | 101.08 | 28 343.94 ± 221.73 | 0.9491 ± 0.0009 | 90.00 | 0.00 |
| optimizada sin presupuesto | 90.87 | 27 075.04 ± 150.91 | 0.9769 ± 0.0006 | 133.97 | 43.97 |

Diferencias pareadas (mismas semillas, `optimizada - base`):

- Con presupuesto: `+933.56 ± 147.21`; mejor que la base en el 3 % de las réplicas. **Peor** que la base.
- Sin presupuesto: `-335.34 ± 37.16`; mejor que la base en el 100 % de las réplicas. Pero **viola el presupuesto** en 43.97 unidades, así que no es una política factible.

Calibración de la aproximación (media por día, sim con semillas 10000–10039):

| política | unidades perdidas aprox. / sim | costo faltante aprox. / sim | costo inventario aprox. / sim |
|---|---|---|---|
| base z = 1.65 | 3.71 / 3.15 | 21.45 / 18.20 | 70.23 / 71.67 |
| optimizada con presupuesto | 9.18 / 7.17 | 51.49 / 40.35 | 49.59 / 52.58 |
| optimizada sin presupuesto | 3.96 / 3.26 | 21.91 / 18.09 | 68.97 / 70.68 |

### Parte C: QUBO de 12 variables, k = 4 (4096 cadenas)

- `max |E_QUBO(x) - H_Ising(1 - 2x)| = 2.3e-12`.
- `E_min = 59.087584` (único óptimo, sitios abiertos 0, 2, 4 y 11; factible). `E_max = 4221.281412`. La mejor solución factible coincide con el mínimo global.

| método | energía esperada | mejor energía | razón de aprox. | P(óptimo) | P(óptimo) uniforme | P(factible) | tiempo (s) | evaluaciones |
|---|---|---|---|---|---|---|---|---|
| fuerza bruta | - | 59.087584 | 1.000000 | 1 | 0.000244 | - | 0.0017 | 4096 |
| recocido simulado (20 reinicios) | - | 59.087584 | 1.000000 | 0.85 (17/20 reinicios) | 0.000244 | - | 1.33 | 144 000 |
| aleatorio uniforme | 576.070353 | 59.087584 | 0.875791 | 0.000244 | 0.000244 | 0.120850 | - | - |
| QAOA p = 1 | 146.518556 | 59.087584 | 0.978994 | 0.001007 | 0.000244 | 0.463634 | 0.139 | 204 |
| QAOA p = 2 | 119.580001 | 59.087584 | 0.985466 | 0.001367 | 0.000244 | 0.578482 | 1.253 | 1035 |
| QAOA p = 3 | 112.634806 | 59.087584 | 0.987135 | 0.001316 | 0.000244 | 0.493154 | 4.913 | 2359 |

Lectura de la tabla:

- Con QAOA, `P(óptimo)` exacta sube de 0.000244 (uniforme) a 0.001007, 0.001367 y 0.001316 para p = 1, 2, 3, es decir, aproximadamente 4.1x, 5.6x y 5.4x el azar. La muestra de 4096 disparos encuentra el óptimo en todos los casos (`mejor muestra = 59.087584`, factible).
- La razón de aproximación mejora con p (0.9790, 0.9855, 0.9871), pero la masa factible es de sólo 0.46–0.58: la mayor parte de la probabilidad sigue en estados infactibles.
- Fuerza bruta (4096 evaluaciones) y recocido simulado son más rápidos que QAOA en este tamaño.

Gráficas en `results/partC_qaoa_convergencia.png` y `results/partC_distribucion_p3.png`.

## Cómo ejecutar

```
pip install -r requirements.txt
python run.py
python -m pytest tests
```

`run.py` escribe en `results/`:

- `partA_resumen_simulacion.csv`, `partA_inventario_tiendas.png`
- `partB_resumen_politicas.csv`, `partB_calibracion_aproximacion.csv`, `partB_diferencia_pareada.csv`, `partB_stock_seguridad_por_tienda.csv`, `partB_comparacion_costos.png`
- `partC_resultados.csv`, `partC_qaoa_convergencia.png`, `partC_distribucion_p3.png`

Tiempo total en la última ejecución: 15.6 s (menos de 5 minutos). Las pruebas (17) tardan unos 2.4 s.

No se usa Qiskit: el estado de QAOA se calcula con numpy, así que no hay dependencia de `pennylane` ni de Qiskit.

## Límites

- **Datos sintéticos.** Demanda, geografía, costos y capacidades son inventados con semillas fijas. Los números no describen ninguna red real.
- **Ventaja cuántica: ninguna.** Es una simulación clásica de QAOA con vector de estado. El costo crece como `2^n` en memoria y tiempo; con 12 qubits la fuerza bruta es más rápida. Un resultado en hardware real tendría ruido y otros errores que aquí no existen.
- **Aproximación de Parte B.** El optimizador no ve el simulador; usa la mezcla normal. Con stock de la política base la aproximación sobreestima las unidades perdidas en ~18 % (3.71 vs 3.15 unidades/día), y con la optimizada con presupuesto también las sobreestima (9.18 vs 7.17). La optimización analítica no garantiza mejora en simulación; la comparación en semillas nuevas es la que decide.
- **Presupuesto inventado.** La conclusión principal depende del límite de 30 unidades por CD, que es un supuesto de este proyecto. La base lo viola (46.75 unidades), así que la comparación factible contra la base favorece a la base. Con el presupuesto relajado, la optimización sí gana por 335 ± 37 por periodo, pero viola el límite.
- **Modelo de congestión simplificado.** La congestión BPR usa el flujo medio agregado por CD (no el inventario en tránsito dinámico) y la capacidad se fija a flujo libre / 1.25. Los camiones se cuentan, pero no hay restricción de capacidad de flota.
- **Ajuste del modelo.** Durante el desarrollo se probaron tres versiones de la aproximación (normal con horizonte L+1, normal con horizonte L, y mezcla de dos normales) y se ajustó también el simulador (orden hasta el nivel con horizonte L, retraso Bernoulli, congestión sobre flujo nominal). La elección se hizo contrastando con las semillas 1–30 (las de Parte A), no con las de evaluación. La evaluación final (semillas 10000–10039) no se usó para ajustar nada.
- **Un solo optimizador de simulación y una sola instancia QUBO.** No hay estadística entre instancias; las diferencias son de una sola red y una sola instancia.
- **QAOA.** Sólo p = 1, 2, 3; L-BFGS-B con diferencias finitas y 5 inicios puede quedar en mínimos locales de `F`. La razón de aproximación depende de `E_max`, que depende de la penalización `lambda = 60` (elegida a mano para que el óptimo sea factible; el test de la instancia lo comprueba).
- **Tiempos.** Dependen de la máquina y no son una medida de rendimiento general.
