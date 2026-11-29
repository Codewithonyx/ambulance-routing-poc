"""
Robustness sweep for the ambulance look-ahead routing proof of concept.

simulate.py reports the three strategies at ONE modelled congestion level.
A fair reviewer will ask: did you just pick a convenient jam? This script
answers that by sweeping the main-arterial jam speed across a wide range and
showing how the time saved by rerouting (and by the legal counterflow option)
changes with congestion.

The honest point it makes: the benefit is not a single cherry-picked number.
It is zero when traffic is light (the main road is already fastest) and grows
as the jam worsens. That relationship is the real finding.

Same caveats as simulate.py: stylized network, modelled congestion, not OSM
data and not measured traffic.
"""

import os
import networkx as nx
import matplotlib.pyplot as plt

# Same stylized corridor as simulate.py -------------------------------------
pos = {
    "START": (0, 0), "A": (1000, 0), "B": (2000, 0), "C": (3000, 0),
    "HOSP": (3600, 0), "D": (1000, -600), "E": (2800, -600), "G": (2800, -200),
}
main = [("START", "A", 1000), ("A", "B", 1000), ("B", "C", 1000), ("C", "HOSP", 600)]
bylanes = [("A", "D", 600, 22), ("D", "E", 1800, 22), ("E", "G", 400, 22), ("G", "C", 300, 18)]
oneway_legal = [("HOSP", "G", 824, 25)]
counterflow = ("G", "HOSP", 824, 25)


def t_min(length_m, kmph):
    return (length_m / 1000.0) / kmph * 60.0


def build(main_peak_kmph, allow_counterflow=False):
    """main_peak_kmph is the jam severity knob: lower = worse jam on the arterial."""
    Gr = nx.DiGraph()
    for n in pos:
        Gr.add_node(n)
    for u, v, L in main:                       # arterial, speed = the knob
        Gr.add_edge(u, v, time=t_min(L, main_peak_kmph))
        Gr.add_edge(v, u, time=t_min(L, main_peak_kmph))
    for u, v, L, spd in bylanes:               # side lanes, held fixed
        Gr.add_edge(u, v, time=t_min(L, spd))
        Gr.add_edge(v, u, time=t_min(L, spd))
    for u, v, L, spd in oneway_legal:          # legal one-way direction only
        Gr.add_edge(u, v, time=t_min(L, spd))
    if allow_counterflow:
        u, v, L, spd = counterflow
        Gr.add_edge(u, v, time=t_min(L, spd))
    return Gr


def times(main_peak):
    Gl = build(main_peak, allow_counterflow=False)
    Gc = build(main_peak, allow_counterflow=True)
    main_path = ["START", "A", "B", "C", "HOSP"]
    tA = sum(Gl[main_path[i]][main_path[i + 1]]["time"] for i in range(len(main_path) - 1))
    tB = nx.shortest_path_length(Gl, "START", "HOSP", weight="time")
    tC = nx.shortest_path_length(Gc, "START", "HOSP", weight="time")
    return tA, tB, tC


# Sweep ----------------------------------------------------------------------
speeds = list(range(4, 41, 2))      # 4 to 40 km/h main-arterial jam speed
A, B, C = [], [], []
print(f"{'jam km/h':>8} {'baseline':>9} {'reroute':>8} {'+counter':>9} "
      f"{'saved B':>8} {'saved C':>8}")
for s in speeds:
    tA, tB, tC = times(s)
    A.append(tA); B.append(tB); C.append(tC)
    print(f"{s:8d} {tA:9.1f} {tB:8.1f} {tC:9.1f} {tA - tB:8.1f} {tA - tC:8.1f}")

# Figure ---------------------------------------------------------------------
fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12, 5))

ax1.plot(speeds, A, "o-", color="#c1442e", label="A  baseline (main road)")
ax1.plot(speeds, B, "o-", color="#2f6f4f", label="B  reroute (legal)")
ax1.plot(speeds, C, "o-", color="#1f5fa6", label="C  reroute + counterflow")
ax1.set_xlabel("main-arterial speed (km/h)  —  lower means worse jam")
ax1.set_ylabel("corridor travel time (min)")
ax1.set_title("Travel time vs congestion")
ax1.invert_xaxis()   # worse jam on the right
ax1.legend(frameon=False, fontsize=9)

savedB = [a - b for a, b in zip(A, B)]
savedC = [a - c for a, c in zip(A, C)]
ax2.plot(speeds, savedB, "o-", color="#2f6f4f", label="saved by reroute")
ax2.plot(speeds, savedC, "o-", color="#1f5fa6", label="saved by reroute + counterflow")
ax2.axhline(0, color="#999", lw=0.8)
ax2.set_xlabel("main-arterial speed (km/h)  —  lower means worse jam")
ax2.set_ylabel("minutes saved vs baseline")
ax2.set_title("Benefit grows with congestion")
ax2.invert_xaxis()
ax2.legend(frameon=False, fontsize=9)

plt.tight_layout()
_here = os.path.dirname(os.path.abspath(__file__))
plt.savefig(os.path.join(_here, "robustness_result.png"), dpi=150)
print("\nSaved figure -> robustness_result.png")
