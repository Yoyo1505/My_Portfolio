import itertools

import numpy as np

from src.qubo import (
    bitstrings,
    brute_force,
    ising_energy,
    make_instance,
    qubo_coefficients,
    qubo_energy,
    simulated_annealing,
    to_ising,
)


def test_qubo_equals_ising_for_all_bitstrings():
    inst = make_instance()
    a, B, c0 = qubo_coefficients(inst)
    n = len(a)
    X = bitstrings(n)
    offset, h, J = to_ising(a, B, c0)
    E = qubo_energy(X, a, B, c0)
    H = ising_energy(1.0 - 2.0 * X, offset, h, J)
    assert E.shape == (2**n,)
    assert np.allclose(E, H, atol=1e-8)


def test_qubo_equals_ising_for_random_small_instance():
    rng = np.random.default_rng(0)
    a = rng.normal(size=6)
    B = np.triu(rng.normal(size=(6, 6)), k=1)
    c0 = 1.3
    offset, h, J = to_ising(a, B, c0)
    X = bitstrings(6)
    assert np.allclose(qubo_energy(X, a, B, c0), ising_energy(1.0 - 2.0 * X, offset, h, J), atol=1e-10)


def test_brute_force_matches_independent_enumeration():
    inst = {
        "fixed": np.array([12.0, 5.0, 9.0, 20.0, 7.0, 3.0, 15.0, 11.0]),
        "overlap": np.triu(np.arange(64.0).reshape(8, 8) % 7, k=1) + np.triu(np.arange(64.0).reshape(8, 8) % 7, k=1).T,
        "k": 3,
        "penalty": 25.0,
    }
    a, B, c0 = qubo_coefficients(inst)
    res = brute_force(a, B, c0, inst["k"])

    best_all, best_feas = np.inf, np.inf
    for bits in itertools.product([0, 1], repeat=8):
        x = np.array(bits, dtype=float)
        e = float(qubo_energy(x, a, B, c0))
        best_all = min(best_all, e)
        if sum(bits) == inst["k"]:
            best_feas = min(best_feas, e)
    assert np.isclose(res["e_min"], best_all)
    assert np.isclose(res["best_feasible_e"], best_feas)
    assert res["best_feasible_x"].sum() == inst["k"]


def test_default_instance_optimum_is_feasible():
    inst = make_instance()
    a, B, c0 = qubo_coefficients(inst)
    res = brute_force(a, B, c0, inst["k"])
    assert np.isclose(res["best_feasible_e"], res["e_min"])
    assert res["best_x"].sum() == inst["k"]


def test_simulated_annealing_reaches_brute_force_optimum():
    inst = make_instance()
    a, B, c0 = qubo_coefficients(inst)
    exact = brute_force(a, B, c0, inst["k"])
    sa = simulated_annealing(a, B, c0, restarts=10, sweeps=400, seed=3)
    assert sa["best_e"] >= exact["e_min"] - 1e-9
    assert np.isclose(sa["best_e"], exact["e_min"])
    assert np.isclose(qubo_energy(sa["best_x"], a, B, c0), sa["best_e"])
