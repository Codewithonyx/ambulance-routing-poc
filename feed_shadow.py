"""
Shadow-mode advisory with an unreliable traffic feed.

This is the systems core of the project. A look-ahead advisory is only as good
as the traffic data it runs on, and real feeds are messy: updates arrive late
(stale), out of order, or not at all (dropped). An advisory that blindly trusts
the last packet it received can tell an ambulance to make a strong maneuver
(like a counterflow) on the basis of a jam that has already cleared.

Two advisors run against a known ground truth:

  NAIVE   - trusts whatever update arrived most recently.
  GUARDED - orders updates by when they were MEASURED (not when they arrived),
            so it discards stale / out-of-order packets, and WITHHOLDS any
            recommendation when its freshest data is older than a limit.

Shadow mode: neither controls anything. Each only logs what it WOULD advise,
scored against the truth. The design point is that the guarded advisor avoids
unsafe calls, at the honest cost of withholding when it is not sure.

Two feed faults are injected deliberately so the demonstration is reproducible:
  1. a sensor OUTAGE (no fresh data for a stretch) -> guarded must withhold;
  2. one out-of-order GHOST packet, measured deep in the jam but arriving after
     the jam clears -> the classic trap that fools a naive advisor.

Caveat: ground truth and the feed faults are modelled, not measured.
"""

import os
import random

random.seed(7)

T = 180
JAM_SPEED, FREE_SPEED = 6, 30
JAM_THRESHOLD = 10          # <= this km/h means "jammed, reroute warranted"
FRESHNESS_LIMIT = 20        # seconds; older than this, guarded will not advise

def true_speed(t):
    return JAM_SPEED if 40 <= t < 130 else FREE_SPEED

# ---------------------------------------------------------------------------
# Feed construction.
# ---------------------------------------------------------------------------
P_DROP = 0.15
OUTAGE = range(95, 131)      # fault 1: sensor produces nothing in this window
arrivals = []                # (arrival_time, measured_ts, speed)
for t in range(T):
    if t in OUTAGE:
        continue
    if random.random() < P_DROP:
        continue
    latency = random.choice([0, 1, 2, 2, 3, 4, 6])
    arrivals.append((t + latency, t, true_speed(t)))
arrivals.append((137, 120, JAM_SPEED))   # fault 2: out-of-order GHOST (jam, arrives post-clear)
arrivals.sort(key=lambda a: a[0])

# ---------------------------------------------------------------------------
# Run both advisors tick by tick.
# ---------------------------------------------------------------------------
def fresh_run(record_beliefs=False):
    naive = {"speed": None, "mts": None}
    guard = {"speed": None, "mts": None}
    idx = 0
    sc = {"nwrong": 0, "nphantom": 0, "gwrong": 0, "gphantom": 0, "gwithheld": 0, "ev": 0}
    logs, beliefs = [], []
    for now in range(T):
        while idx < len(arrivals) and arrivals[idx][0] <= now:
            _, m, spd = arrivals[idx]; idx += 1
            naive["speed"], naive["mts"] = spd, m                     # trusts last arrival
            if guard["mts"] is None or m > guard["mts"]:              # keep freshest by measure time
                guard["speed"], guard["mts"] = spd, m
        if record_beliefs:
            age0 = None if guard["mts"] is None else now - guard["mts"]
            beliefs.append((naive["speed"], guard["speed"], age0))
        if naive["speed"] is None:
            continue
        truth = true_speed(now) <= JAM_THRESHOLD
        sc["ev"] += 1

        n_adv = naive["speed"] <= JAM_THRESHOLD
        if n_adv != truth:
            sc["nwrong"] += 1
            if n_adv and not truth:
                sc["nphantom"] += 1

        age = now - guard["mts"]
        if age > FRESHNESS_LIMIT:
            sc["gwithheld"] += 1
            decision, g_adv = f"WITHHOLD (data {age}s old)", None
        else:
            g_adv = guard["speed"] <= JAM_THRESHOLD
            decision = "ADVISE reroute" if g_adv else "no action"
            if g_adv != truth:
                sc["gwrong"] += 1
                if g_adv and not truth:
                    sc["gphantom"] += 1

        diverge = (g_adv is None and n_adv) or (g_adv is not None and g_adv != n_adv)
        if now % 15 == 0 or "WITHHOLD" in decision or diverge:
            logs.append(
                f"t={now:3d}s truth={'JAM ' if truth else 'free'} | "
                f"naive={naive['speed']:2d}->{'ADVISE' if n_adv else 'none  '} | "
                f"guard={guard['speed']:2d} age={age:2d}s -> {decision}"
                + ("   <-- divergence" if diverge else ""))
    return sc, logs, beliefs

sc, logs, _ = fresh_run()
print("\n".join(logs))
print("\n--- Summary over", sc["ev"], "evaluated ticks ---")
print(f"NAIVE   wrong: {sc['nwrong']:3d}   unsafe phantom advises: {sc['nphantom']}")
print(f"GUARDED wrong: {sc['gwrong']:3d}   unsafe phantom advises: {sc['gphantom']}   "
      f"withheld on stale data: {sc['gwithheld']}")
print("\nRead-out: the guarded advisor issues no phantom maneuver on the out-of-order")
print("ghost packet, and withholds during the sensor outage instead of guessing.")

# ---------------------------------------------------------------------------
# Figure.
# ---------------------------------------------------------------------------
import matplotlib.pyplot as plt
_, _, beliefs = fresh_run(record_beliefs=True)
ts = list(range(T))
truth = [true_speed(t) for t in ts]
nb = [b[0] for b in beliefs]
gb = [b[1] for b in beliefs]
age = [b[2] for b in beliefs]

fig, ax = plt.subplots(figsize=(11, 5))
ax.plot(ts, truth, color="#2b2d31", lw=2.6, label="true speed")
ax.plot(ts, nb, color="#c1442e", lw=1.6, drawstyle="steps-post", label="naive belief")
ax.plot(ts, gb, color="#1f5fa6", lw=1.6, drawstyle="steps-post", label="guarded belief")
ax.axhline(JAM_THRESHOLD, color="#999", ls="--", lw=1, label="jam threshold")
for now in ts:
    if age[now] is not None and age[now] > FRESHNESS_LIMIT:
        ax.axvspan(now, now + 1, color="#1f5fa6", alpha=0.10)
ax.axvline(137, color="#c1442e", ls=":", lw=1.2)
ax.annotate("out-of-order ghost\n(naive flips, guard ignores)", xy=(137, 6),
            xytext=(140, 15), fontsize=8, color="#c1442e",
            arrowprops=dict(arrowstyle="->", color="#c1442e"))
ax.annotate("sensor outage\nguard withholds (shaded)", xy=(112, 28),
            xytext=(60, 20), fontsize=8, color="#1f5fa6")
ax.set_xlabel("time (s)")
ax.set_ylabel("segment speed (km/h)")
ax.set_title("Shadow-mode advisory on an unreliable feed")
ax.legend(frameon=False, fontsize=9, loc="center right")
for s in ["top", "right"]:
    ax.spines[s].set_visible(False)
plt.tight_layout()
_here = os.path.dirname(os.path.abspath(__file__))
plt.savefig(os.path.join(_here, "feed_shadow_result.png"), dpi=150)
print("\nSaved figure -> feed_shadow_result.png")
