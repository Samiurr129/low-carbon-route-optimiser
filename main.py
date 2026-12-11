"""Entry point: build the synthetic instance, solve diesel and electric
scenarios, run carbon price sensitivity and an exact check on a tiny
instance, and write all outputs (CSV, JSON and PNG charts).

Run from the project root:  python3 main.py
"""
from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path

import pandas as pd

from src.model import (
    DIESEL,
    ELECTRIC,
    VehicleProfile,
    distance_matrix,
    evaluate_solution,
    route_generalised_cost,
    generate_customers,
)
from src.plotting import carbon_sensitivity, route_loads, route_map, scenario_comparison
from src.solver import exact_solve, solve

ROOT = Path(__file__).resolve().parent
BASE_CARBON_PRICE = 50.0  # GBP per tonne CO2e, near the 2025 UK ETS average
CARBON_PRICES = [0, 25, 50, 100, 150, 200, 260, 300, 400, 500]


def routes_table(customers, routes, vehicle_name):
    rows = []
    for idx, route in enumerate(routes, start=1):
        for stop, customer in enumerate(route, start=1):
            row = customers.iloc[customer - 1]
            rows.append(
                {
                    "vehicle": vehicle_name,
                    "route": idx,
                    "stop_order": stop,
                    "customer_id": row["customer_id"],
                    "demand_kg": row["demand_kg"],
                    "latitude": round(row["latitude"], 6),
                    "longitude": round(row["longitude"], 6),
                }
            )
    return pd.DataFrame(rows)


