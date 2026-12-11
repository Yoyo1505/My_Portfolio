"""Problema QUBO sintetico (apertura de k de 12 centros), mapeo a Ising y solucionadores clasicos."""
import math
import time

import numpy as np

N_SITES = 12
K_OPEN = 4
PENALTY = 60.0
OVERLAP_WEIGHT = 0.5
OVERLAP_SCALE = 25.0


def make_instance(seed=5):
    """Instancia sintetica: costos fijos y traslape de zonas de atencion entre sitios candidatos."""
    rng = np.random.default_rng(seed)
    xy = rng.uniform(0.0, 100.0, size=(N_SITES, 2))
    fixed = rng.integers(10, 31, size=N_SITES).astype(float)
    dist = np.linalg.norm(xy[:, None, :] - xy[None, :, :], axis=2)
    overlap = OVERLAP_WEIGHT * OVERLAP_SCALE * np.exp(-dist / OVERLAP_SCALE)
    return {"xy": xy, "fixed": fixed, "overlap": overlap, "k": K_OPEN, "penalty": PENALTY}


def qubo_coefficients(inst):
    """Coeficientes (a, B, c0) de E(x) = c0 + a.x + sum_{j<l} B_jl x_j x_l con penalizacion de cardinalidad."""
    fixed = np.asarray(inst["fixed"], dtype=float)
    k = inst["k"]
    lam = inst["penalty"]
    a = fixed + lam * (1.0 - 2.0 * k)
    B = np.triu(2.0 * lam + np.asarray(inst["overlap"], dtype=float), k=1)
    c0 = lam * k * k
    return a, B, c0


def qubo_energy(x, a, B, c0):
    """Energia QUBO para uno o varios vectores binarios (filas de x)."""
    x = np.asarray(x, dtype=float)
    return c0 + x @ a + np.einsum("...i,ij,...j->...", x, B, x)


def bitstrings(n):
    """Matriz (2^n x n) con todas las cadenas binarias; columna i es el bit i."""
    idx = np.arange(2**n)
    return ((idx[:, None] >> np.arange(n)) & 1).astype(float)


def to_ising(a, B, c0):
    """Convierte QUBO a Ising con z = 1 - 2x: offset, campos h y acoplamientos J (triangular superior)."""
    offset = c0 + a.sum() / 2.0 + B.sum() / 4.0
    h = -a / 2.0 - (B + B.T).sum(axis=1) / 4.0
    J = B / 4.0
    return offset, h, J


def ising_energy(z, offset, h, J):
    """Energia Ising H(z) = offset + sum_i h_i z_i + sum_{i<j} J_ij z_i z_j."""
    z = np.asarray(z, dtype=float)
    return offset + z @ h + np.einsum("...i,ij,...j->...", z, J, z)


def feasible_mask(X, k):
    """Verdadero para las cadenas que abren exactamente k sitios."""
    return X.sum(axis=1) == k


def approx_ratio(energy, e_min, e_max):
    """Razon de aproximacion (Emax - E) / (Emax - Emin); vale 1 en el optimo y 0 en el peor estado."""
    if e_max <= e_min:
        return 1.0
    return float((e_max - energy) / (e_max - e_min))


def brute_force(a, B, c0, k):
    """Evaluacion exacta de todas las cadenas; reporta optimo global, optimo factible y tiempo."""
    n = len(a)
    X = bitstrings(n)
    t0 = time.perf_counter()
    E = qubo_energy(X, a, B, c0)
    feas = feasible_mask(X, k)
    E_feas = np.where(feas, E, np.inf)
    i_feas = int(np.argmin(E_feas))
    runtime = time.perf_counter() - t0
    e_min = float(E.min())
    return {
        "energies": E,
        "e_min": e_min,
        "e_max": float(E.max()),
        "optimal_mask": np.isclose(E, e_min, atol=1e-9),
        "feasible": feas,
        "best_x": X[int(np.argmin(E))],
        "best_feasible_x": X[i_feas],
        "best_feasible_e": float(E_feas[i_feas]),
        "runtime": runtime,
    }


def simulated_annealing(a, B, c0, restarts=20, sweeps=600, seed=3):
    """Recocido simulado con inversion de un bit aleatorio por paso y enfriamiento geometrico."""
    rng = np.random.default_rng(seed)
    n = len(a)
    scale = float(np.abs(a).max() + np.abs(B).max())
    temps = np.geomspace(0.5 * scale, 1e-3 * scale, sweeps)
    best_x = None
    best_e = math.inf
    run_best = []
    evals = 0
    t0 = time.perf_counter()
    for _ in range(restarts):
        x = rng.integers(0, 2, size=n).astype(float)
        e = float(qubo_energy(x, a, B, c0))
        run_x, run_e = x.copy(), e
        for T in temps:
            for i in rng.permutation(n):
                x[i] = 1.0 - x[i]
                e_new = float(qubo_energy(x, a, B, c0))
                evals += 1
                if e_new <= e or rng.random() < math.exp(-(e_new - e) / T):
                    e = e_new
                    if e < run_e:
                        run_e, run_x = e, x.copy()
                else:
                    x[i] = 1.0 - x[i]
        run_best.append(run_e)
        if run_e < best_e:
            best_e, best_x = run_e, run_x
    return {
        "best_x": best_x,
        "best_e": best_e,
        "run_best": np.asarray(run_best),
        "evals": evals,
        "runtime": time.perf_counter() - t0,
    }
