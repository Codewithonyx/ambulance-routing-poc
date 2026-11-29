# Ambulance look-ahead routing — proof of concept

A small, honest model of a problem I keep seeing in Mumbai: an ambulance sits
in a jam on the main road while a faster path exists, either through side lanes
or, in a genuine emergency, briefly against the flow of a one-way approach that
the law already permits.

This repo is **not a finished system**. It is a proof of concept for a routing
idea I am developing, built to quantify the *mechanism* and expose the real
engineering problem underneath it.

## Background: what is known, and the gap

Most research on speeding up ambulances targets **signal preemption** (turning
lights green for an approaching emergency vehicle), and real field deployments,
not just simulations, report meaningful gains: Houston measured a 16 to 23
percent cut in emergency-vehicle travel time across 22 intersections, San Jose's
centralized system cut 5 to 7 seconds per intersection (one trip fell from 8:38
to 6:51), and Florida's Seminole County reported about 90 seconds saved per
response. Simulation studies claim more, in the 43 to 62 percent range.

Two things are far less studied, and they are where this project sits:
1. a **driver-facing look-ahead advisory** that reroutes around congestion,
   rather than only clearing signals along a fixed route;
2. the **legal counterflow** maneuver, which Indian law explicitly permits to an
   emergency vehicle in an utmost emergency (Regulation 27(3)(iv), below).

Preemption also carries a known cost: it can worsen cross-traffic congestion
before flow recovers. A rerouting advisory touches no other signals, so it
avoids that side effect.

## Repository contents

| File | What it does |
|---|---|
| `simulate.py` | The mechanism: three routing strategies on a stylized corridor |
| `robustness.py` | Sweeps congestion levels; shows the benefit is not cherry-picked |
| `feed_shadow.py` | Shadow-mode advisor that survives a stale / out-of-order / dropped feed |
| `predict.py` | Cell Transmission Model predicting how a jam propagates upstream |
| `real_map.py` | The same comparison on a real OpenStreetMap network of Mumbai |

## What it does

Models one congested corridor (origin → hospital) and compares an emergency
vehicle's travel time under three strategies:

| Strategy | Description | Travel time (modelled peak) |
|---|---|---|
| A. Baseline | Stays on the main arterial, sits in the jam | **29.0 min** |
| B. Reroute | Congestion-aware rerouting, legal moves only | **17.8 min** (38.6% faster) |
| C. Reroute + counterflow | B, plus the legal counterflow option on a one-way final approach | **15.8 min** (45.6% faster) |

Run it:

```bash
pip install networkx matplotlib
python simulate.py
```

![result](corridor_result.png)

## Robustness: does the benefit depend on a convenient jam?

`simulate.py` reports one congestion level. `robustness.py` sweeps the
main-arterial jam speed from light to severe and plots how the time saved
changes. Run it with `python robustness.py`.

The honest result (see `robustness_result.png`): when traffic is light the
reroute saves nothing, because the main road is already fastest. As the jam
worsens the benefit grows steadily, reaching roughly 20 minutes saved by
rerouting and 29 by rerouting plus the legal counterflow at a severe crawl
(4 km/h). The finding is the *relationship*, not any single number.

![robustness](robustness_result.png)

## Shadow mode: surviving a messy data feed

`feed_shadow.py` is the systems core. A look-ahead advisory is only as good as
its traffic feed, and real feeds deliver updates late, out of order, or not at
all. Run it with `python feed_shadow.py`.

It runs two advisors against a known ground truth. A **naive** one trusts
whatever packet arrived last. A **guarded** one orders updates by when they were
*measured*, discards stale and out-of-order packets, and withholds any
recommendation when its freshest data is older than a limit. Neither controls
anything; each only logs what it *would* advise (hence "shadow mode").

Two faults are injected so the result is reproducible: a sensor outage, and one
out-of-order "ghost" packet measured during the jam but arriving after the jam
clears. In a representative run the naive advisor issues 5 unsafe phantom
reroutes (including one triggered by the ghost); the guarded advisor issues
zero, withholding through the outage instead of guessing.

![shadow mode](feed_shadow_result.png)

The honest tradeoff: the guard is not free. It withholds during the outage even
though a jam is genuinely present, so it misses some real detections to avoid
ever acting on bad data. For an emergency advisory that is the right bias:
never send the ambulance the wrong way on a stale reading.

