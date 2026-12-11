"""Interactive demo for the Low-Carbon Delivery Route Optimiser.

Run locally from the project root:
    streamlit run streamlit_app.py

The demo uses the same solver as main.py (Clarke-Wright savings plus
2-opt, relocate, swap and route elimination local search) on a clearly
labelled synthetic customer set. Nothing here is a real delivery plan.
"""
from __future__ import annotations

from dataclasses import replace

import pandas as pd
import plotly.graph_objects as go
import streamlit as st
from plotly.subplots import make_subplots

from src.model import (
    DEPOT_LAT,
    DEPOT_LON,
    DIESEL,
    ELECTRIC,
    distance_matrix,
    evaluate_solution,
    generate_customers,
)
from src.solver import solve

NAVY = "#16323F"
TEAL = "#0F766E"
DIESEL_COLOUR = "#38618C"
ELECTRIC_COLOUR = "#2E9E6B"
ROUTE_COLOURS = [
    "#38618C", "#E07B39", "#2E9E6B", "#C0392B", "#7D5BA6",
    "#8C6D31", "#D96C9E", "#4A4A4A", "#1B9AAA", "#EF476F",
    "#6A994E", "#BC6C25",
]

st.set_page_config(
    page_title="Low-Carbon Delivery Route Optimiser",
    page_icon="🚚",
    layout="wide",
)


@st.cache_data(show_spinner="Optimising routes...")
def run_scenario(n_customers: int, seed: int, capacity: float, carbon_price: float):
    """Generate the synthetic instance and solve both fleets. Cached."""
    customers = generate_customers(n_customers=n_customers, seed=seed)
    dist = distance_matrix(customers)
    demands = customers["demand_kg"].to_numpy(dtype=float)
    results = {}
    for base in (DIESEL, ELECTRIC):
        vehicle = replace(base, capacity_kg=float(capacity))
        routes = solve(dist, demands, vehicle, float(carbon_price))
        summary = evaluate_solution(routes, dist, demands, vehicle, float(carbon_price))
        results[base.name] = {"routes": routes, "summary": summary}
    return customers, results


def break_even_price(diesel: dict, electric: dict) -> float | None:
    cash_gap = electric["cash_cost_gbp"] - diesel["cash_cost_gbp"]
    emission_gap_t = (diesel["emissions_kg_co2e"] - electric["emissions_kg_co2e"]) / 1000
    if emission_gap_t <= 0:
        return None
    return cash_gap / emission_gap_t


def route_map(customers: pd.DataFrame, routes, title: str) -> go.Figure:
    fig = go.Figure()
    for idx, route in enumerate(routes):
        lons = [DEPOT_LON] + [customers.iloc[c - 1]["longitude"] for c in route] + [DEPOT_LON]
        lats = [DEPOT_LAT] + [customers.iloc[c - 1]["latitude"] for c in route] + [DEPOT_LAT]
        load = sum(customers.iloc[c - 1]["demand_kg"] for c in route)
        hover = ["Depot (synthetic)"] + [
            f"{customers.iloc[c - 1]['customer_id']}: "
            f"{customers.iloc[c - 1]['demand_kg']:.0f} kg"
            for c in route
        ] + ["Depot (synthetic)"]
        fig.add_trace(
            go.Scatter(
                x=lons, y=lats, mode="lines+markers",
                name=f"Route {idx + 1} ({len(route)} stops, {load:.0f} kg)",
                line=dict(color=ROUTE_COLOURS[idx % len(ROUTE_COLOURS)], width=2),
                marker=dict(size=7),
                text=hover, hoverinfo="text",
            )
        )
    fig.add_trace(
        go.Scatter(
            x=[DEPOT_LON], y=[DEPOT_LAT], mode="markers", name="Depot (synthetic)",
            marker=dict(symbol="square", size=15, color="black"),
            text=["Depot (synthetic)"], hoverinfo="text",
        )
    )
    fig.update_layout(
        title=title, xaxis_title="Longitude", yaxis_title="Latitude",
        height=560, margin=dict(l=10, r=10, t=50, b=10),
        legend=dict(font=dict(size=10)),
        plot_bgcolor="#F7FAFA",
    )
    fig.update_yaxes(scaleanchor="x", scaleratio=1.69)
    return fig


