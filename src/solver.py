"""Heuristic solver built from scratch, plus an exact check for tiny cases.

Pipeline:
1. Clarke-Wright savings construction (parallel version).
2. Local search on the generalised cost objective (fixed cost + running
   cost + carbon cost): 2-opt inside each route, relocate moves of a single
   customer between routes, swaps of customers between routes, and whole
   route elimination attempts, repeated until no improvement is found.

No external optimisation library is used. OR-Tools was attempted first and
could not be installed in the build environment (externally managed
Python), so the heuristic is implemented directly. That also makes every
step inspectable for study purposes.
"""
from __future__ import annotations

import itertools

import numpy as np

from .model import VehicleProfile, route_generalised_cost


def clarke_wright(dist: np.ndarray, demands: np.ndarray, capacity: float) -> list[list[int]]:
    """Parallel Clarke-Wright savings construction.

    Start with one route per customer. The saving from serving i and j on
    the same route instead of two separate depot trips is
        s(i, j) = d(0, i) + d(0, j) - d(i, j).
    Merge route ends in descending saving order whenever capacity allows.
    """
    n = len(demands)
    routes: list[list[int]] = [[i] for i in range(1, n + 1)]
    route_of = {i: idx for idx, route in enumerate(routes) for i in route}
    loads = [float(demands[i - 1]) for i in range(1, n + 1)]

    savings = []
    for i in range(1, n + 1):
        for j in range(i + 1, n + 1):
            savings.append((dist[0, i] + dist[0, j] - dist[i, j], i, j))
    savings.sort(reverse=True)

    for saving, i, j in savings:
        if saving <= 0:
            break
        ri, rj = route_of[i], route_of[j]
        if ri == rj:
            continue
        route_i, route_j = routes[ri], routes[rj]
        # Only route ends can be merged without breaking existing links.
        if i not in (route_i[0], route_i[-1]) or j not in (route_j[0], route_j[-1]):
            continue
        if loads[ri] + loads[rj] > capacity:
            continue
        # Orient both routes so i is at the end of its route and j at the
        # start of its route, then join them.
        if route_i[0] == i:
            route_i = route_i[::-1]
        if route_j[-1] == j:
            route_j = route_j[::-1]
        merged = route_i + route_j
        routes[ri] = merged
        routes[rj] = []
        loads[ri] += loads[rj]
        loads[rj] = 0.0
        for customer in merged:
            route_of[customer] = ri
    return [r for r in routes if r]


def _solution_cost(routes, dist, demands, vehicle, carbon_price) -> float:
    return sum(
        route_generalised_cost(r, dist, demands, vehicle, carbon_price) for r in routes
    )


def two_opt_route(route, dist, demands, vehicle, carbon_price) -> list[int]:
    """Improve one route by reversing segments while cost falls."""
    best = list(route)
    best_cost = route_generalised_cost(best, dist, demands, vehicle, carbon_price)
    improved = True
    while improved:
        improved = False
        for i in range(len(best) - 1):
            for j in range(i + 1, len(best)):
                candidate = best[:i] + best[i : j + 1][::-1] + best[j + 1 :]
                cost = route_generalised_cost(candidate, dist, demands, vehicle, carbon_price)
                if cost < best_cost - 1e-9:
                    best, best_cost = candidate, cost
                    improved = True
    return best


def _best_relocate(routes, dist, demands, vehicle, carbon_price):
    """Best single-customer move between routes, or None if none improves."""
    best_move = None
    loads = [sum(demands[c - 1] for c in r) for r in routes]
    for src_idx, route in enumerate(routes):
        for pos, customer in enumerate(route):
            remaining = route[:pos] + route[pos + 1 :]
            removal_gain = route_generalised_cost(
                route, dist, demands, vehicle, carbon_price
            ) - route_generalised_cost(remaining, dist, demands, vehicle, carbon_price)
            for dst_idx in range(len(routes) + 1):
                if dst_idx == src_idx:
                    continue
                if dst_idx < len(routes):
                    if loads[dst_idx] + demands[customer - 1] > vehicle.capacity_kg:
                        continue
                    target = routes[dst_idx]
                else:
                    target = []
                target_base = route_generalised_cost(target, dist, demands, vehicle, carbon_price)
                for insert_at in range(len(target) + 1):
                    candidate = target[:insert_at] + [customer] + target[insert_at:]
                    delta = (
                        route_generalised_cost(candidate, dist, demands, vehicle, carbon_price)
                        - target_base
                        - removal_gain
                    )
                    if delta < -1e-9 and (best_move is None or delta < best_move[0]):
                        best_move = (delta, src_idx, pos, dst_idx, insert_at)
    return best_move


def _best_swap(routes, dist, demands, vehicle, carbon_price):
    """Best exchange of one customer in one route with one in another."""
    best = None
    loads = [sum(demands[c - 1] for c in r) for r in routes]
    base_costs = [
        route_generalised_cost(r, dist, demands, vehicle, carbon_price) for r in routes
    ]
    for a in range(len(routes)):
        for b in range(a + 1, len(routes)):
            for pos_a, cust_a in enumerate(routes[a]):
                for pos_b, cust_b in enumerate(routes[b]):
                    if loads[a] - demands[cust_a - 1] + demands[cust_b - 1] > vehicle.capacity_kg:
                        continue
                    if loads[b] - demands[cust_b - 1] + demands[cust_a - 1] > vehicle.capacity_kg:
                        continue
                    new_a = routes[a][:pos_a] + [cust_b] + routes[a][pos_a + 1 :]
                    new_b = routes[b][:pos_b] + [cust_a] + routes[b][pos_b + 1 :]
                    delta = (
                        route_generalised_cost(new_a, dist, demands, vehicle, carbon_price)
                        + route_generalised_cost(new_b, dist, demands, vehicle, carbon_price)
                        - base_costs[a]
                        - base_costs[b]
                    )
                    if delta < -1e-9 and (best is None or delta < best[0]):
                        best = (delta, a, pos_a, b, pos_b)
    return best