## Predicting the jam, not just reporting it

`predict.py` upgrades the advisory from reactive to predictive with a small
Cell Transmission Model (Daganzo, 1994), the standard training-data-free way to
simulate how queues form, spread, and clear. Run it with `python predict.py`.

A junction suffers a capacity drop (an incident), and the model shows the queue
propagating *upstream* as a wave. The wave speed is not tuned: it falls out of
the road's flow-vs-density relationship. In this run the simulated wave travels
upstream at 12.4 km/h, matching the 12.5 km/h the fundamental diagram predicts,
which is a check that the model behaves like real traffic theory rather than an
arbitrary animation.

The payoff is the predictive read-out: the model estimates when the congestion
front will reach the ambulance's approach, so an advisory could tell a driver
who is still upstream to reroute *before* the queue arrives, not after.

![prediction](predict_result.png)

Why this and not a neural network: data-driven forecasters (spatiotemporal
graph networks) are powerful but need a dense sensor history that this project
does not have. The CTM needs none, is explainable, and is the right first tool.

## Legal basis for the counterflow option

Regulation 27, Motor Vehicles (Driving) Regulations, 2017:

- **27(2):** an emergency vehicle with its siren and flasher on has right of way
  over all other vehicles.
- **27(3):** in a case of *utmost emergency* (such as saving a human life), the
  driver may, with utmost care and caution, cross a red light, exceed the speed
  limit, use the hard shoulder, and **drive in either direction on a No Entry or
  One Way street** (clause iv).

So strategy C is not a hack. It models a maneuver the law already allows, and
the model only offers it when the trip qualifies as an utmost emergency.

## What this is NOT (limitations I am not hiding)

- The road graph is a **stylized** arterial-plus-grid, not real OpenStreetMap
  geometry. Node positions are illustrative.
- Congestion is **modelled** with fixed peak speeds, **not measured**. These
  numbers show how the mechanism behaves, not what any specific Mumbai road does.
- No real ambulance data. The time cost of congestion is assumed, not observed.
- The hard safety problem (knowing the oncoming lane is actually clear far
  enough ahead to use it) is **not** solved here. That is the core of the real
  research, not this demo.

## The real engineering problem (what the next version tackles)

The idea is a **shadow-mode look-ahead advisory**: it watches the driver's
position and a live traffic feed, computes what it *would* advise, and logs that
against the route actually taken, telling the driver nothing. That design is
where the hard distributed-systems questions live:

- traffic data that is **stale**, arrives **out of order**, or **drops** entirely;
- deciding when the look-ahead is confident enough to be worth surfacing;
- never issuing an unsafe or illegal recommendation.

## Real geometry: a real Mumbai corridor

`real_map.py` runs the same three-strategy comparison on a real OpenStreetMap
network (default: an origin near Dadar to KEM Hospital, Parel), using real road
geometry and real one-way directions, so the counterflow option reflects actual
streets. Run it in a terminal with internet:

```bash
pip install osmnx networkx matplotlib
python real_map.py
```

It geocodes the origin and destination, downloads the drive network, models a
jam on the normal fastest route, and compares baseline, legal reroute, and
reroute-plus-counterflow, then saves `real_map_result.png`. Edit `ORIGIN_NAME`
and `DEST_NAME` to study a different corridor.

A representative run (an origin near Dadar to KEM Hospital, Parel: 2,521 nodes,
5,516 edges, with 1,497 one-way segments where the counterflow applies):

| Strategy | Travel time (modelled jam) |
|---|---|
| Baseline, stuck on the jammed route | **12.8 min** |
| Reroute (legal moves only) | **6.8 min** (saved 6.0) |
| Reroute + legal counterflow | **5.1 min** (saved 7.7) |

![real map](real_map_result.png)

Note: strategy C can come in faster than even the free-flow normal route,
because an emergency vehicle has access to counterflow shortcuts ordinary
traffic does not. Treat the numbers as directional, since the jam is modelled.

Honest scope: the geometry and one-way tags are real; the congestion is still
modelled (travel time inflated on the normal route), which is the honest step up
from the stylized `simulate.py`, short of a live traffic feed.
