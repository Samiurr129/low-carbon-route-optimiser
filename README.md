# Low-Carbon Delivery Route Optimiser

A capacitated vehicle routing model that plans one day of van deliveries from a single depot, balancing distance, cash cost and carbon emissions, and compares a diesel fleet with an electric fleet under a range of carbon prices.

**Author:** Samiur Rahman, Doctoral Researcher, University of Gloucestershire. Research interests: supply chain, machine learning, explainable AI, hydrogen freight and Net Zero.

All results in this README are model outputs from running `python3 main.py` on a clearly labelled synthetic instance. They are not measured savings from a real operation.

## Demo

An interactive Streamlit demo (`streamlit_app.py`) runs the same solver live. Sidebar controls set the fleet shown on the map (diesel, electric or both), carbon price, number of customers, vehicle capacity and random seed. KPI cards show routes, total distance, cash cost per day, emissions and the break-even carbon price. The route map is interactive, with customer demand on hover, and scenario comparison and carbon price sensitivity charts update with the inputs. Defaults match the base case in this README, so the demo opens on the headline result: 7 routes, 263 km, diesel £437.78 and 61.9 kg CO2e against electric £450.74 and 14.9 kg CO2e, break-even carbon price £275 per tonne.

![Animated demo preview: fleet switch and carbon price sweep from real solver outputs](assets/demo-animation.gif)

The animation above is generated from real solver outputs. It switches fleet, then sweeps the carbon price from £0 to £500 per tonne so the break-even crossing at £275 per tonne is visible in the generalised cost figures.

### How to run the demo

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/streamlit run streamlit_app.py
```

Then open the local address Streamlit prints, usually `http://localhost:8501`. The app is deploy-ready for Streamlit Community Cloud with `streamlit_app.py` at the repository root, `requirements.txt` and `.streamlit/config.toml`. It has not been deployed.

## Problem

A depot must serve 40 delivery customers in one day. Each customer has a demand in kilograms. Each van can carry at most 1,000 kg, starts and ends at the depot, and each customer must be visited exactly once. The planner must decide how many routes to run, which customers go on each route, and in what order, so that total generalised cost is as low as possible:

```text
generalised cost = fixed cost per route used
                 + distance x running cost per km
                 + emissions x carbon price
```

This is the capacitated vehicle routing problem (CVRP). It is NP-hard, so for 40 customers an exact method is impractical and a good heuristic with an exact check on a small case is the honest approach.

## Business relevance

Last-mile and regional delivery fleets face three pressures at once: fuel and vehicle costs, customer service, and emissions reporting and reduction targets. Route planning is where those pressures meet. A fleet manager deciding between diesel and electric vans needs to know whether the electric option pays on cash cost alone, how large the emissions cut is, and how high a carbon price (internal, regulatory or appraisal based) would need to be to close any cash gap. This project answers those three questions for one synthetic but realistically scaled delivery day, and shows every assumption so the numbers can be challenged and re-run with different inputs.

## Data

The customer set is **synthetic**, generated in code with seed 42 and saved to `data/synthetic_customers.csv`:

- 40 customers drawn uniformly from a bounding box covering the Leeds to Bradford corridor (latitude 53.740 to 53.900, longitude -1.850 to -1.450). No point is a real customer or address. The box is used only so distances have a realistic West Yorkshire scale.
- Demand per customer drawn uniformly from 50 to 300 kg. Total demand is 6,767 kg.
- Depot at a synthetic point between Leeds and Bradford (53.815, -1.650).
- Distances are haversine (straight line) distances multiplied by a road factor of 1.25, a stated assumption for the ratio of road distance to straight line distance in a mixed urban and suburban network.

## Assumptions

Emission factors are anchored to published UK factors. Costs are stated assumptions with plausible ranges, because lease, fuel and charging prices vary by operator. Changing any value in `src/model.py` and re-running `main.py` updates every result.

