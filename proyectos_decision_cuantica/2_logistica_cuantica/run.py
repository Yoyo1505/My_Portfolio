"""Ejecuta las tres partes con datos sinteticos y escribe CSV y PNG en results/."""
import time
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from src.network import N_STORES, build_network, mean_ci, nominal_lead, simulate
from src.optim import (
    BUDGET_PER_WAREHOUSE,
    baseline_safety_stock,
    budget_excess,
    expected_shortage_units,
    optimize_safety_stock,
    surrogate_cost,
)
from src.qaoa import distribution_metrics, run_qaoa
from src.qubo import (
    approx_ratio,
    bitstrings,
    brute_force,
    feasible_mask,
    ising_energy,
    make_instance,
    qubo_coefficients,
    qubo_energy,
    simulated_annealing,
    to_ising,
)

ROOT = Path(__file__).resolve().parent
RESULTS = ROOT / "results"
SEEDS_A = list(range(1, 31))
SEEDS_B = list(range(10000, 10040))
N_DAYS = 365
WARMUP = 60
QAOA_DEPTHS = (1, 2, 3)


def part_a(net):
    """Simulacion: dos politicas con 30 replicas y IC 95 por ciento."""
    policies = {
        "sin_stock_seguridad": np.zeros(N_STORES),
        "base_z165": baseline_safety_stock(net),
    }
    runs_by = {}
    rows = []
    for name, ss in policies.items():
        runs = [simulate(net, ss, n_days=N_DAYS, warmup=WARMUP, seed=s) for s in SEEDS_A]
        runs_by[name] = runs
        sc_m, sc_h = mean_ci([r["store_cost"] for r in runs])
        tc_m, tc_h = mean_ci([r["total_cost"] for r in runs])
        fr_m, fr_h = mean_ci([r["fill_rate"] for r in runs])
        lu_m, lu_h = mean_ci([r["lost_units"] for r in runs])
        rows.append(
            {
                "politica": name,
                "replicas": len(runs),
                "costo_tienda_media": sc_m,
                "costo_tienda_ic95": sc_h,
                "costo_total_media": tc_m,
                "costo_total_ic95": tc_h,
                "fill_rate_media": fr_m,
                "fill_rate_ic95": fr_h,
                "unidades_perdidas_media": lu_m,
                "unidades_perdidas_ic95": lu_h,
                "camiones_media": float(np.mean([r["trucks"] for r in runs])),
                "ss_total": float(np.sum(ss)),
            }
        )
    df = pd.DataFrame(rows)
    df.to_csv(RESULTS / "partA_resumen_simulacion.csv", index=False, float_format="%.4f")
    max_ledger = max(r["ledger_error"] for runs in runs_by.values() for r in runs)
    min_stock = min(r["min_stock"] for runs in runs_by.values() for r in runs)
    fig, ax = plt.subplots(figsize=(8, 4.5))
    for name, runs in runs_by.items():
        ax.plot(np.arange(N_DAYS), np.mean([r["store_onhand"] for r in runs], axis=0), label=name)
    ax.axvline(WARMUP, ls="--", color="grey", label="fin de calentamiento")
    ax.set_xlabel("dia")
    ax.set_ylabel("inventario medio en tiendas (unidades)")
    ax.set_title("Parte A (sintetico): inventario medio en tiendas, 30 replicas")
    ax.legend()
    fig.tight_layout()
    fig.savefig(RESULTS / "partA_inventario_tiendas.png", dpi=120)
    plt.close(fig)
    return df, max_ledger, min_stock


