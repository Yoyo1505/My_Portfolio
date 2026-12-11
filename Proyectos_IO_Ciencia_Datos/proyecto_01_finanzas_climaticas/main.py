"""
Proyecto 01: Optimización de Portafolios de Finanzas Climáticas y Redes Eléctricas
Combina Ciencia de Datos (scikit-learn) + Investigación de Operaciones (MILP con HiGHS/SciPy).
"""

import json
from pathlib import Path
import numpy as np
import pandas as pd
from sklearn.ensemble import GradientBoostingRegressor
from sklearn.model_selection import train_test_split
from sklearn.metrics import r2_score
from scipy.optimize import milp, LinearConstraint, Bounds


def generar_datos_proyectos(n_proyectos: int = 30, seed: int = 42) -> pd.DataFrame:
    """Genera un portafolio realista de proyectos climáticos y de red eléctrica."""
    rng = np.random.default_rng(seed)
    tipos = ["Solar", "Eolica", "Baterias_BESS", "Modernizacion_Red", "Bono_Verde"]
    regiones = ["Norte", "Centro", "Sur", "Costera"]

    data = []
    for i in range(n_proyectos):
        tipo = rng.choice(tipos, p=[0.25, 0.20, 0.20, 0.20, 0.15])
        region = rng.choice(regiones)
        capex_musd = np.round(rng.uniform(5.0, 45.0), 2)
        capacidad_mw = np.round(capex_musd * rng.uniform(0.8, 1.6), 2)
        irradiancia = np.round(rng.uniform(3.5, 6.8), 2)
        congestion_red = np.round(rng.uniform(0.1, 0.95), 2)
        riesgo_climatico = np.round(rng.uniform(0.05, 0.45), 2)

        # Relaciones subyacentes para que el modelo de ML aprenda patrones reales
        factor_tipo = {
            "Solar": 1.15,
            "Eolica": 1.25,
            "Baterias_BESS": 1.35,
            "Modernizacion_Red": 1.10,
            "Bono_Verde": 0.95,
        }[tipo]

        co2_evitado_kt = np.round(
            capacidad_mw * factor_tipo * (1.0 + 0.3 * congestion_red) * rng.uniform(0.9, 1.1),
            2,
        )
        retorno_anual_pct = np.round(
            6.5
            + 3.5 * factor_tipo
            + 2.0 * congestion_red
            - 5.0 * riesgo_climatico
            + rng.normal(0, 0.6),
            2,
        )

        data.append(
            {
                "id_proyecto": f"CLIM-{i+1:02d}",
                "tipo": tipo,
                "region": region,
                "capex_musd": capex_musd,
                "capacidad_mw": capacidad_mw,
                "irradiancia": irradiancia,
                "congestion_red": congestion_red,
                "riesgo_climatico": riesgo_climatico,
                "co2_evitado_kt": co2_evitado_kt,
                "retorno_anual_pct": retorno_anual_pct,
            }
        )
    return pd.DataFrame(data)


