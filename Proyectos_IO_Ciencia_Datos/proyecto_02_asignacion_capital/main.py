"""
Proyecto 02: Motor de Asignación Dinámica de Capital Bajo Incertidumbre
Combina Ciencia de Datos (ML + Simulación Monte Carlo) + Investigación de Operaciones (Optimización Estocástica con CVaR).
"""

import json
from pathlib import Path
import numpy as np
import pandas as pd
from sklearn.ensemble import GradientBoostingRegressor
from scipy.optimize import milp, LinearConstraint, Bounds


def generar_iniciativas_capital(n_iniciativas: int = 12, seed: int = 101) -> pd.DataFrame:
    """Genera un portafolio de iniciativas de capital (CAPEX, M&A, I+D, Expansión)."""
    rng = np.random.default_rng(seed)
    categorias = ["Expansion_Comercial", "Automatizacion_IA", "I_D_Producto", "Infraestructura", "M_A"]

    rows = []
    for i in range(n_iniciativas):
        cat = rng.choice(categorias)
        cap_min = np.round(rng.uniform(2.0, 6.0), 2)
        cap_max = np.round(cap_min + rng.uniform(6.0, 18.0), 2)
        roi_base = np.round(rng.uniform(0.11, 0.26), 3)
        beta_pib = np.round(rng.uniform(0.4, 1.8), 2)
        sens_tasa = np.round(rng.uniform(-1.5, -0.3), 2)
        ebitda_mult = np.round(rng.uniform(0.18, 0.35), 2)

        rows.append(
            {
                "id_iniciativa": f"CAP-{i+1:02d}",
                "categoria": cat,
                "capital_min_musd": cap_min,
                "capital_max_musd": cap_max,
                "roi_base": roi_base,
                "beta_pib": beta_pib,
                "sensibilidad_tasa": sens_tasa,
                "ebitda_por_dolar": ebitda_mult,
            }
        )
    return pd.DataFrame(rows)


def estimar_roi_y_escenarios(df: pd.DataFrame, n_escenarios: int = 300, seed: int = 101) -> tuple[np.ndarray, np.ndarray, dict]:
    """
    Capa de Ciencia de Datos:
    1. Ajusta un modelo ML sobre características de iniciativas para suavizar/estimar ROI base.
    2. Simula escenarios macroeconómicos correlacionados (crecimiento PIB y tasa de interés).
    """
    rng = np.random.default_rng(seed)
    X = pd.get_dummies(df[["categoria", "capital_min_musd", "capital_max_musd", "beta_pib", "sensibilidad_tasa"]])
    modelo_roi = GradientBoostingRegressor(n_estimators=80, max_depth=3, random_state=seed)
    modelo_roi.fit(X, df["roi_base"])
    roi_pred = modelo_roi.predict(X)

    # Simulación Monte Carlo de choques macro: [delta_pib, delta_tasa]
    cov = np.array([[0.0004, -0.00015], [-0.00015, 0.000225]])
    choques = rng.multivariate_normal(mean=[0.0, 0.005], cov=cov, size=n_escenarios)
    delta_pib = choques[:, 0][:, None]
    delta_tasa = choques[:, 1][:, None]

    # Matriz de retornos (n_escenarios x n_iniciativas)
    retornos_esc = (
        roi_pred[None, :]
        + delta_pib * df["beta_pib"].values[None, :]
        + delta_tasa * df["sensibilidad_tasa"].values[None, :]
        + rng.normal(0, 0.025, size=(n_escenarios, len(df)))
    )

    stats_macro = {
        "n_escenarios": n_escenarios,
        "roi_promedio_esperado_pct": round(float(retornos_esc.mean() * 100), 2),
        "peor_escenario_roi_pct": round(float(retornos_esc.min() * 100), 2),
    }
    return retornos_esc, roi_pred, stats_macro


