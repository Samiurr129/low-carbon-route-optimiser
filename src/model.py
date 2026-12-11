"""Data model, synthetic instance generation and cost/emissions evaluation.

All customer locations are synthetic. They are drawn uniformly from a
bounding box covering the Leeds to Bradford corridor so that distances are
realistic in scale, but no point represents a real customer or address.
"""
from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np
import pandas as pd

# Depot: a synthetic point between Leeds and Bradford.
DEPOT_LAT, DEPOT_LON = 53.815, -1.650
# Bounding box roughly covering Bradford (west) to Leeds (east).
LAT_MIN, LAT_MAX = 53.740, 53.900
LON_MIN, LON_MAX = -1.850, -1.450
ROAD_FACTOR = 1.25  # stated assumption: road distance / straight-line distance


@dataclass(frozen=True)
class VehicleProfile:
    """Stated-assumption vehicle profile. See README for sources and ranges."""

    name: str
    capacity_kg: float
    fixed_cost_gbp_per_route_day: float
    running_cost_gbp_per_km: float
    base_emission_kg_per_km: float  # at the reference (average) load


DIESEL = VehicleProfile(
    name="Diesel van",
    capacity_kg=1000.0,
    fixed_cost_gbp_per_route_day=40.0,
    running_cost_gbp_per_km=0.60,
    base_emission_kg_per_km=0.25,
)
ELECTRIC = VehicleProfile(
    name="Electric van",
    capacity_kg=1000.0,
    fixed_cost_gbp_per_route_day=55.0,
    running_cost_gbp_per_km=0.25,
    base_emission_kg_per_km=0.06,
)


def generate_customers(n_customers: int = 40, seed: int = 42) -> pd.DataFrame:
    """Generate a labelled synthetic customer set with a fixed seed."""
    rng = np.random.default_rng(seed)
    df = pd.DataFrame(
        {
            "customer_id": [f"C{i:02d}" for i in range(1, n_customers + 1)],
            "latitude": rng.uniform(LAT_MIN, LAT_MAX, n_customers),
            "longitude": rng.uniform(LON_MIN, LON_MAX, n_customers),
            "demand_kg": rng.integers(50, 301, n_customers).astype(float),
            "data_type": "synthetic",
        }
    )
    return df


def haversine_km(lat1, lon1, lat2, lon2) -> float:
    radius = 6371.0
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lon2 - lon1)
    a = math.sin(dphi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2) ** 2
    return 2 * radius * math.asin(math.sqrt(a))


def distance_matrix(customers: pd.DataFrame, road_factor: float = ROAD_FACTOR) -> np.ndarray:
    """Distance matrix in km. Index 0 is the depot, 1..n are customers."""
    lats = [DEPOT_LAT] + customers["latitude"].tolist()
    lons = [DEPOT_LON] + customers["longitude"].tolist()
    n = len(lats)
    matrix = np.zeros((n, n))
    for i in range(n):
        for j in range(n):
            if i != j:
                matrix[i, j] = road_factor * haversine_km(lats[i], lons[i], lats[j], lons[j])
    return matrix


def route_distance(route: list[int], dist: np.ndarray) -> float:
    """Route is a list of customer indices (1..n); depot is added at both ends."""
    if not route:
        return 0.0
    stops = [0] + route + [0]
    return float(sum(dist[a, b] for a, b in zip(stops, stops[1:])))


def route_emissions_kg(
    route: list[int], dist: np.ndarray, demands: np.ndarray, vehicle: VehicleProfile
) -> float:
    """Load-dependent emissions.

    Simplified stated assumption: the per-km factor scales from 0.75x the
    base factor when empty to 1.25x when fully loaded, linearly in the
    load fraction on each leg. Delivering heavy loads early therefore
    reduces modelled emissions slightly.
    """
    if not route:
        return 0.0
    load = float(sum(demands[c - 1] for c in route))
    stops = [0] + route + [0]
    emissions = 0.0
    for leg, (a, b) in enumerate(zip(stops, stops[1:])):
        if leg > 0:
            load -= demands[stops[leg] - 1]  # delivered at the previous stop
        load_fraction = load / vehicle.capacity_kg
        factor = vehicle.base_emission_kg_per_km * (0.75 + 0.5 * load_fraction)
        emissions += dist[a, b] * factor
    return float(emissions)


def route_generalised_cost(
    route: list[int],
    dist: np.ndarray,
    demands: np.ndarray,
    vehicle: VehicleProfile,
    carbon_price_gbp_per_tonne: float,
) -> float:
    """Fixed cost + running cost + carbon cost for one route, in GBP."""
    if not route:
        return 0.0
    km = route_distance(route, dist)
    kg = route_emissions_kg(route, dist, demands, vehicle)
    carbon_cost = kg / 1000.0 * carbon_price_gbp_per_tonne
    return (
        vehicle.fixed_cost_gbp_per_route_day
        + km * vehicle.running_cost_gbp_per_km
        + carbon_cost
    )


def evaluate_solution(
    routes: list[list[int]],
    dist: np.ndarray,
    demands: np.ndarray,
    vehicle: VehicleProfile,
    carbon_price_gbp_per_tonne: float,
) -> dict:
    """Aggregate metrics for a full set of routes."""
    routes = [r for r in routes if r]
    total_km = sum(route_distance(r, dist) for r in routes)
    total_kg = sum(route_emissions_kg(r, dist, demands, vehicle) for r in routes)
    fixed = len(routes) * vehicle.fixed_cost_gbp_per_route_day
    running = total_km * vehicle.running_cost_gbp_per_km
    carbon = total_kg / 1000.0 * carbon_price_gbp_per_tonne
    return {
        "vehicle": vehicle.name,
        "carbon_price_gbp_per_tonne": carbon_price_gbp_per_tonne,
        "n_routes": len(routes),
        "total_km": round(total_km, 2),
        "fixed_cost_gbp": round(fixed, 2),
        "running_cost_gbp": round(running, 2),
        "cash_cost_gbp": round(fixed + running, 2),
        "emissions_kg_co2e": round(total_kg, 2),
        "carbon_cost_gbp": round(carbon, 2),
        "generalised_cost_gbp": round(fixed + running + carbon, 2),
    }
