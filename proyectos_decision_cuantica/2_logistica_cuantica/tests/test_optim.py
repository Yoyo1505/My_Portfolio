import numpy as np

from src.network import N_STORES, build_network
from src.optim import (
    BUDGET_PER_WAREHOUSE,
    SS_MAX,
    assignment_matrix,
    budget_excess,
    optimize_safety_stock,
    surrogate_cost,
)


def test_optimum_is_feasible_and_beats_random_feasible_points():
    net = build_network(7)
    res = optimize_safety_stock(net, n_starts=3, seed=11)
    ss = res["ss"]
    assert np.all(ss >= -1e-9) and np.all(ss <= SS_MAX + 1e-9)
    assert np.all(budget_excess(ss, net) <= 1e-6)
    rng = np.random.default_rng(123)
    a = assignment_matrix(net)
    best_random = np.inf
    for _ in range(200):
        cand = rng.uniform(0.0, SS_MAX, size=N_STORES)
        load = a @ cand
        factor = np.minimum(1.0, BUDGET_PER_WAREHOUSE / np.maximum(load, 1e-12))
        cand = cand * factor[net.assigned]
        assert np.all(budget_excess(cand, net) <= 1e-6)
        best_random = min(best_random, surrogate_cost(cand, net))
    assert res["fun"] <= best_random + 1e-6


def test_surrogate_is_nonnegative_and_finite():
    net = build_network(7)
    for value in (0.0, 5.0, 40.0):
        assert np.isfinite(surrogate_cost(np.full(N_STORES, value), net))
        assert surrogate_cost(np.full(N_STORES, value), net) >= 0.0