def part_b(net):
    """Optimizacion SLSQP sobre aproximacion analitica; evaluacion en semillas nuevas con simulacion."""
    opt = optimize_safety_stock(net, n_starts=6, seed=11, use_budget=True)
    opt_free = optimize_safety_stock(net, n_starts=6, seed=11, use_budget=False)
    base_ss = baseline_safety_stock(net)
    policies = {
        "base_z165": base_ss,
        "optimizada_con_presupuesto": opt["ss"],
        "optimizada_sin_presupuesto": opt_free["ss"],
    }
    runs = {
        name: [simulate(net, ss, n_days=N_DAYS, warmup=WARMUP, seed=s) for s in SEEDS_B]
        for name, ss in policies.items()
    }
    rows = []
    for name, ss in policies.items():
        sc_m, sc_h = mean_ci([r["store_cost"] for r in runs[name]])
        fr_m, fr_h = mean_ci([r["fill_rate"] for r in runs[name]])
        rows.append(
            {
                "politica": name,
                "costo_aprox_por_dia": surrogate_cost(ss, net),
                "costo_tienda_sim_periodo_media": sc_m,
                "costo_tienda_sim_ic95": sc_h,
                "fill_rate_media": fr_m,
                "fill_rate_ic95": fr_h,
                "ss_total": float(np.sum(ss)),
                "exceso_presupuesto_total": float(budget_excess(ss, net).sum()),
            }
        )
    df = pd.DataFrame(rows)
    df.to_csv(RESULTS / "partB_resumen_politicas.csv", index=False, float_format="%.4f")
    calib = []
    for name, ss in policies.items():
        G = expected_shortage_units(ss, net)
        sim_units = np.mean([r["lost_units"] for r in runs[name]]) / (N_DAYS - WARMUP)
        sim_short = np.mean([r["shortage"] for r in runs[name]]) / (N_DAYS - WARMUP)
        sim_hold = np.mean([r["holding"] for r in runs[name]]) / (N_DAYS - WARMUP)
        calib.append(
            {
                "politica": name,
                "unidades_perdidas_dia_aprox": float(G.sum()),
                "unidades_perdidas_dia_sim": float(sim_units),
                "costo_faltante_dia_aprox": float(np.sum(net.shortage_cost * G)),
                "costo_faltante_dia_sim": float(sim_short),
                "costo_inventario_dia_aprox": float(np.sum(net.store_holding * (ss + G))),
                "costo_inventario_dia_sim": float(sim_hold),
            }
        )
    pd.DataFrame(calib).to_csv(RESULTS / "partB_calibracion_aproximacion.csv", index=False, float_format="%.4f")
    pair_rows = []
    for name in ("optimizada_con_presupuesto", "optimizada_sin_presupuesto"):
        diff = np.array(
            [o["store_cost"] - b["store_cost"] for o, b in zip(runs[name], runs["base_z165"])]
        )
        d_m, d_h = mean_ci(diff)
        pair_rows.append(
            {
                "comparacion": f"{name} menos base_z165",
                "diferencia_media": d_m,
                "ic95_semiancho": d_h,
                "replicas_pareadas": len(diff),
                "fraccion_replicas_mejor": float(np.mean(diff < 0)),
            }
        )
    pd.DataFrame(pair_rows).to_csv(RESULTS / "partB_diferencia_pareada.csv", index=False, float_format="%.4f")
    per_store = pd.DataFrame(
        {
            "tienda": np.arange(N_STORES),
            "cd_asignado": net.assigned,
            "demanda_media_diaria": net.mu,
            "lead_time_nominal": nominal_lead(net),
            "ss_base_z165": base_ss,
            "ss_optimizada_con_presupuesto": opt["ss"],
            "ss_optimizada_sin_presupuesto": opt_free["ss"],
        }
    )
    per_store.to_csv(RESULTS / "partB_stock_seguridad_por_tienda.csv", index=False, float_format="%.4f")
    fig, ax = plt.subplots(figsize=(8, 4.5))
    x = np.arange(len(policies))
    ax.bar(
        x,
        df["costo_tienda_sim_periodo_media"],
        yerr=df["costo_tienda_sim_ic95"],
        capsize=6,
        color=["#8c8c8c", "#1f77b4", "#ff7f0e"],
    )
    ax.set_xticks(x, list(policies), fontsize=8)
    ax.set_ylabel("costo de tienda en el periodo (sim, 40 semillas nuevas)")
    ax.set_title("Parte B (sintetico): politica base vs optimizadas")
    fig.tight_layout()
    fig.savefig(RESULTS / "partB_comparacion_costos.png", dpi=120)
    plt.close(fig)
    return opt, opt_free, df, pair_rows


