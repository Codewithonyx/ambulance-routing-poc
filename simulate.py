"""
Ambulance look-ahead routing: proof of concept.

Models one congested urban corridor and compares an emergency vehicle's
travel time under three strategies:

  A. Baseline      - stays on the main arterial, sits in the jam (no rerouting info)
  B. Reroute       - congestion-aware rerouting using legal moves only (side lanes)
  C. Reroute + CF  - same, plus the legal counterflow option on a one-way final
                     approach, permitted to an emergency vehicle in an "utmost
                     emergency" under Regulation 27(3)(iv), Motor Vehicles
                     (Driving) Regulations, 2017.

IMPORTANT (honesty): the road graph here is a STYLIZED representation of a
congested arterial-plus-grid, not real OpenStreetMap geometry. Congestion is
MODELLED, not measured. Numbers are illustrative of the mechanism, not an
empirical claim about any specific Mumbai road. Swapping in a real network is
a single osmnx call (see README), which is the next step outside this sandbox.
"""

import os
import networkx as nx
import matplotlib.pyplot as plt

# ---------------------------------------------------------------------------
# 1. Network. Planar coordinates in metres. Origin -> hospital, travel eastward.
# ---------------------------------------------------------------------------
pos = {
    "START": (0, 0),      # ambulance origin (scene)
    "A": (1000, 0),       # first arterial junction (reroute branches here)
    "B": (2000, 0),       # mid arterial
    "C": (3000, 0),       # junction before hospital approach
    "HOSP": (3600, 0),    # hospital
    "D": (1000, -600),    # bylane
    "E": (2800, -600),    # bylane
    "G": (2800, -200),    # bylane rejoin, start of one-way final approach
}

# Each edge: length_m, freeflow_kmph, peak_kmph (effective speed in the jam).
# Directed. Two-way roads get both directions; the one-way gets only its legal one.
main = [
    ("START", "A", 1000, 40, 10),
    ("A", "B", 1000, 40, 6),     # worst jam
    ("B", "C", 1000, 40, 6),     # worst jam
    ("C", "HOSP", 600, 40, 12),  # jammed hospital approach (final signal)
]
bylanes = [  # narrower, moderate congestion, two-way
    ("A", "D", 600, 30, 20),
    ("D", "E", 1800, 30, 22),
    ("E", "G", 400, 30, 22),
    ("G", "C", 300, 30, 18),
]
# One-way final approach: legal flow is HOSP -> G (outbound). For an ambulance
# heading to HOSP, G -> HOSP is counterflow (allowed only under 27(3)(iv)).
oneway_legal = [("HOSP", "G", 824, 40, 25)]   # legal direction
counterflow  = ("G", "HOSP", 824, 40, 25)     # ambulance-only, utmost emergency


def t_min(length_m, kmph):
    return (length_m / 1000.0) / kmph * 60.0


def build(use_peak=True, allow_counterflow=False):
    Gr = nx.DiGraph()
    for n, (x, y) in pos.items():
        Gr.add_node(n, x=x, y=y)

    def add(u, v, L, ff, pk, two_way=True, kind="road"):
        spd = pk if use_peak else ff
        Gr.add_edge(u, v, time=t_min(L, spd), length=L, kind=kind)
        if two_way:
            Gr.add_edge(v, u, time=t_min(L, spd), length=L, kind=kind)

    for u, v, L, ff, pk in main:
        add(u, v, L, ff, pk, two_way=True, kind="arterial")
    for u, v, L, ff, pk in bylanes:
        add(u, v, L, ff, pk, two_way=True, kind="bylane")
    for u, v, L, ff, pk in oneway_legal:
        add(u, v, L, ff, pk, two_way=False, kind="oneway")
    if allow_counterflow:
        u, v, L, ff, pk = counterflow
        spd = pk if use_peak else ff
        Gr.add_edge(u, v, time=t_min(L, spd), length=L, kind="counterflow")
    return Gr


def route(Gr, force_main=False):
    if force_main:
        path = ["START", "A", "B", "C", "HOSP"]
    else:
        path = nx.shortest_path(Gr, "START", "HOSP", weight="time")
    total = sum(Gr[path[i]][path[i + 1]]["time"] for i in range(len(path) - 1))
    return path, total


# ---------------------------------------------------------------------------
# 2. Run the three strategies at peak.
# ---------------------------------------------------------------------------
G_legal = build(use_peak=True, allow_counterflow=False)
G_cf    = build(use_peak=True, allow_counterflow=True)

pA, tA = route(G_legal, force_main=True)    # baseline: stuck on arterial
pB, tB = route(G_legal)                     # congestion-aware reroute, legal only
pC, tC = route(G_cf)                        # reroute + legal counterflow

print("Strategy A  baseline (main arterial) :", " -> ".join(pA), f"= {tA:4.1f} min")
print("Strategy B  reroute (legal only)     :", " -> ".join(pB), f"= {tB:4.1f} min")
print("Strategy C  reroute + counterflow    :", " -> ".join(pC), f"= {tC:4.1f} min")
print()
print(f"Reroute vs baseline         : -{tA - tB:4.1f} min  ({(tA - tB) / tA * 100:4.1f}% faster)")
print(f"Reroute + CF vs baseline    : -{tA - tC:4.1f} min  ({(tA - tC) / tA * 100:4.1f}% faster)")
print(f"Counterflow adds over reroute: -{tB - tC:4.1f} min")

# ---------------------------------------------------------------------------
# 3. Figure.
# ---------------------------------------------------------------------------
def edges_of(path):
    return set((path[i], path[i + 1]) for i in range(len(path) - 1))

fig, ax = plt.subplots(figsize=(10, 6))

# all edges, light grey
for u, v in G_cf.edges():
    if (v, u) in G_cf.edges() and u > v:
        continue
    x1, y1 = pos[u]; x2, y2 = pos[v]
    ax.plot([x1, x2], [y1, y2], color="#d7d9dd", lw=6, solid_capstyle="round", zorder=1)

def draw_path(path, color, label, offset):
    for i in range(len(path) - 1):
        x1, y1 = pos[path[i]]; x2, y2 = pos[path[i + 1]]
        ax.plot([x1, x2 if i < len(path) - 2 else x2], [y1 + offset, y2 + offset],
                color=color, lw=3.2, solid_capstyle="round", zorder=3)
    ax.plot([], [], color=color, lw=3.2, label=label)

draw_path(pA, "#c1442e", f"A  baseline, main road      {tA:.1f} min", 70)
draw_path(pB, "#2f6f4f", f"B  reroute (legal)          {tB:.1f} min", 0)
draw_path(pC, "#1f5fa6", f"C  reroute + counterflow    {tC:.1f} min", -70)

for n, (x, y) in pos.items():
    ax.scatter([x], [y], s=120, color="#2b2d31", zorder=4)
    ax.annotate(n, (x, y), textcoords="offset points", xytext=(0, 10),
                ha="center", fontsize=9, color="#2b2d31")

ax.set_title("Ambulance corridor: travel time by routing strategy (modelled peak congestion)",
             fontsize=12)
ax.legend(loc="lower left", fontsize=10, frameon=False)
ax.set_xlabel("metres (east)")
ax.set_aspect("equal")
ax.set_yticks([])
for s in ["top", "right", "left"]:
    ax.spines[s].set_visible(False)
plt.tight_layout()
_here = os.path.dirname(os.path.abspath(__file__))
plt.savefig(os.path.join(_here, "corridor_result.png"), dpi=150)
print("\nSaved figure -> corridor_result.png")
