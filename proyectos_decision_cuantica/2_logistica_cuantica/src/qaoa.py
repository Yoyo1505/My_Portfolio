"""QAOA con vector de estado en numpy: minimiza <psi|H|psi> con L-BFGS-B. Simulacion clasica."""
import time

import numpy as np
from scipy.optimize import minimize


def apply_mixer(psi, beta, n):
    """Aplica exp(-i beta sum_i X_i) qubit por qubit sobre el vector de estado."""
    c, s = np.cos(beta), np.sin(beta)
    out = psi
    for i in range(n):
        v = out.reshape(2 ** (n - i - 1), 2, 2**i)
        a0 = v[:, 0, :]
        a1 = v[:, 1, :]
        new = np.empty_like(v)
        new[:, 0, :] = c * a0 - 1j * s * a1
        new[:, 1, :] = -1j * s * a0 + c * a1
        out = new.reshape(-1)
    return out


def qaoa_state(params, diag, n):
    """Estado |psi(gamma, beta)> de QAOA de profundidad p = len(params)/2 sobre H diagonal."""
    p = len(params) // 2
    gammas, betas = params[:p], params[p:]
    psi = np.full(2**n, 1.0 / np.sqrt(2**n), dtype=complex)
    for g, b in zip(gammas, betas):
        psi = psi * np.exp(-1j * g * diag)
        psi = apply_mixer(psi, b, n)
    return psi


def expectation(params, diag, n):
    """Funcional de energia F(theta) = sum_x |psi_x|^2 H(x)."""
    probs = np.abs(qaoa_state(params, diag, n)) ** 2
    return float(probs @ diag)


def run_qaoa(energies, depth, seed=21, restarts=5, maxiter=200):
    """Optimiza F(theta) con multistart; H se normaliza a [0, 1] (transformacion afin, mismo minimizador)."""
    n = int(round(np.log2(len(energies))))
    e_min, e_max = float(energies.min()), float(energies.max())
    scale = (e_max - e_min) if e_max > e_min else 1.0
    diag = (energies - e_min) / scale
    rng = np.random.default_rng(seed)
    best = None
    nfev = 0
    t0 = time.perf_counter()
    for _ in range(restarts):
        x0 = np.concatenate([rng.uniform(0.0, np.pi, depth), rng.uniform(0.0, np.pi / 2, depth)])
        res = minimize(expectation, x0, args=(diag, n), method="L-BFGS-B", options={"maxiter": maxiter})
        nfev += int(res.nfev)
        if best is None or res.fun < best.fun:
            best = res
    runtime = time.perf_counter() - t0
    psi = qaoa_state(best.x, diag, n)
    return {
        "params": best.x,
        "probs": np.abs(psi) ** 2,
        "expectation": e_min + float(best.fun) * scale,
        "nfev": nfev,
        "runtime": runtime,
    }


def distribution_metrics(probs, energies, feasible, seed=0, shots=4096):
    """Metricas de una distribucion sobre bitstrings: razon de aproximacion, P(optimo), factibilidad y muestreo."""
    e_min, e_max = float(energies.min()), float(energies.max())
    opt = np.isclose(energies, e_min, atol=1e-9)
    expected = float(probs @ energies)
    rng = np.random.default_rng(seed)
    samples = rng.choice(len(probs), size=shots, p=probs / probs.sum())
    best_sample = int(samples[np.argmin(energies[samples])])
    return {
        "expected_energy": expected,
        "approx_ratio": (e_max - expected) / (e_max - e_min),
        "p_opt": float(probs[opt].sum()),
        "p_opt_uniform": float(opt.sum() / len(energies)),
        "p_opt_shots": float(opt[samples].mean()),
        "p_feasible": float(probs[feasible].sum()),
        "best_sample": best_sample,
        "best_sample_energy": float(energies[best_sample]),
        "best_sample_feasible": bool(feasible[best_sample]),
        "top_index": int(np.argmax(probs)),
    }