def part_c():
    """QUBO, Ising, fuerza bruta, recocido simulado y QAOA p=1,2,3 con estado vectorial."""
    inst = make_instance(seed=5)
    a, B, c0 = qubo_coefficients(inst)
    k = inst["k"]
    n = len(a)
    X = bitstrings(n)
    offset, h, J = to_ising(a, B, c0)
    E_qubo = qubo_energy(X, a, B, c0)
    E_ising = ising_energy(1.0 - 2.0 * X, offset, h, J)
    ising_max_diff = float(np.max(np.abs(E_qubo - E_ising)))
    feas = feasible_mask(X, k)

    bf = brute_force(a, B, c0, k)
    e_min, e_max = bf["e_min"], bf["e_max"]
    n_opt = int(bf["optimal_mask"].sum())
    rows = [
        {
            "metodo": "fuerza_bruta",
            "profundidad": "-",
            "energia_esperada": np.nan,
            "energia_mejor": e_min,
            "razon_aprox": 1.0,
            "p_optimo": 1.0,
            "p_optimo_muestreo": np.nan,
            "p_optimo_uniforme": n_opt / 2**n,
            "p_factible": np.nan,
            "mejor_muestra_factible": bool(bf["best_x"].sum() == k),
            "tiempo_s": bf["runtime"],
            "evaluaciones": 2**n,
        }
    ]

    sa = simulated_annealing(a, B, c0, restarts=20, sweeps=600, seed=3)
    rows.append(
        {
            "metodo": "recocido_simulado",
            "profundidad": "-",
            "energia_esperada": np.nan,
            "energia_mejor": sa["best_e"],
            "razon_aprox": approx_ratio(sa["best_e"], e_min, e_max),
            "p_optimo": float(np.mean(sa["run_best"] <= e_min + 1e-9)),
            "p_optimo_muestreo": np.nan,
            "p_optimo_uniforme": n_opt / 2**n,
            "p_factible": np.nan,
            "mejor_muestra_factible": bool(sa["best_x"].sum() == k),
            "tiempo_s": sa["runtime"],
            "evaluaciones": sa["evals"],
        }
    )

    uni = distribution_metrics(np.full(2**n, 1.0 / 2**n), E_qubo, feas, seed=0)
    rows.append(
        {
            "metodo": "aleatorio_uniforme",
            "profundidad": "-",
            "energia_esperada": uni["expected_energy"],
            "energia_mejor": uni["best_sample_energy"],
            "razon_aprox": uni["approx_ratio"],
            "p_optimo": uni["p_opt"],
            "p_optimo_muestreo": uni["p_opt_shots"],
            "p_optimo_uniforme": uni["p_opt_uniform"],
            "p_factible": uni["p_feasible"],
            "mejor_muestra_factible": uni["best_sample_feasible"],
            "tiempo_s": np.nan,
            "evaluaciones": 0,
        }
    )

    qaoa_out = {}
    for p in QAOA_DEPTHS:
        res = run_qaoa(E_qubo, depth=p, seed=21, restarts=5, maxiter=200)
        m = distribution_metrics(res["probs"], E_qubo, feas, seed=p, shots=4096)
        qaoa_out[p] = {"res": res, "m": m}
        rows.append(
            {
                "metodo": "qaoa_statevector",
                "profundidad": p,
                "energia_esperada": m["expected_energy"],
                "energia_mejor": m["best_sample_energy"],
                "razon_aprox": m["approx_ratio"],
                "p_optimo": m["p_opt"],
                "p_optimo_muestreo": m["p_opt_shots"],
                "p_optimo_uniforme": m["p_opt_uniform"],
                "p_factible": m["p_feasible"],
                "mejor_muestra_factible": m["best_sample_feasible"],
                "tiempo_s": res["runtime"],
                "evaluaciones": res["nfev"],
            }
        )

    df = pd.DataFrame(rows)
    df.to_csv(RESULTS / "partC_resultados.csv", index=False, float_format="%.6f")

    qdf = df[df["metodo"] == "qaoa_statevector"]
    fig, axes = plt.subplots(1, 2, figsize=(10, 4.2))
    axes[0].plot(qdf["profundidad"].astype(int), qdf["razon_aprox"], marker="o", label="QAOA")
    axes[0].axhline(1.0, color="green", ls="--", label="optimo (fuerza bruta)")
    axes[0].set_xlabel("profundidad p")
    axes[0].set_ylabel("razon de aproximacion")
    axes[0].set_xticks(list(QAOA_DEPTHS))
    axes[0].legend()
    axes[1].bar(qdf["profundidad"].astype(str), qdf["p_optimo"], label="QAOA (exacta)")
    axes[1].axhline(n_opt / 2**n, color="red", ls="--", label="aleatorio uniforme")
    axes[1].set_xlabel("profundidad p")
    axes[1].set_ylabel("probabilidad de muestrear el optimo")
    axes[1].legend()
    fig.suptitle("Parte C (sintetico, simulacion clasica de QAOA, 12 qubits)")
    fig.tight_layout()
    fig.savefig(RESULTS / "partC_qaoa_convergencia.png", dpi=120)
    plt.close(fig)

    probs = qaoa_out[QAOA_DEPTHS[-1]]["res"]["probs"]
    top = np.argsort(probs)[::-1][:15]
    colors = []
    labels = []
    for idx in top:
        bits = "".join(str(int(b)) for b in X[idx])
        labels.append(bits)
        if bf["optimal_mask"][idx]:
            colors.append("#2ca02c")
        elif feas[idx]:
            colors.append("#1f77b4")
        else:
            colors.append("#d62728")
    fig, ax = plt.subplots(figsize=(10, 4.2))
    ax.bar(range(len(top)), probs[top], color=colors)
    ax.set_xticks(range(len(top)), labels, rotation=75, fontsize=7)
    ax.set_ylabel("probabilidad")
    ax.set_title(f"QAOA p={QAOA_DEPTHS[-1]}: 15 estados mas probables (verde=optimo, azul=factible, rojo=infactible)")
    fig.tight_layout()
    fig.savefig(RESULTS / f"partC_distribucion_p{QAOA_DEPTHS[-1]}.png", dpi=120)
    plt.close(fig)

    return {
        "ising_max_diff": ising_max_diff,
        "e_min": e_min,
        "e_max": e_max,
        "n_opt": n_opt,
        "best_feasible_e": bf["best_feasible_e"],
        "best_x": bf["best_x"],
        "df": df,
    }


