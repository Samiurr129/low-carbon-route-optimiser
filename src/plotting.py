"""Charts: route maps and scenario comparisons. All titles state that the
customer locations are synthetic."""
from __future__ import annotations

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd
import seaborn as sns

from .model import DEPOT_LAT, DEPOT_LON

sns.set_theme(style="whitegrid")


def route_map(customers: pd.DataFrame, routes, title: str, path: str) -> None:
    fig, ax = plt.subplots(figsize=(9, 7))
    colours = sns.color_palette("tab10", n_colors=max(len(routes), 1))
    for idx, route in enumerate(routes):
        lons = [DEPOT_LON] + [customers.iloc[c - 1]["longitude"] for c in route] + [DEPOT_LON]
        lats = [DEPOT_LAT] + [customers.iloc[c - 1]["latitude"] for c in route] + [DEPOT_LAT]
        load = sum(customers.iloc[c - 1]["demand_kg"] for c in route)
        ax.plot(lons, lats, "-o", ms=4, lw=1.4, color=colours[idx % len(colours)],
                label=f"Route {idx + 1} ({len(route)} stops, {load:.0f} kg)")
    ax.scatter([DEPOT_LON], [DEPOT_LAT], marker="s", s=160, color="black", zorder=5,
               label="Depot (synthetic)")
    ax.set_aspect(1.69)  # approx equal km per degree at latitude 53.8
    ax.set_xlabel("Longitude")
    ax.set_ylabel("Latitude")
    ax.set_title(title)
    ax.legend(fontsize=8, loc="best")
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


def scenario_comparison(summary: pd.DataFrame, path: str) -> None:
    metrics = [
        ("total_km", "Total distance (km)"),
        ("cash_cost_gbp", "Cash cost, GBP per day\n(fixed + running, excl. carbon)"),
        ("emissions_kg_co2e", "Emissions (kg CO2e per day)"),
        ("generalised_cost_gbp", "Generalised cost, GBP per day\n(cash + carbon at base price)"),
    ]
    fig, axes = plt.subplots(1, 4, figsize=(14, 4.2))
    for ax, (column, label) in zip(axes, metrics):
        sns.barplot(data=summary, x="vehicle", y=column, ax=ax, hue="vehicle",
                    palette=["#4C72B0", "#55A868"], legend=False)
        ax.set_xlabel("")
        ax.set_ylabel(label)
        ax.tick_params(axis="x", labelrotation=20)
        for container in ax.containers:
            ax.bar_label(container, fmt="%.0f", fontsize=9)
    fig.suptitle("Diesel vs electric fleet, same synthetic delivery day (model outputs)")
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


def carbon_sensitivity(sensitivity: pd.DataFrame, path: str) -> None:
    fig, ax = plt.subplots(figsize=(9, 5.5))
    sns.lineplot(data=sensitivity, x="carbon_price_gbp_per_tonne",
                 y="generalised_cost_gbp", hue="vehicle", marker="o", ax=ax)
    ax.set_xlabel("Carbon price (GBP per tonne CO2e)")
    ax.set_ylabel("Generalised cost (GBP per day)")
    ax.set_title("Carbon price sensitivity: generalised cost by fleet (model outputs)")
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


def route_loads(customers: pd.DataFrame, routes, capacity: float, title: str, path: str) -> None:
    loads = [sum(customers.iloc[c - 1]["demand_kg"] for c in r) for r in routes]
    df = pd.DataFrame({"route": [f"Route {i + 1}" for i in range(len(routes))],
                       "load_kg": loads})
    fig, ax = plt.subplots(figsize=(9, 4.5))
    sns.barplot(data=df, x="route", y="load_kg", ax=ax, color="#4C72B0")
    ax.axhline(capacity, color="red", ls="--", label=f"Vehicle capacity ({capacity:.0f} kg)")
    ax.set_ylabel("Load (kg)")
    ax.set_xlabel("")
    ax.set_title(title)
    ax.legend()
    for container in ax.containers:
        ax.bar_label(container, fmt="%.0f", fontsize=9)
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)