def comparison_chart(diesel: dict, electric: dict) -> go.Figure:
    metrics = [
        ("total_km", "Total distance (km)"),
        ("cash_cost_gbp", "Cash cost (£/day)"),
        ("emissions_kg_co2e", "Emissions (kg CO2e/day)"),
        ("generalised_cost_gbp", "Generalised cost (£/day)"),
    ]
    fig = make_subplots(rows=1, cols=4, subplot_titles=[m[1] for m in metrics])
    for col, (key, _) in enumerate(metrics, start=1):
        for summary, colour in ((diesel, DIESEL_COLOUR), (electric, ELECTRIC_COLOUR)):
            fig.add_trace(
                go.Bar(
                    x=[summary["vehicle"]], y=[summary[key]],
                    marker_color=colour, showlegend=False,
                    text=[f"{summary[key]:,.0f}"], textposition="outside",
                ),
                row=1, col=col,
            )
    fig.update_layout(
        title="Diesel vs electric fleet, same synthetic delivery day (model outputs)",
        height=380, margin=dict(l=10, r=10, t=70, b=10),
        plot_bgcolor="#F7FAFA",
    )
    return fig


def sensitivity_chart(diesel: dict, electric: dict) -> go.Figure:
    """Generalised cost by carbon price, holding the solved routes fixed."""
    prices = list(range(0, 501, 25))
    fig = go.Figure()
    for summary, colour in ((diesel, DIESEL_COLOUR), (electric, ELECTRIC_COLOUR)):
        costs = [
            summary["cash_cost_gbp"] + summary["emissions_kg_co2e"] / 1000 * price
            for price in prices
        ]
        fig.add_trace(
            go.Scatter(
                x=prices, y=costs, mode="lines+markers", name=summary["vehicle"],
                line=dict(color=colour, width=3),
            )
        )
    fig.update_layout(
        title="Carbon price sensitivity (routes held fixed, model outputs)",
        xaxis_title="Carbon price (£ per tonne CO2e)",
        yaxis_title="Generalised cost (£/day)",
        height=380, margin=dict(l=10, r=10, t=50, b=10),
        plot_bgcolor="#F7FAFA",
    )
    return fig