def entrenar_modelos_ml(df: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    """Entrena modelos de ML para predecir retorno esperado y reducción de CO2."""
    features = pd.get_dummies(
        df[["tipo", "region", "capex_musd", "capacidad_mw", "irradiancia", "congestion_red", "riesgo_climatico"]],
        drop_first=False,
    )

    X_train, X_test, y_ret_train, y_ret_test = train_test_split(
        features, df["retorno_anual_pct"], test_size=0.25, random_state=42
    )
    _, _, y_co2_train, y_co2_test = train_test_split(
        features, df["co2_evitado_kt"], test_size=0.25, random_state=42
    )

    modelo_ret = GradientBoostingRegressor(n_estimators=120, max_depth=3, random_state=42)
    modelo_ret.fit(X_train, y_ret_train)
    r2_ret = r2_score(y_ret_test, modelo_ret.predict(X_test))

    modelo_co2 = GradientBoostingRegressor(n_estimators=120, max_depth=3, random_state=42)
    modelo_co2.fit(X_train, y_co2_train)
    r2_co2 = r2_score(y_co2_test, modelo_co2.predict(X_test))

    df_out = df.copy()
    df_out["pred_retorno_pct"] = np.round(modelo_ret.predict(features), 2)
    df_out["pred_co2_kt"] = np.round(modelo_co2.predict(features), 2)

    metricas = {"r2_retorno": round(float(r2_ret), 3), "r2_co2": round(float(r2_co2), 3)}
    return df_out, metricas


def optimizar_portafolio_milp(
    df: pd.DataFrame,
    presupuesto_musd: float = 220.0,
    meta_co2_kt: float = 380.0,
    peso_co2: float = 0.08,
    penalizacion_riesgo: float = 12.0,
) -> pd.DataFrame:
    """Resuelve el problema MILP de selección de proyectos climáticos."""
    n = len(df)
    # Función objetivo (scipy.optimize.milp minimiza, por eso negamos la utilidad)
    retorno_musd = df["capex_musd"].values * (df["pred_retorno_pct"].values / 100.0)
    utilidad = retorno_musd + peso_co2 * df["pred_co2_kt"].values - penalizacion_riesgo * df["riesgo_climatico"].values
    c = -utilidad

    constraints = []
    # 1. Restricción de presupuesto: sum(capex_i * x_i) <= presupuesto_musd
    constraints.append(LinearConstraint(df["capex_musd"].values, -np.inf, presupuesto_musd))

    # 2. Meta de descarbonización: sum(co2_i * x_i) >= meta_co2_kt
    constraints.append(LinearConstraint(df["pred_co2_kt"].values, meta_co2_kt, np.inf))

    # 3. Diversificación tecnológica: al menos 2 proyectos de Baterias_BESS o Modernizacion_Red
    mask_grid = df["tipo"].isin(["Baterias_BESS", "Modernizacion_Red"]).astype(float).values
    constraints.append(LinearConstraint(mask_grid, 2.0, np.inf))

    # 4. Límite por región: máximo 45% del presupuesto en una sola región
    for reg in df["region"].unique():
        mask_reg = (df["region"] == reg).astype(float).values * df["capex_musd"].values
        constraints.append(LinearConstraint(mask_reg, -np.inf, 0.45 * presupuesto_musd))

    integrality = np.ones(n)  # Variables binarias x_i in {0, 1}
    bounds = Bounds(lb=0, ub=1)

    res = milp(c=c, integrality=integrality, bounds=bounds, constraints=constraints)
    if not res.success:
        raise RuntimeError(f"Optimización MILP falló: {res.message}")

    df_res = df.copy()
    df_res["seleccionado"] = np.round(res.x).astype(int)
    return df_res


def main() -> None:
    out_dir = Path(__file__).resolve().parent
    df = generar_datos_proyectos(n_proyectos=30, seed=42)
    df_ml, metricas_ml = entrenar_modelos_ml(df)
    df_opt = optimizar_portafolio_milp(df_ml, presupuesto_musd=220.0, meta_co2_kt=380.0)

    seleccionados = df_opt[df_opt["seleccionado"] == 1].copy()
    capex_total = round(float(seleccionados["capex_musd"].sum()), 2)
    co2_total = round(float(seleccionados["pred_co2_kt"].sum()), 2)
    retorno_ponderado = round(
        float((seleccionados["capex_musd"] * seleccionados["pred_retorno_pct"]).sum() / capex_total), 2
    )
    riesgo_promedio = round(float(seleccionados["riesgo_climatico"].mean()), 3)

    resumen = {
        "proyectos_evaluados": len(df_opt),
        "proyectos_seleccionados": int(len(seleccionados)),
        "capex_asignado_musd": capex_total,
        "presupuesto_disponible_musd": 220.0,
        "co2_evitado_total_kt": co2_total,
        "retorno_esperado_ponderado_pct": retorno_ponderado,
        "riesgo_climatico_promedio": riesgo_promedio,
        "metricas_ml": metricas_ml,
    }

    df_opt.to_csv(out_dir / "resultados_finanzas_climaticas.csv", index=False)
    with open(out_dir / "resumen_portafolio_climatico.json", "w", encoding="utf-8") as f:
        json.dump(resumen, f, indent=2, ensure_ascii=False)

    print("=== PROYECTO 01: FINANZAS CLIMÁTICAS (ML + MILP) ===")
    print(json.dumps(resumen, indent=2, ensure_ascii=False))
    print("\nProyectos seleccionados:")
    print(
        seleccionados[["id_proyecto", "tipo", "region", "capex_musd", "pred_retorno_pct", "pred_co2_kt", "riesgo_climatico"]]
        .to_string(index=False)
    )


if __name__ == "__main__":
    main()
