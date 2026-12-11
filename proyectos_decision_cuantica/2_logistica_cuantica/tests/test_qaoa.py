import numpy as np

from src.qaoa import distribution_metrics, expectation, qaoa_state, run_qaoa
from src.qubo import bitstrings, feasible_mask, ising_energy, make_instance, qubo_coefficients, qubo_energy, to_ising


def _small_energies():
    rng = np.random.default_rng(1)
    a = rng.normal(size=6)
    B = np.triu(rng.normal(size=(6, 6)), k=1)
    return qubo_energy(bitstrings(6), a, B, 0.0)


def test_state_is_normalized():
    E = _small_energies()
    diag = (E - E.min()) / (E.max() - E.min())
    psi = qaoa_state(np.array([0.7, 1.1, 0.3, 0.9]), diag, 6)
    assert np.isclose(np.linalg.norm(psi), 1.0)


def test_expectation_within_spectrum():
    E = _small_energies()
    diag = (E - E.min()) / (E.max() - E.min())
    rng = np.random.default_rng(2)
    for _ in range(5):
        f = expectation(rng.uniform(0, 3, size=4), diag, 6)
        assert -1e-9 <= f <= 1.0 + 1e-9


def test_zero_angles_give_uniform_expectation():
    E = _small_energies()
    diag = (E - E.min()) / (E.max() - E.min())
    assert np.isclose(expectation(np.zeros(2), diag, 6), diag.mean())


def test_qaoa_p1_beats_uniform_on_small_instance():
    E = _small_energies()
    res = run_qaoa(E, depth=1, seed=4, restarts=5, maxiter=200)
    assert res["expectation"] <= E.mean() + 1e-9


def test_metrics_for_uniform_distribution():
    inst = make_instance()
    a, B, c0 = qubo_coefficients(inst)
    X = bitstrings(12)
    E = qubo_energy(X, a, B, c0)
    feas = feasible_mask(X, inst["k"])
    probs = np.full(len(E), 1.0 / len(E))
    m = distribution_metrics(probs, E, feas, seed=0, shots=2000)
    assert np.isclose(m["p_opt"], m["p_opt_uniform"])
    assert np.isclose(m["p_feasible"], feas.mean())
    assert np.isclose(m["approx_ratio"], (E.max() - E.mean()) / (E.max() - E.min()))


def test_energy_diagonal_from_ising_matches_qubo():
    inst = make_instance()
    a, B, c0 = qubo_coefficients(inst)
    offset, h, J = to_ising(a, B, c0)
    X = bitstrings(12)
    assert np.allclose(ising_energy(1.0 - 2.0 * X, offset, h, J), qubo_energy(X, a, B, c0), atol=1e-8)
