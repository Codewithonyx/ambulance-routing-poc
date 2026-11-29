"""
Predicting where a jam will be, not just where it is.

A look-ahead advisory is far more useful if it can say "the jam at junction C
is backing up toward you and will reach your approach in about N seconds" rather
than only reporting the jam once you are already in it. Congestion is not
random: a bottleneck makes a queue that propagates UPSTREAM as a wave whose
speed falls out of the flow-vs-density relationship of the road.

This module is a small Cell Transmission Model (Daganzo, 1994), the standard,
training-data-free way to simulate queues forming, spreading, and clearing. It:
  1. discretises one arterial into cells,
  2. drops capacity at a downstream cell for a window (an incident at a junction),
  3. watches the congestion wave travel back upstream,
  4. measures the wave's speed and predicts when it reaches the ambulance's
     approach, which is the trigger to reroute early.

Caveat: a single-lane triangular fundamental diagram with illustrative
parameters. The point is the mechanism and the predictive read-out, not
calibrated Mumbai numbers.
"""

import os
import numpy as np
import matplotlib.pyplot as plt

# Triangular fundamental diagram (SI units: metres, seconds, vehicles) --------
VF = 50 / 3.6          # free-flow speed  ~13.9 m/s
KJ = 180 / 1000        # jam density      0.18 veh/m  (180 veh/km)
QMAX = 1800 / 3600     # capacity         0.5 veh/s   (1800 veh/h)
W = QMAX / (KJ - QMAX / VF)   # backward wave speed (m/s); ~3.5 m/s = 12.5 km/h

L = 150.0              # cell length (m)
N = 20                 # cells -> 3 km corridor (START at cell 0, junction C near cell 17)
DT = 10.0              # s (satisfies VF*DT < L and W*DT < L)
STEPS = 150            # 1500 s = 25 min

INCIDENT_CELL = 17
INCIDENT_START, INCIDENT_END = 120, 480     # seconds: capacity collapses here
DEMAND = 0.45          # veh/s arriving at the upstream boundary (below capacity)

print(f"Backward congestion-wave speed from the fundamental diagram: "
      f"{W*3.6:.1f} km/h\n")


def sending(k, cap):
    return min(VF * k, cap)

def receiving(k, cap):
    return min(cap, W * (KJ - k))


k = np.zeros(N)                       # start empty-ish / free flowing
hist = np.zeros((STEPS, N))
for t in range(STEPS):
    now = t * DT
    cap = np.full(N, QMAX)
    if INCIDENT_START <= now < INCIDENT_END:
        cap[INCIDENT_CELL] = 0.12 * QMAX      # junction blocked to ~12% capacity
    # inter-cell flows
    flow = np.zeros(N + 1)
    flow[0] = min(DEMAND, receiving(k[0], cap[0]))           # upstream inflow
    for i in range(N - 1):
        flow[i + 1] = min(sending(k[i], cap[i]), receiving(k[i + 1], cap[i + 1]))
    flow[N] = sending(k[N - 1], cap[N - 1])                  # free downstream exit
    k = k + DT / L * (flow[:N] - flow[1:])
    k = np.clip(k, 0, KJ)
    hist[t] = k

# Measure the upstream congestion front and its speed ------------------------
congested = hist > (QMAX / VF) * 1.4        # density well above critical
front_cell = []
times = []
for t in range(STEPS):
    cells = np.where(congested[t])[0]
    if len(cells):
        front_cell.append(cells.min())       # most-upstream congested cell
        times.append(t * DT)

if len(front_cell) > 3:
    # fit front position (m) vs time during the growth phase
    x = np.array(times)
    y = np.array(front_cell) * L
    mask = (x >= INCIDENT_START) & (x <= INCIDENT_END)
    if mask.sum() > 2:
        slope = np.polyfit(x[mask], y[mask], 1)[0]   # m/s (negative = upstream)
        print(f"Observed wave speed (from the simulation): {abs(slope)*3.6:.1f} km/h "
              f"upstream  (theory said {W*3.6:.1f})")

    # Predictive read-out: when does the front reach the ambulance approach?
    approach_m = 1000.0     # junction A, the ambulance's approach point
    reached = [tt for tt, fc in zip(times, front_cell)
               if fc * L <= approach_m and tt >= INCIDENT_START]
    if reached:
        lead = reached[0] - INCIDENT_START
        print(f"\nPrediction: the jam front reaches the ambulance approach "
              f"(at {approach_m:.0f} m) about {lead:.0f} s after the incident.")
        print("So an advisory watching this incident could tell a driver who is "
              "still upstream to reroute BEFORE the queue arrives, not after.")

# Space-time heatmap ---------------------------------------------------------
fig, ax = plt.subplots(figsize=(10, 6))
im = ax.imshow(hist.T * 1000, aspect="auto", origin="lower", cmap="RdYlGn_r",
               extent=[0, STEPS * DT, 0, N * L], vmin=0, vmax=KJ * 1000)
cb = fig.colorbar(im, ax=ax); cb.set_label("density (veh/km)")
ax.axhline(INCIDENT_CELL * L, color="#1f5fa6", ls="--", lw=1)
ax.text(5, INCIDENT_CELL * L + 30, "incident at junction C", color="#1f5fa6", fontsize=9)
ax.axhline(1000, color="#2b2d31", ls=":", lw=1)
ax.text(5, 1030, "ambulance approach (junction A)", color="#2b2d31", fontsize=9)
ax.set_xlabel("time (s)")
ax.set_ylabel("distance along corridor (m)  —  upstream is higher")
ax.set_title("Congestion propagating upstream from a junction incident (Cell Transmission Model)")
plt.tight_layout()
_here = os.path.dirname(os.path.abspath(__file__))
plt.savefig(os.path.join(_here, "predict_result.png"), dpi=150)
print("\nSaved figure -> predict_result.png")
