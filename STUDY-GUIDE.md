# Study Guide: Low-Carbon Delivery Route Optimiser

## Shortest summary to memorise

40 synthetic customers, 6,767 kg total demand, 1,000 kg vans, one depot between Leeds and Bradford. Solver built from scratch: Clarke-Wright savings to build routes, then 2-opt, relocate, swap and route elimination to improve them. Objective is generalised cost: fixed cost per route, plus distance times running cost, plus emissions times carbon price. Result: 7 routes, 262.96 km for both fleets. Diesel: £437.78 cash, 61.93 kg CO2e. Electric: £450.74 cash, 14.86 kg CO2e, which is 76.0 percent less emissions for £12.96 per day more. Break-even carbon price £275 per tonne. Heuristic matched the exact optimum on an 8-customer check, gap 0.00 percent.

One sentence version: the electric fleet is much cleaner but slightly dearer in cash terms, and no realistic carbon price alone closes the gap under my stated assumptions.

## Concepts in plain words, step by step

### 1. The vehicle routing problem

You have a depot, customers who each need a delivery of a known weight, and vans with a weight limit. Decide the routes. Every customer visited once, no van overloaded, every van returns to the depot. The capacitated version (CVRP) is the one here. It contains the travelling salesman problem (one van, no capacity limit) as a special case, so it is NP-hard: no known method guarantees the optimum quickly for large cases. That is why heuristics plus small exact checks are standard practice.

### 2. Generalised cost

Do not optimise distance alone. A route costs money three ways:

```text
generalised cost = fixed cost per route used
                 + km x running cost per km
                 + kg CO2e / 1000 x carbon price per tonne
```

The carbon term turns emissions into money so cost and carbon can be traded off in one objective. The carbon price is a dial: turn it up and cleaner options win sooner.

### 3. Clarke-Wright savings

Start with the silly plan: one van per customer. Then ask, for each pair of customers, how much distance is saved by putting them on the same route instead of two separate depot trips. Merge the pair with the biggest saving first, if capacity allows. Repeat down the sorted list. Simple, fast, usually decent, rarely optimal.

### 4. Local search

Take a complete plan and make small changes that reduce cost. Repeat until no small change helps. That final plan is a local optimum: good, but maybe not the global optimum.

- **2-opt:** inside one route, reverse a segment of stops. This untangles crossings.
- **Relocate:** move one customer from one route to a better position in another.
- **Swap:** exchange one customer in one route with one in another. Needed when both routes are full, so relocate alone is blocked by capacity.
- **Route elimination:** try to empty a whole route into the others. Needed because the fixed cost saving only arrives when the last customer leaves, so single moves look unprofitable until the end.

### 5. Exact check by subset dynamic programming

For 8 customers you can afford the truth. For every group of customers that fits in a van, try every stop order and keep the cheapest. Then choose the cheapest way to split all 8 customers into groups. Compare the heuristic against that optimum. The difference, as a percentage, is the optimality gap. Here it was 0.00 percent. It proves nothing about 40 customers, but it catches bugs and weak search moves. It caught a real weakness here: before route elimination was added, the gap on this instance was 27.5 percent.

### 6. Scenario and sensitivity analysis

Same customers, same demands, different fleet assumptions: that is the diesel versus electric scenario. Then re-solve at carbon prices from £0 to £500 per tonne: that is sensitivity analysis. The break-even carbon price is where the two generalised cost lines cross.

## Maths by hand first

### Savings formula, worked example

Depot 0, customers A and B. Distances: depot to A is 10 km, depot to B is 12 km, A to B is 5 km.

Separate trips: 10 + 10 + 12 + 12 = 44 km.
Combined route depot, A, B, depot: 10 + 5 + 12 = 27 km.
Saving: 44 - 27 = 17 km.

Formula: `s(A, B) = d(0, A) + d(0, B) - d(A, B) = 10 + 12 - 5 = 17`. Same answer. The saving is large when both customers are far from the depot but close to each other. That is the whole intuition: pair up far away neighbours.

### 2-opt idea, worked example

Route: depot, A, C, B, D, depot. Suppose A to C and B to D are long crossing legs. Reverse the segment C, B to get depot, A, B, C, D, depot. If A to B plus C to D is shorter than A to C plus B to D, keep the change. In code, every segment reversal is tried and the best improvement is kept, using generalised cost rather than distance alone.

### Generalised cost, real project numbers

Diesel base case: 7 routes, 262.96 km, 61.93 kg CO2e, carbon price £50 per tonne.

```text
fixed   = 7 x £40              = £280.00
running = 262.96 x £0.60       = £157.78
carbon  = 61.93 / 1000 x £50   = £3.10
total                          = £440.87
```

Electric base case: 7 routes, 262.96 km, 14.86 kg CO2e.

```text
fixed   = 7 x £55              = £385.00
running = 262.96 x £0.25       = £65.74
carbon  = 14.86 / 1000 x £50   = £0.74
total                          = £451.48
```

### Break-even carbon price, real project numbers