def main() -> None:
    (ROOT / "outputs").mkdir(exist_ok=True)
    (ROOT / "figures").mkdir(exist_ok=True)
    (ROOT / "data").mkdir(exist_ok=True)

    customers = generate_customers(n_customers=40, seed=42)
    customers.to_csv(ROOT / "data" / "synthetic_customers.csv", index=False)
    dist = distance_matrix(customers)
    demands = customers["demand_kg"].to_numpy(dtype=float)

    print(f"Synthetic customers: {len(customers)}, total demand {demands.sum():.0f} kg")

    # Baseline: one dedicated depot trip per customer (diesel), for scale only.
    baseline_routes = [[i] for i in range(1, len(customers) + 1)]
    baseline = evaluate_solution(baseline_routes, dist, demands, DIESEL, BASE_CARBON_PRICE)
    print("Baseline (one trip per customer, diesel):", baseline)

    # Route count trade-off: solve with zero fixed cost (distance focused)
    # and price that plan with the real diesel profile.
    distance_focused = solve(
        dist, demands, replace(DIESEL, fixed_cost_gbp_per_route_day=0.0), 0.0
    )
    distance_focused_priced = evaluate_solution(
        distance_focused, dist, demands, DIESEL, BASE_CARBON_PRICE
    )
    print("Distance-focused plan priced as diesel:", distance_focused_priced)

    summaries, all_routes = [], {}
    for vehicle in (DIESEL, ELECTRIC):
        routes = solve(dist, demands, vehicle, BASE_CARBON_PRICE)
        all_routes[vehicle.name] = routes
        summary = evaluate_solution(routes, dist, demands, vehicle, BASE_CARBON_PRICE)
        summaries.append(summary)
        print(f"{vehicle.name}:", summary)
        slug = vehicle.name.split()[0].lower()
        routes_table(customers, routes, vehicle.name).to_csv(
            ROOT / "outputs" / f"routes_{slug}.csv", index=False
        )
        route_map(
            customers, routes,
            f"{vehicle.name} routes, synthetic Leeds-Bradford customers\n"
            f"({summary['n_routes']} routes, {summary['total_km']:.0f} km, "
            f"{summary['emissions_kg_co2e']:.1f} kg CO2e)",
            str(ROOT / "figures" / f"route_map_{slug}.png"),
        )

    summary_df = pd.DataFrame(summaries)
    summary_df.to_csv(ROOT / "outputs" / "scenario_summary.csv", index=False)
    scenario_comparison(summary_df, str(ROOT / "figures" / "scenario_comparison.png"))
    route_loads(
        customers, all_routes[DIESEL.name], DIESEL.capacity_kg,
        "Diesel route loads against vehicle capacity (synthetic instance)",
        str(ROOT / "figures" / "route_loads_diesel.png"),
    )

    # Carbon price sensitivity: re-solve at each price, because the carbon
    # term is part of the objective, not just added afterwards.
    sensitivity_rows = []
    for price in CARBON_PRICES:
        for vehicle in (DIESEL, ELECTRIC):
            routes = solve(dist, demands, vehicle, float(price))
            row = evaluate_solution(routes, dist, demands, vehicle, float(price))
            sensitivity_rows.append(row)
            print(f"carbon GBP {price}/t, {vehicle.name}: "
                  f"generalised GBP {row['generalised_cost_gbp']:.2f}, "
                  f"{row['n_routes']} routes, {row['total_km']:.1f} km, "
                  f"{row['emissions_kg_co2e']:.1f} kg CO2e")
    sensitivity = pd.DataFrame(sensitivity_rows)
    sensitivity.to_csv(ROOT / "outputs" / "carbon_price_sensitivity.csv", index=False)
    carbon_sensitivity(sensitivity, str(ROOT / "figures" / "carbon_price_sensitivity.png"))

    # Break-even carbon price from the base-case cash costs and emissions.
    diesel_row, electric_row = summaries
    cash_gap = electric_row["cash_cost_gbp"] - diesel_row["cash_cost_gbp"]
    emission_gap_t = (diesel_row["emissions_kg_co2e"] - electric_row["emissions_kg_co2e"]) / 1000
    break_even = cash_gap / emission_gap_t if emission_gap_t > 0 else None
    print(f"Electric cash cost minus diesel cash cost: GBP {cash_gap:.2f} per day")
    print(f"Diesel emissions minus electric emissions: {emission_gap_t * 1000:.1f} kg per day")
    print(f"Break-even carbon price (base routes): GBP {break_even:.0f} per tonne"
          if break_even is not None and break_even > 0 else
          "Break-even carbon price: electric already cheaper on cash cost"
          if break_even is not None else "Break-even: not defined")

    # Exact check on a tiny instance: 8 synthetic customers, tighter capacity.
    tiny = generate_customers(n_customers=8, seed=7)
    tiny_dist = distance_matrix(tiny)
    tiny_demands = tiny["demand_kg"].to_numpy(dtype=float)
    tiny_vehicle = VehicleProfile(
        name="Diesel van (tiny check)", capacity_kg=700.0,
        fixed_cost_gbp_per_route_day=DIESEL.fixed_cost_gbp_per_route_day,
        running_cost_gbp_per_km=DIESEL.running_cost_gbp_per_km,
        base_emission_kg_per_km=DIESEL.base_emission_kg_per_km,
    )
    heuristic_routes = solve(tiny_dist, tiny_demands, tiny_vehicle, BASE_CARBON_PRICE)
    heuristic = evaluate_solution(
        heuristic_routes, tiny_dist, tiny_demands, tiny_vehicle, BASE_CARBON_PRICE
    )
    exact_cost, exact_routes = exact_solve(
        tiny_dist, tiny_demands, tiny_vehicle, BASE_CARBON_PRICE
    )
    heuristic_cost_exact = sum(
        route_generalised_cost(r, tiny_dist, tiny_demands, tiny_vehicle, BASE_CARBON_PRICE)
        for r in heuristic_routes
    )
    gap_pct = (heuristic_cost_exact - exact_cost) / exact_cost * 100
    print(f"Tiny instance (8 customers): heuristic GBP {heuristic['generalised_cost_gbp']:.2f} "
          f"in {heuristic['n_routes']} routes, exact GBP {exact_cost:.2f} "
          f"in {len(exact_routes)} routes, optimality gap {gap_pct:.2f}%")

    results = {
        "instance": {
            "n_customers": int(len(customers)),
            "total_demand_kg": float(demands.sum()),
            "data": "synthetic, seed 42, Leeds-Bradford bounding box",
            "base_carbon_price_gbp_per_tonne": BASE_CARBON_PRICE,
        },
        "baseline_one_trip_per_customer_diesel": baseline,
        "distance_focused_plan_priced_as_diesel": distance_focused_priced,
        "scenarios": summaries,
        "break_even_carbon_price_gbp_per_tonne": (
            round(break_even, 2) if break_even is not None else None
        ),
        "tiny_exact_check": {
            "n_customers": 8,
            "capacity_kg": 700.0,
            "heuristic_generalised_cost_gbp": heuristic["generalised_cost_gbp"],
            "heuristic_routes": heuristic_routes,
            "exact_generalised_cost_gbp": round(exact_cost, 2),
            "exact_routes": exact_routes,
            "optimality_gap_percent": round(gap_pct, 2),
        },
    }
    with open(ROOT / "outputs" / "summary.json", "w", encoding="utf-8") as handle:
        json.dump(results, handle, indent=2)
    print("Wrote outputs to outputs/, figures/ and data/")


if __name__ == "__main__":
    main()