def main():
    """Punto de entrada: ejecuta las partes A, B y C."""
    RESULTS.mkdir(exist_ok=True)
    t0 = time.perf_counter()
    net = build_network(7)

    dfA, max_ledger, min_stock = part_a(net)
    print("== Parte A: simulacion (30 replicas, semillas 1-30, 365 dias, calentamiento 60) ==")
    print(dfA.to_string(index=False))
    print(f"error maximo de bitacora de inventario: {max_ledger:.3e}; minimo stock observado: {min_stock:.6f}")

    opt, opt_free, dfB, pairs = part_b(net)
    print("== Parte B: SLSQP vs politica base (40 semillas nuevas 10000-10039) ==")
    print("inicios multistart con presupuesto (costo aprox, factible, exito):")
    for s in opt["starts"]:
        print(f"  {s['fun']:.6f} {s['feasible']} {s['success']}")
    print("stock de seguridad optimizado con presupuesto:", np.round(opt["ss"], 4).tolist())
    print("carga por CD con presupuesto:", np.round(opt["warehouse_load"], 4).tolist(), "presupuesto:", BUDGET_PER_WAREHOUSE)
    print("restricciones activas por CD:", opt["active_budget"].tolist())
    print("stock de seguridad optimizado sin presupuesto:", np.round(opt_free["ss"], 4).tolist())
    print(dfB.to_string(index=False))
    for row in pairs:
        print(f"diferencia pareada {row['comparacion']}: {row['diferencia_media']:.4f} +/- {row['ic95_semiancho']:.4f}"
              f" (mejor en {row['fraccion_replicas_mejor']:.2f} de replicas)")
    print(pd.read_csv(RESULTS / "partB_calibracion_aproximacion.csv").to_string(index=False))

    c = part_c()
    print("== Parte C: QUBO 12 variables, k=4 ==")
    print(f"max |QUBO - Ising| sobre 4096 cadenas: {c['ising_max_diff']:.3e}")
    print(f"E_min={c['e_min']:.6f} E_max={c['e_max']:.6f} optimos={c['n_opt']} "
          f"mejor factible={c['best_feasible_e']:.6f} x*={c['best_x'].astype(int).tolist()}")
    print(c["df"].to_string(index=False))
    print(f"tiempo total: {time.perf_counter() - t0:.2f} s")


if __name__ == "__main__":
    main()
