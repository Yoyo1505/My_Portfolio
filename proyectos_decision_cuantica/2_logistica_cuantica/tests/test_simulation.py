import numpy as np

from src.network import build_network, nominal_lead, simulate
from src.optim import baseline_safety_stock


def test_inventory_is_conserved_every_day():
    net = build_network(7)
    res = simulate(net, baseline_safety_stock(net), n_days=200, warmup=20, seed=3)
    assert res["ledger_error"] < 1e-6
    assert abs(res["final_total"] - (res["initial_total"] + res["supplied_total"] - res["served_total"])) < 1e-6


def test_stock_never_negative():
    net = build_network(7)
    res = simulate(net, np.zeros(12), n_days=200, warmup=20, seed=5)
    assert res["min_stock"] >= -1e-9


def test_same_seed_gives_same_result():
    net = build_network(7)
    ss = baseline_safety_stock(net)
    a = simulate(net, ss, n_days=120, warmup=10, seed=9)
    b = simulate(net, ss, n_days=120, warmup=10, seed=9)
    assert a["store_cost"] == b["store_cost"]
    assert np.array_equal(a["stock_total"], b["stock_total"])


def test_nominal_lead_includes_congestion():
    net = build_network(7)
    assert np.all(nominal_lead(net) >= net.lead_free - 1e-12)
    assert np.any(nominal_lead(net) > net.lead_free + 1e-6)