| Parameter | Diesel van | Electric van | Basis |
| --- | ---: | ---: | --- |
| Capacity | 1,000 kg | 1,000 kg | Stated assumption, same payload for a clean comparison |
| Fixed cost per route-day | £40 | £55 | Stated assumption (lease, insurance and depreciation allocation). Plausible ranges £30 to £55 diesel, £40 to £75 electric |
| Running cost per km | £0.60 | £0.25 | Stated assumption (fuel or electricity, maintenance, tyres). Plausible ranges £0.45 to £0.75 diesel, £0.15 to £0.40 electric depending on depot versus public charging |
| Base emission factor | 0.25 kg CO2e/km | 0.06 kg CO2e/km | DESNZ greenhouse gas conversion factors: average diesel van about 0.25 kg CO2e/km (about 0.21 to 0.28 across van classes), average electric van about 0.058 to 0.073 kg CO2e/km including grid electricity |
| Carbon price, base case | £50 per tonne | £50 per tonne | Near the 2025 UK Emissions Trading Scheme average allowance price |
| Carbon price sensitivity | £0 to £500 per tonne | £0 to £500 per tonne | Includes about £260 per tonne, the DESNZ central carbon value for policy appraisal |

Further stated assumptions:

- Emissions on each leg scale with load: the per-km factor runs from 0.75 times the base factor when empty to 1.25 times when fully loaded, linearly in load fraction. This simplified load effect means delivering heavy loads early reduces modelled emissions slightly.
- Driver wages are excluded. Both fleets use the same number of routes in the base case, so this does not change the comparison, but it would matter if route counts differed.
- No time windows, no driver hours rules, no traffic, no charging stops or range limit, one depot, one day, deterministic demand known in advance.

## Approach

The solver is built from scratch in `src/solver.py`. OR-Tools was attempted first and could not be installed in the build environment, so no external optimisation library is used. Every step is inspectable.

1. **Clarke-Wright savings construction.** Start with one route per customer. The saving from combining customers i and j on one route instead of two separate depot trips is `s(i, j) = d(0, i) + d(0, j) - d(i, j)`. Merge route ends in descending saving order whenever vehicle capacity allows.
2. **Local search on generalised cost**, repeated until no move improves the objective:
   - 2-opt inside each route (reverse a segment of stops).
   - Relocate: move one customer to its best position in another route.
   - Swap: exchange one customer in one route with one in another.
   - Route elimination: try to empty a whole route into the others, which single relocate moves cannot always achieve because the fixed cost saving only arrives when the last customer leaves.
3. **Exact check on a tiny instance.** For 8 customers, the true optimum is found by subset dynamic programming: cheapest route order for every capacity-feasible subset by permutation, then cheapest partition of the full set. The heuristic is run on the same instance and the optimality gap is reported.

## Key findings (model outputs, synthetic instance)

Base case, carbon price £50 per tonne:

| Metric per day | Diesel fleet | Electric fleet |
| --- | ---: | ---: |
| Routes used | 7 | 7 |
| Total distance | 262.96 km | 262.96 km |
| Fixed cost | £280.00 | £385.00 |
| Running cost | £157.78 | £65.74 |
| Cash cost (fixed + running) | £437.78 | £450.74 |
| Emissions | 61.93 kg CO2e | 14.86 kg CO2e |
| Carbon cost at £50 per tonne | £3.10 | £0.74 |
| Generalised cost | £440.87 | £451.48 |

Findings:

1. **The electric fleet cuts modelled emissions by 76.0 percent** (61.93 to 14.86 kg CO2e per day) on identical routes and distance, because the emission factor per km is about one quarter of the diesel factor.
2. **The electric fleet costs £12.96 per day more in cash terms** (£450.74 against £437.78, about 3.0 percent more). The running cost saving of £92.04 per day does not fully offset the £105.00 per day higher fixed cost of seven electric vans under the stated assumptions.
3. **The break-even carbon price is £275 per tonne.** That is far above the 2025 UK ETS average of about £50 per tonne, and slightly above the DESNZ central appraisal value of about £260 per tonne. At £260 per tonne the diesel fleet is still marginally cheaper on generalised cost (£453.88 against £454.61). At £300 per tonne the electric fleet becomes cheaper (£455.20 against £456.36). The practical reading is that, under these assumptions, a carbon price alone does not close the gap. Lower electric lease premiums, higher daily utilisation, cheaper depot charging, or clean air zone charges on diesel would be needed. All four can be tested by editing `src/model.py`.
4. **Route count is driven by capacity, not distance.** Total demand is 6,767 kg, so at least 7 routes of 1,000 kg are needed. The solver achieves exactly 7, an average load utilisation of 96.7 percent. Route loads range from 923 kg to 999 kg.
5. **Carbon price changes stop order before it changes routes.** Across the full £0 to £500 per tonne sensitivity, both fleets keep 7 routes and 262.96 km. The only change is between £0 and £25 per tonne, where diesel emissions fall from 62.32 to 61.93 kg at the same distance because the objective starts rewarding heavy deliveries earlier in each route through the load-dependent emission factor.
6. **Optimisation matters against a naive baseline, with a caveat.** One dedicated depot trip per customer (diesel) would cover 789.13 km and emit 156.48 kg CO2e. The optimised diesel plan covers 66.7 percent fewer kilometres and emits 60.4 percent less. This baseline is deliberately naive and is shown for scale only. It is not a claim about savings against any real operation, which would already use some form of route planning.
7. **Heuristic quality check.** On the tiny 8-customer instance (700 kg capacity), the heuristic found a generalised cost of £173.42 in 3 routes and the exact optimum is also £173.42 in 3 routes, an optimality gap of 0.00 percent on that instance. One small instance does not prove the heuristic is optimal at 40 customers, where the true optimum is unknown. It shows the construction plus local search can reach the optimum on a case small enough to verify.

