"""Optimizacion no lineal de stock de seguridad por tienda con SLSQP y multistart."""
import numpy as np
from scipy.optimize import minimize
from scipy.stats import norm

from src.network import LEAD_DELAY_PROB, N_STORES, N_WAREHOUSES, nominal_lead

BUDGET_PER_WAREHOUSE = 30.0
SS_MAX = 60.0
BASELINE_Z = 1.65


def exposure_moments(net):
    """Media y varianza de la demanda durante el lead time con retraso aleatorio (Bernoulli q)."""
    q = LEAD_DELAY_PROB
    mean = net.mu * (nominal_lead(net) + q)
    var = mean + net.mu**2 * q * (1.0 - q)
    return mean, var


def expected_shortage_units(ss, net):
    """G_i = E[(X_i - S_i)^+] con X_i mezcla de dos normales (lead L o L+1) y S_i = mu_i (L_i + q) + ss_i."""
    q = LEAD_DELAY_PROB
    L = nominal_lead(net)
    S = net.mu * (L + q) + np.asarray(ss, dtype=float)
    G = np.zeros(len(L))
    for prob, d in ((1.0 - q, 0.0), (q, 1.0)):
        m = net.mu * (L + d)
        sigma = np.sqrt(m)
        z = (S - m) / sigma
        G = G + prob * sigma * (norm.pdf(z) - z * norm.sf(z))
    return G


def surrogate_cost(ss, net):
    """Costo diario aproximado: sum_i h_i (ss_i + G_i) + p_i G_i."""
    loss = expected_shortage_units(ss, net)
    return float(np.sum(net.store_holding * (np.asarray(ss, dtype=float) + loss) + net.shortage_cost * loss))


def baseline_safety_stock(net, z=BASELINE_Z):
    """Politica simple: ss = z * sigma de la demanda en el lead time, sin considerar costos ni presupuesto."""
    return z * np.sqrt(exposure_moments(net)[1])


def assignment_matrix(net):
    """Matriz (CD x tienda) que suma el stock de seguridad asignado a cada CD."""
    a = np.zeros((N_WAREHOUSES, N_STORES))
    a[net.assigned, np.arange(N_STORES)] = 1.0
    return a


def budget_excess(ss, net):
    """Exceso sobre el presupuesto de stock de seguridad por CD (cero si es factible)."""
    return np.maximum(0.0, assignment_matrix(net) @ np.asarray(ss, dtype=float) - BUDGET_PER_WAREHOUSE)


def optimize_safety_stock(net, n_starts=6, seed=11, use_budget=True):
    """Minimiza el costo aproximado con SLSQP desde varios puntos iniciales; devuelve el mejor factible."""
    rng = np.random.default_rng(seed)
    a = assignment_matrix(net)
    if use_budget:
        constraints = [{"type": "ineq", "fun": lambda s: BUDGET_PER_WAREHOUSE - a @ s, "jac": lambda s: -a}]
    else:
        constraints = []
    bounds = [(0.0, SS_MAX)] * N_STORES
    best = None
    starts = []
    for _ in range(n_starts):
        x0 = rng.uniform(0.0, 10.0, size=N_STORES)
        res = minimize(
            surrogate_cost,
            x0,
            args=(net,),
            method="SLSQP",
            bounds=bounds,
            constraints=constraints,
            options={"maxiter": 500, "ftol": 1e-10},
        )
        feasible = bool(np.all(a @ res.x <= BUDGET_PER_WAREHOUSE + 1e-6)) or not use_budget
        starts.append({"fun": float(res.fun), "feasible": feasible, "success": bool(res.success)})
        if feasible and (best is None or res.fun < best.fun):
            best = res
    if best is None:
        raise RuntimeError("Ningun inicio produjo una solucion factible")
    ss = np.clip(best.x, 0.0, SS_MAX)
    return {
        "ss": ss,
        "fun": surrogate_cost(ss, net),
        "starts": starts,
        "active_budget": (a @ ss) >= BUDGET_PER_WAREHOUSE - 1e-4 if use_budget else np.zeros(N_WAREHOUSES, dtype=bool),
        "warehouse_load": a @ ss,
    }