def optimizar_asignacion_cvar(
    df: pd.DataFrame,
    retornos_esc: np.ndarray,
    capital_disponible: float = 85.0,
    alpha: float = 0.95,
    lambda_cvar: float = 0.35,
) -> pd.DataFrame:
    """
    Capa de Investigación de Operaciones:
    Optimización Estocástica MILP con control de riesgo de cola (CVaR_95).
    Variables:
      - x_i (continuas): capital asignado a iniciativa i
      - y_i (binarias): 1 si la iniciativa i se activa, 0 si no
      - eta (continua): Valor en Riesgo (VaR)
      - z_s (continuas >= 0): exceso de pérdida en escenario s sobre eta
    """
    n = len(df)
    S = retornos_esc.shape[0]

    # Orden de variables: [x (n), y (n), eta (1), z (S)]
    total_vars = 2 * n + 1 + S
    retorno_medio = retornos_esc.mean(axis=0)

    # Minimizar: -(retorno_esperado) + lambda_cvar * (eta + (1/((1-alpha)*S)) * sum(z_s))
    c = np.zeros(total_vars)
    c[:n] = -retorno_medio
    c[2 * n] = lambda_cvar
    c[2 * n + 1 :] = lambda_cvar / ((1.0 - alpha) * S)

    constraints = []

    # 1. Presupuesto total: sum(x_i) <= capital_disponible
    row_budget = np.zeros(total_vars)
    row_budget[:n] = 1.0
    constraints.append(LinearConstraint(row_budget, -np.inf, capital_disponible))

    # 2. Límites min/max si se activa: x_i - cap_min_i * y_i >= 0  y  x_i - cap_max_i * y_i <= 0
    for i in range(n):
        row_min = np.zeros(total_vars)
        row_min[i] = 1.0
        row_min[n + i] = -df.loc[i, "capital_min_musd"]
        constraints.append(LinearConstraint(row_min, 0.0, np.inf))

        row_max = np.zeros(total_vars)
        row_max[i] = 1.0
        row_max[n + i] = -df.loc[i, "capital_max_musd"]
        constraints.append(LinearConstraint(row_max, -np.inf, 0.0))

    # 3. Definición de CVaR: pérdida_s = -sum(r_{s,i} * x_i); z_s >= pérdida_s - eta  =>  sum(r_{s,i}*x_i) + eta + z_s >= 0
    A_cvar = np.zeros((S, total_vars))
    A_cvar[:, :n] = retornos_esc
    A_cvar[:, 2 * n] = 1.0
    A_cvar[:, 2 * n + 1 :] = np.eye(S)
    constraints.append(LinearConstraint(A_cvar, 0.0, np.inf))

    integrality = np.zeros(total_vars)
    integrality[n : 2 * n] = 1  # Solo y_i son binarias

    lb = np.zeros(total_vars)
    lb[2 * n] = -np.inf  # eta es libre
    ub = np.full(total_vars, np.inf)
    ub[n : 2 * n] = 1.0

    res = milp(c=c, integrality=integrality, bounds=Bounds(lb, ub), constraints=constraints)
    if not res.success:
        raise RuntimeError(f"Optimización Estocástica falló: {res.message}")

    df_out = df.copy()
    df_out["activa"] = np.round(res.x[n : 2 * n]).astype(int)
    df_out["capital_asignado_musd"] = np.round(res.x[:n], 2)
    df_out["retorno_esperado_musd"] = np.round(df_out["capital_asignado_musd"] * retorno_medio, 2)
    return df_out


def main() -> None:
    out_dir = Path(__file__).resolve().parent
    df = generar_iniciativas_capital(n_iniciativas=12, seed=101)
    retornos_esc, _, stats_macro = estimar_roi_y_escenarios(df, n_escenarios=300, seed=101)
    df_opt = optimizar_asignacion_cvar(df, retornos_esc, capital_disponible=85.0)

    activas = df_opt[df_opt["activa"] == 1].copy()
    cap_total = round(float(activas["capital_asignado_musd"].sum()), 2)
    ret_total = round(float(activas["retorno_esperado_musd"].sum()), 2)
    roic_pct = round((ret_total / cap_total) * 100, 2) if cap_total > 0 else 0.0

    resumen = {
        "iniciativas_evaluadas": len(df_opt),
        "iniciativas_activas": int(len(activas)),
        "capital_asignado_musd": cap_total,
        "capital_disponible_musd": 85.0,
        "retorno_esperado_total_musd": ret_total,
        "roic_portafolio_pct": roic_pct,
        "simulacion_macro": stats_macro,
    }

    df_opt.to_csv(out_dir / "resultados_asignacion_capital.csv", index=False)
    with open(out_dir / "resumen_asignacion_capital.json", "w", encoding="utf-8") as f:
        json.dump(resumen, f, indent=2, ensure_ascii=False)

    print("=== PROYECTO 02: ASIGNACIÓN DINÁMICA DE CAPITAL (ML + CVaR) ===")
    print(json.dumps(resumen, indent=2, ensure_ascii=False))
    print("\nAsignación óptima:")
    print(
        activas[["id_iniciativa", "categoria", "capital_min_musd", "capital_max_musd", "capital_asignado_musd", "retorno_esperado_musd"]]
        .to_string(index=False)
    )


if __name__ == "__main__":
    main()