## Figures

![Diesel route map](figures/route_map_diesel.png)

![Electric route map](figures/route_map_electric.png)

![Scenario comparison](figures/scenario_comparison.png)

![Carbon price sensitivity](figures/carbon_price_sensitivity.png)

![Route loads](figures/route_loads_diesel.png)

## How to run

Requires Python 3.12 with numpy, pandas, matplotlib and seaborn.

```bash
pip install -r requirements.txt
python3 main.py
python3 -m unittest discover tests -v
```

`main.py` regenerates the synthetic data, solves both fleets, runs the carbon price sensitivity and the exact tiny-instance check, and writes:

- `data/synthetic_customers.csv`: the synthetic customer set.
- `outputs/scenario_summary.csv`, `outputs/carbon_price_sensitivity.csv`, `outputs/routes_diesel.csv`, `outputs/routes_electric.csv`, `outputs/summary.json`: numeric results.
- `figures/`: route maps and charts as titled PNG files.

The test suite checks that every customer is served exactly once, capacity is never exceeded, local search never makes the construction worse, and the heuristic is within 10 percent of the exact optimum on the tiny instance (it achieves 0.00 percent).

## Project structure

```text
main.py                  Entry point, runs all scenarios and writes outputs
streamlit_app.py         Interactive Streamlit demo
assets/                  Demo animation for this README
src/model.py             Synthetic data, vehicle profiles, cost and emissions model
src/solver.py            Clarke-Wright, local search, exact tiny-instance solver
src/plotting.py          Route maps and charts
tests/test_solver.py     Smoke tests (unittest)
data/                    Generated synthetic customers
outputs/                 CSV and JSON results
figures/                 PNG charts
STUDY-GUIDE.md           Plain-words study notes for this project
```

## Limitations

- Synthetic customers and demands. Results show how the model behaves, not what any real fleet would save.
- Straight line distances with a single road factor. Real planning needs road network distances and travel times, which vary by time of day.
- No time windows, driver hours, service times, traffic, or failed deliveries.
- No electric range, charging time or charger availability constraints, and the same payload capacity for both fleets. Battery weight can reduce electric payload in practice.
- One depot, one day, deterministic demand. No multi-day, multi-depot or stochastic planning.
- Fixed and running costs are stated assumptions with wide plausible ranges. The break-even carbon price moves a lot if the electric fixed cost premium changes.
- The load-dependent emission factor is a simple linear assumption, not a measured vehicle model.
- The heuristic has no optimality guarantee at 40 customers. The 0.00 percent gap is for one 8-customer instance only.

## What was learned

- In a CVRP with a fixed cost per route, the cheapest plan is not the shortest plan. A distance-focused version of the solver (fixed cost set to zero) produces 8 routes covering 245.95 km, which priced with the real diesel profile costs £470.51 in generalised terms. The full objective produces 7 routes covering 262.96 km at £440.87. The solver accepted 17.01 extra kilometres to save one route-day of fixed cost.
- A carbon price in the objective does not automatically change routes. With a homogeneous fleet it mostly re-prices the same plan, and only the load effect gave it any influence on stop order. Carbon price changes fleet choice at the break-even point long before it changes route shape.
- Local search needs moves that escape single-customer thinking. Relocate alone could not empty a route because the fixed cost saving only appears at the last move. Adding whole route elimination fixed a 27.5 percent optimality gap on the tiny instance and brought it to 0.00 percent.
- Writing the exact solver, even though it only works for tiny cases, is what makes the heuristic claim honest. Without it, "good routes" is an opinion.
