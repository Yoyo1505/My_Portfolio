"""Modelo del mundo de una red de distribucion sintetica con demanda estocastica (datos ficticios)."""
import math
from dataclasses import dataclass

import numpy as np
from scipy import stats

N_WAREHOUSES = 3
N_STORES = 12
WAREHOUSE_XY = np.array([[20.0, 25.0], [70.0, 80.0], [85.0, 20.0]])
SPEED_UNITS_PER_DAY = 25.0
ALPHA = 0.15
BETA = 4.0
LOAD_RATIO_FREE_FLOW = 1.25
LEAD_DELAY_PROB = 0.2
TRUCK_CAPACITY = 30.0
TRUCK_COST = 15.0
WAREHOUSE_TARGET = 400.0
WAREHOUSE_HOLDING = 0.05
STORE_HOLDING = 0.5


@dataclass(frozen=True)
class Network:
    """Parametros fijos de la red: demanda media, rutas, costos y capacidad de transito."""

    store_xy: np.ndarray
    mu: np.ndarray
    assigned: np.ndarray
    lead_free: np.ndarray
    shortage_cost: np.ndarray
    store_holding: np.ndarray
    warehouse_holding: np.ndarray
    capacity: np.ndarray
    warehouse_xy: np.ndarray


def build_network(seed=7):
    """Genera una red sintetica de 3 CDs y 12 tiendas con semilla fija."""
    rng = np.random.default_rng(seed)
    store_xy = rng.uniform(0.0, 100.0, size=(N_STORES, 2))
    mu = rng.uniform(6.0, 20.0, size=N_STORES)
    dist = np.linalg.norm(store_xy[:, None, :] - WAREHOUSE_XY[None, :, :], axis=2)
    assigned = dist.argmin(axis=1)
    nearest = dist[np.arange(N_STORES), assigned]
    lead_free = np.maximum(1, np.ceil(nearest / SPEED_UNITS_PER_DAY)).astype(int)
    shortage_cost = rng.uniform(4.0, 8.0, size=N_STORES)
    throughput = np.zeros(N_WAREHOUSES)
    np.add.at(throughput, assigned, mu)
    capacity = throughput / LOAD_RATIO_FREE_FLOW
    return Network(
        store_xy=store_xy,
        mu=mu,
        assigned=assigned,
        lead_free=lead_free,
        shortage_cost=shortage_cost,
        store_holding=np.full(N_STORES, STORE_HOLDING),
        warehouse_holding=np.full(N_WAREHOUSES, WAREHOUSE_HOLDING),
        capacity=capacity,
        warehouse_xy=WAREHOUSE_XY.copy(),
    )


def congestion_factor(load_ratio):
    """Factor BPR 1 + alpha * (carga/capacidad)^beta sobre el tiempo de viaje."""
    return 1.0 + ALPHA * np.power(load_ratio, BETA)


def nominal_lead(net):
    """Lead time entero por tienda: tiempo libre por factor BPR con el flujo medio (demanda agregada) del CD."""
    throughput = np.zeros(N_WAREHOUSES)
    np.add.at(throughput, net.assigned, net.mu)
    ratio = throughput / net.capacity
    return np.maximum(1.0, np.round(net.lead_free * congestion_factor(ratio[net.assigned])))


def simulate(net, safety_stock, n_days=365, warmup=60, seed=0):
    """Simula la red dia a dia con politica base-stock y perdida de ventas; devuelve costos y bitacora."""
    rng = np.random.default_rng(seed)
    ss = np.asarray(safety_stock, dtype=float)
    lead = nominal_lead(net).astype(int)
    target = net.mu * (lead + LEAD_DELAY_PROB) + ss
    on_store = target.copy()
    on_wh = np.full(N_WAREHOUSES, WAREHOUSE_TARGET)
    initial_total = float(on_store.sum() + on_wh.sum())
    shipments = []
    total_prev = initial_total
    supplied_all = 0.0
    served_all = 0.0
    ledger_error = 0.0
    min_stock = np.inf
    stock_total = np.zeros(n_days)
    store_onhand = np.zeros(n_days)
    holding = shortage = transport = wh_holding = 0.0
    demand_post = served_post = lost_post = 0.0
    trucks_post = 0
    for t in range(n_days):
        arrivals = [s for s in shipments if s[0] == t]
        shipments = [s for s in shipments if s[0] != t]
        for _, store, _, qty in arrivals:
            on_store[store] += qty
        pipe_store = np.zeros(N_STORES)
        for _, store, _, qty in shipments:
            pipe_store[store] += qty
        supply = np.maximum(0.0, WAREHOUSE_TARGET - on_wh)
        on_wh += supply
        supplied_all += float(supply.sum())
        demand = rng.poisson(net.mu)
        served = np.minimum(demand, on_store)
        lost = demand - served
        on_store -= served
        served_all += float(served.sum())
        order = np.maximum(0.0, target - (on_store + pipe_store))
        trucks = 0
        for i in np.flatnonzero(order > 0):
            w = net.assigned[i]
            qty = min(order[i], on_wh[w])
            if qty <= 0:
                continue
            on_wh[w] -= qty
            delay = int(rng.random() < LEAD_DELAY_PROB)
            shipments.append((t + int(lead[i]) + delay, int(i), int(w), float(qty)))
            trucks += math.ceil(qty / TRUCK_CAPACITY)
        in_transit = float(sum(s[3] for s in shipments))
        total = float(on_store.sum() + on_wh.sum() + in_transit)
        ledger_error = max(ledger_error, abs(total - (total_prev + float(supply.sum()) - float(served.sum()))))
        total_prev = total
        stock_total[t] = total
        store_onhand[t] = on_store.sum()
        min_stock = min(min_stock, float(on_store.min()), float(on_wh.min()))
        if t >= warmup:
            holding += float(net.store_holding @ on_store)
            wh_holding += float(net.warehouse_holding @ on_wh)
            shortage += float(net.shortage_cost @ lost)
            transport += TRUCK_COST * trucks
            trucks_post += trucks
            demand_post += float(demand.sum())
            served_post += float(served.sum())
            lost_post += float(lost.sum())
    store_cost = holding + shortage
    return {
        "store_cost": store_cost,
        "holding": holding,
        "shortage": shortage,
        "transport": transport,
        "wh_holding": wh_holding,
        "total_cost": store_cost + transport + wh_holding,
        "fill_rate": served_post / demand_post,
        "lost_units": lost_post,
        "trucks": trucks_post,
        "ledger_error": ledger_error,
        "initial_total": initial_total,
        "final_total": total_prev,
        "supplied_total": supplied_all,
        "served_total": served_all,
        "min_stock": float(min_stock),
        "stock_total": stock_total,
        "store_onhand": store_onhand,
    }


def mean_ci(values, level=0.95):
    """Media y semiancho del intervalo de confianza t de Student."""
    v = np.asarray(values, dtype=float)
    n = len(v)
    mean = float(v.mean())
    if n < 2:
        return mean, 0.0
    se = v.std(ddof=1) / math.sqrt(n)
    return mean, float(stats.t.ppf(0.5 + level / 2.0, n - 1) * se)