Electric costs £12.96 per day more in cash and saves 47.07 kg CO2e per day, which is 0.04707 tonnes.

```text
break-even price = extra cash cost / tonnes saved
                 = 12.96 / 0.04707
                 = £275 per tonne (approx)
```

Below £275 per tonne diesel wins on generalised cost. Above it, electric wins. Compare with the UK ETS average of about £50 per tonne and the DESNZ appraisal value of about £260 per tonne. Both sit below break-even, which is the key policy point of the project.

### Minimum routes by capacity

Total demand 6,767 kg, van capacity 1,000 kg. `ceil(6767 / 1000) = 7` routes minimum, before geography is even considered. The solver achieved 7, so capacity, not distance, set the fleet size. Average utilisation 6,767 / 7,000 = 96.7 percent.

## Shortest-form syntax to remember

```python
rng = np.random.default_rng(42)          # seeded random generator
lat = rng.uniform(53.740, 53.900, 40)    # 40 synthetic latitudes

saving = dist[0, i] + dist[0, j] - dist[i, j]   # Clarke-Wright saving
savings.sort(reverse=True)               # biggest saving first

candidate = route[:i] + route[i:j+1][::-1] + route[j+1:]   # 2-opt reversal

load = sum(demands[c - 1] for c in route)   # route load, depot is index 0
feasible = load <= vehicle.capacity_kg

carbon_cost = kg / 1000 * price_per_tonne
generalised = fixed + km * cost_per_km + carbon_cost

for order in itertools.permutations(subset):   # exact check, tiny cases only
    ...
```

Index rule to remember: depot is 0, customers are 1 to n in the distance matrix, and `demands[c - 1]` converts a customer index to its demand row.

## Likely interview questions with model answers

**Why not use OR-Tools or another library?**
I tried to install OR-Tools first and it was not available in my environment, so I implemented the heuristic from scratch. That turned out to be better for learning: every move is inspectable, and I can explain exactly why a route changed. In production I would benchmark against OR-Tools or a commercial solver, because they add metaheuristics and constraint handling that my solver does not have.

**How do you know your routes are any good?**
Two checks. First, on an 8-customer instance I solved the problem exactly by subset dynamic programming and the heuristic matched the optimum, gap 0.00 percent. Second, the 40-customer plan uses 7 routes, which equals the capacity lower bound of ceil(6,767 / 1,000), so no plan can use fewer vans. I do not claim optimality at 40 customers.

**Why did the carbon price not change the routes?**
With one vehicle type, running cost and emissions are both roughly proportional to distance, so raising the carbon price re-prices the same plan. The only route-level effect came from load-dependent emissions: between £0 and £25 per tonne, stop order changed so heavy loads were delivered earlier, cutting diesel emissions from 62.32 to 61.93 kg at the same 262.96 km. Carbon price changed fleet choice at the £275 per tonne break-even long before it changed route shape.

**Your electric fleet costs more. Is electrification a bad idea?**
Not on this evidence. It cut emissions by 76.0 percent for £12.96 per day extra on a £437.78 diesel cash cost, about 3.0 percent. The result depends on my stated fixed cost premium of £15 per van per day. If that premium falls, utilisation rises, or diesel faces clean air zone charges, electric wins on cash alone. The model is built so those assumptions can be changed and re-run.

**What are the biggest limitations?**
Synthetic customers, straight line distances with a road factor instead of a road network, no time windows or driver hours, no charging or range constraints, and cost assumptions with wide ranges. The numbers are model outputs for comparing options, not savings claims.

**How would you extend this?**
Road network distances and travel times, time windows, a mixed fleet where the solver chooses diesel or electric per route, charging constraints, and a metaheuristic such as large neighbourhood search for bigger instances. For hydrogen freight, the same structure applies with a hydrogen vehicle profile: higher fixed cost, different running cost and near-zero tailpipe emissions, which is exactly the trade-off shape this model already handles.

**Why is the cheapest plan not the shortest plan?**
Because each route carries a fixed cost. A distance-focused solve gave 8 routes and 245.95 km, generalised cost £470.51 when priced properly. The full objective gave 7 routes and 262.96 km at £440.87. Saving one route-day paid for 17.01 extra kilometres.

## Practise checklist

- [ ] Re-derive the savings formula on paper and explain why far away neighbours pair up.
- [ ] Hand-trace Clarke-Wright on 5 customers with made-up distances.
- [ ] Explain 2-opt, relocate, swap and route elimination in one sentence each.
- [ ] Recompute the diesel generalised cost and the break-even carbon price by hand from the README table.
- [ ] Change the electric fixed cost in `src/model.py` to £45, re-run `python3 main.py`, and state the new break-even price before looking at the output. Predict first, then check.
- [ ] Change the seed in `main.py`, re-run, and check whether 7 routes is still achieved and whether electric still costs more in cash terms.
- [ ] Run `python3 -m unittest discover tests -v` and explain what each of the four tests protects against.
- [ ] Explain why the exact solver stops at about 10 customers, using the growth of permutations.
- [ ] State the three biggest limitations without looking at the README.
