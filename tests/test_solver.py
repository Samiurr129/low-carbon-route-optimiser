"""Smoke tests. Run from the project root: python3 -m unittest discover tests"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.model import DIESEL, distance_matrix, evaluate_solution, generate_customers
from src.solver import clarke_wright, exact_solve, solve


class TestSolver(unittest.TestCase):
    def setUp(self):
        self.customers = generate_customers(n_customers=40, seed=42)
        self.dist = distance_matrix(self.customers)
        self.demands = self.customers["demand_kg"].to_numpy(dtype=float)

    def test_all_customers_served_once(self):
        routes = solve(self.dist, self.demands, DIESEL, 50.0)
        served = sorted(c for route in routes for c in route)
        self.assertEqual(served, list(range(1, 41)))

    def test_capacity_respected(self):
        routes = solve(self.dist, self.demands, DIESEL, 50.0)
        for route in routes:
            load = sum(self.demands[c - 1] for c in route)
            self.assertLessEqual(load, DIESEL.capacity_kg)

    def test_local_search_no_worse_than_construction(self):
        initial = clarke_wright(self.dist, self.demands, DIESEL.capacity_kg)
        improved = solve(self.dist, self.demands, DIESEL, 50.0)
        cost_initial = evaluate_solution(initial, self.dist, self.demands, DIESEL, 50.0)
        cost_improved = evaluate_solution(improved, self.dist, self.demands, DIESEL, 50.0)
        self.assertLessEqual(
            cost_improved["generalised_cost_gbp"], cost_initial["generalised_cost_gbp"]
        )

    def test_heuristic_matches_exact_on_tiny_instance(self):
        tiny = generate_customers(n_customers=8, seed=7)
        dist = distance_matrix(tiny)
        demands = tiny["demand_kg"].to_numpy(dtype=float)
        from src.model import VehicleProfile

        vehicle = VehicleProfile(
            "Diesel van (tiny check)", 700.0,
            DIESEL.fixed_cost_gbp_per_route_day,
            DIESEL.running_cost_gbp_per_km,
            DIESEL.base_emission_kg_per_km,
        )
        heuristic = solve(dist, demands, vehicle, 50.0)
        heuristic_cost = evaluate_solution(heuristic, dist, demands, vehicle, 50.0)
        exact_cost, _ = exact_solve(dist, demands, vehicle, 50.0)
        gap = (heuristic_cost["generalised_cost_gbp"] - exact_cost) / exact_cost
        self.assertGreaterEqual(gap, -1e-3)  # allow rounding in evaluate_solution
        self.assertLess(gap, 0.10)  # and should be within 10 percent here


if __name__ == "__main__":
    unittest.main()