def _try_eliminate_route(routes, dist, demands, vehicle, carbon_price):
    """Try to empty one whole route into the others.

    Single relocate moves cannot always do this, because the fixed cost
    saving only arrives when the last customer leaves the route. Each
    customer is reinserted at its cheapest feasible position, largest
    demand first. Returns the improved routes, or None.
    """
    current = _solution_cost(routes, dist, demands, vehicle, carbon_price)
    for drop_idx in sorted(range(len(routes)), key=lambda i: len(routes[i])):
        others = [list(r) for i, r in enumerate(routes) if i != drop_idx]
        feasible = True
        for customer in sorted(routes[drop_idx], key=lambda c: -demands[c - 1]):
            best = None
            for dst_idx, target in enumerate(others):
                if sum(demands[c - 1] for c in target) + demands[customer - 1] > vehicle.capacity_kg:
                    continue
                base = route_generalised_cost(target, dist, demands, vehicle, carbon_price)
                for insert_at in range(len(target) + 1):
                    candidate = target[:insert_at] + [customer] + target[insert_at:]
                    delta = route_generalised_cost(
                        candidate, dist, demands, vehicle, carbon_price
                    ) - base
                    if best is None or delta < best[0]:
                        best = (delta, dst_idx, insert_at)
            if best is None:
                feasible = False
                break
            _, dst_idx, insert_at = best
            others[dst_idx].insert(insert_at, customer)
        if feasible and _solution_cost(others, dist, demands, vehicle, carbon_price) < current - 1e-9:
            return others
    return None


def local_search(routes, dist, demands, vehicle, carbon_price) -> list[list[int]]:
    """Repeat 2-opt, relocate, swap and route elimination until none improves."""
    routes = [list(r) for r in routes if r]
    improved = True
    while improved:
        improved = False
        before = _solution_cost(routes, dist, demands, vehicle, carbon_price)
        routes = [two_opt_route(r, dist, demands, vehicle, carbon_price) for r in routes]
        if _solution_cost(routes, dist, demands, vehicle, carbon_price) < before - 1e-9:
            improved = True

        move = _best_relocate(routes, dist, demands, vehicle, carbon_price)
        if move is not None:
            _, src_idx, pos, dst_idx, insert_at = move
            customer = routes[src_idx].pop(pos)
            if dst_idx == len(routes):
                routes.append([customer])
            else:
                routes[dst_idx].insert(insert_at, customer)
            routes = [r for r in routes if r]
            improved = True
            continue

        swap = _best_swap(routes, dist, demands, vehicle, carbon_price)
        if swap is not None:
            _, a, pos_a, b, pos_b = swap
            routes[a][pos_a], routes[b][pos_b] = routes[b][pos_b], routes[a][pos_a]
            improved = True
            continue

        eliminated = _try_eliminate_route(routes, dist, demands, vehicle, carbon_price)
        if eliminated is not None:
            routes = eliminated
            improved = True
    return [r for r in routes if r]


def solve(dist, demands, vehicle: VehicleProfile, carbon_price: float) -> list[list[int]]:
    """Full heuristic: Clarke-Wright construction, then local search."""
    initial = clarke_wright(dist, demands, vehicle.capacity_kg)
    return local_search(initial, dist, demands, vehicle, carbon_price)


def exact_solve(dist, demands, vehicle: VehicleProfile, carbon_price: float):
    """Exact optimum by subset dynamic programming. Tiny instances only.

    For every capacity-feasible subset of customers, find the cheapest
    route order by permutation. Then choose the cheapest partition of the
    full set into routes by dynamic programming over subsets.
    """
    n = len(demands)
    if n > 10:
        raise ValueError("exact_solve is only practical for n <= 10 customers")
    customers = list(range(1, n + 1))

    best_route_cost: dict[frozenset, tuple[float, list[int]]] = {}
    for size in range(1, n + 1):
        for subset in itertools.combinations(customers, size):
            if sum(demands[c - 1] for c in subset) > vehicle.capacity_kg:
                continue
            best_cost, best_order = None, None
            for order in itertools.permutations(subset):
                cost = route_generalised_cost(
                    list(order), dist, demands, vehicle, carbon_price
                )
                if best_cost is None or cost < best_cost:
                    best_cost, best_order = cost, list(order)
            best_route_cost[frozenset(subset)] = (best_cost, best_order)

    full = frozenset(customers)
    memo: dict[frozenset, tuple[float, list[list[int]]]] = {frozenset(): (0.0, [])}

    def dp(remaining: frozenset) -> tuple[float, list[list[int]]]:
        if remaining in memo:
            return memo[remaining]
        anchor = min(remaining)  # force anchor into the next route to cut duplicates
        best = None
        others = [c for c in remaining if c != anchor]
        for size in range(len(others) + 1):
            for extra in itertools.combinations(others, size):
                subset = frozenset((anchor,) + extra)
                if subset not in best_route_cost:
                    continue
                route_cost, order = best_route_cost[subset]
                rest_cost, rest_routes = dp(remaining - subset)
                total = route_cost + rest_cost
                if best is None or total < best[0]:
                    best = (total, [order] + rest_routes)
        memo[remaining] = best
        return best

    return dp(full)