def main() -> None:
    st.title("Low-Carbon Delivery Route Optimiser")
    st.markdown(
        "Plan one day of van deliveries from a single depot and compare a "
        "**diesel fleet** with an **electric fleet** on distance, cash cost "
        "and carbon emissions. Routes are optimised live with a solver built "
        "from scratch: Clarke-Wright savings construction, then 2-opt, "
        "relocate, swap and route elimination local search on a generalised "
        "cost objective (fixed cost + running cost + carbon cost)."
    )
    st.info(
        "Synthetic data: customer locations are generated inside a Leeds to "
        "Bradford bounding box so distances have a realistic scale. No point "
        "is a real customer, and every result is a model output under the "
        "stated assumptions, not a measured saving."
    )

    with st.sidebar:
        st.header("Scenario inputs")
        fleet_choice = st.selectbox(
            "Fleet to show on the map",
            ["Both fleets", "Diesel van", "Electric van"],
            index=0,
        )
        carbon_price = st.slider(
            "Carbon price (£ per tonne CO2e)", 0, 500, 50, step=10,
            help="Base case £50 is near the 2025 UK ETS average. "
                 "About £260 is the DESNZ central appraisal value.",
        )
        n_customers = st.slider("Number of customers", 10, 60, 40, step=5)
        capacity = st.slider("Vehicle capacity (kg)", 600, 1500, 1000, step=100)
        seed = st.number_input("Random seed", min_value=0, max_value=9999, value=42, step=1)
        st.caption(
            "Defaults match the README base case: 40 customers, seed 42, "
            "1,000 kg vans, £50 per tonne."
        )

    customers, results = run_scenario(
        int(n_customers), int(seed), float(capacity), float(carbon_price)
    )
    diesel = results[DIESEL.name]["summary"]
    electric = results[ELECTRIC.name]["summary"]
    break_even = break_even_price(diesel, electric)
    total_demand = customers["demand_kg"].sum()

    st.subheader("Headline results")
    st.caption(
        f"{len(customers)} synthetic customers, total demand {total_demand:,.0f} kg, "
        f"carbon price £{carbon_price:,} per tonne."
    )
    cols = st.columns(5)
    cols[0].metric("Routes (diesel / electric)",
                   f"{diesel['n_routes']} / {electric['n_routes']}")
    cols[1].metric("Total distance",
                   f"{diesel['total_km']:,.0f} km",
                   delta=f"electric {electric['total_km']:,.0f} km",
                   delta_color="off")
    cols[2].metric("Cash cost per day (diesel)",
                   f"£{diesel['cash_cost_gbp']:,.2f}",
                   delta=f"electric £{electric['cash_cost_gbp']:,.2f}",
                   delta_color="off")
    cols[3].metric("Emissions (diesel)",
                   f"{diesel['emissions_kg_co2e']:,.1f} kg CO2e",
                   delta=f"electric {electric['emissions_kg_co2e']:,.1f} kg",
                   delta_color="off")
    if break_even is None:
        cols[4].metric("Break-even carbon price", "Not defined")
    elif break_even <= 0:
        cols[4].metric("Break-even carbon price", "Electric already cheaper",
                       delta="on cash cost alone", delta_color="off")
    else:
        cols[4].metric("Break-even carbon price", f"£{break_even:,.0f} / tonne",
                       delta="above this, electric wins", delta_color="off")

    emission_cut = (
        (diesel["emissions_kg_co2e"] - electric["emissions_kg_co2e"])
        / diesel["emissions_kg_co2e"] * 100
        if diesel["emissions_kg_co2e"] else 0
    )
    cash_gap = electric["cash_cost_gbp"] - diesel["cash_cost_gbp"]
    st.markdown(
        f"**Reading the result:** the electric fleet emits "
        f"**{emission_cut:.1f}% less** CO2e than diesel on this synthetic day "
        f"and costs **£{abs(cash_gap):,.2f} per day "
        f"{'more' if cash_gap >= 0 else 'less'}** in cash terms under the "
        f"stated assumptions."
    )

    st.subheader("Route map")
    fleets_to_show = (
        [DIESEL.name, ELECTRIC.name] if fleet_choice == "Both fleets" else [fleet_choice]
    )
    if len(fleets_to_show) == 2:
        tabs = st.tabs(fleets_to_show)
        for tab, name in zip(tabs, fleets_to_show):
            with tab:
                summary = results[name]["summary"]
                st.plotly_chart(
                    route_map(
                        customers, results[name]["routes"],
                        f"{name} routes, synthetic Leeds-Bradford customers "
                        f"({summary['n_routes']} routes, {summary['total_km']:,.0f} km, "
                        f"{summary['emissions_kg_co2e']:,.1f} kg CO2e)",
                    ),
                    width="stretch",
                )
    else:
        name = fleets_to_show[0]
        summary = results[name]["summary"]
        st.plotly_chart(
            route_map(
                customers, results[name]["routes"],
                f"{name} routes, synthetic Leeds-Bradford customers "
                f"({summary['n_routes']} routes, {summary['total_km']:,.0f} km, "
                f"{summary['emissions_kg_co2e']:,.1f} kg CO2e)",
            ),
            width="stretch",
        )
    st.caption("Hover any stop to see the customer ID and demand. Black square is the depot.")

    left, right = st.columns(2)
    with left:
        st.plotly_chart(comparison_chart(diesel, electric), width="stretch")
    with right:
        st.plotly_chart(sensitivity_chart(diesel, electric), width="stretch")

    st.subheader("Results table")
    table = pd.DataFrame([diesel, electric]).rename(columns={
        "vehicle": "Fleet",
        "n_routes": "Routes",
        "total_km": "Total km",
        "fixed_cost_gbp": "Fixed cost (£/day)",
        "running_cost_gbp": "Running cost (£/day)",
        "cash_cost_gbp": "Cash cost (£/day)",
        "emissions_kg_co2e": "Emissions (kg CO2e/day)",
        "carbon_cost_gbp": "Carbon cost (£/day)",
        "generalised_cost_gbp": "Generalised cost (£/day)",
    }).drop(columns=["carbon_price_gbp_per_tonne"])
    st.dataframe(table, width="stretch", hide_index=True)

    with st.expander("Route details"):
        for name in fleets_to_show:
            st.markdown(f"**{name}**")
            rows = []
            for idx, route in enumerate(results[name]["routes"], start=1):
                rows.append({
                    "Route": idx,
                    "Stops": len(route),
                    "Load (kg)": sum(customers.iloc[c - 1]["demand_kg"] for c in route),
                    "Stop order": " → ".join(
                        customers.iloc[c - 1]["customer_id"] for c in route
                    ),
                })
            st.dataframe(pd.DataFrame(rows), width="stretch", hide_index=True)

    st.divider()
    st.markdown(
        "**Assumptions.** Diesel van: £40 fixed cost per route-day, £0.60/km "
        "running cost, 0.25 kg CO2e/km. Electric van: £55 fixed, £0.25/km, "
        "0.06 kg CO2e/km. Emission factors are anchored to DESNZ greenhouse "
        "gas conversion factor ranges for average vans; costs are stated "
        "assumptions with ranges in the README. Distances are straight line "
        "distances multiplied by a 1.25 road factor. Emissions scale with "
        "load on each leg. Driver wages are excluded."
    )
    st.markdown(
        "**Limitations.** Synthetic customers and demands; no time windows, "
        "driver hours, traffic, charging stops or range limits; same payload "
        "capacity for both fleets; one depot and one day. Results compare "
        "options inside the model. They are not savings claims for any real "
        "operation."
    )
    st.caption(
        "Samiur Rahman, Doctoral Researcher, University of Gloucestershire. "
        "Supply chain, machine learning, explainable AI, hydrogen freight "
        "and Net Zero."
    )


if __name__ == "__main__":
    main()
