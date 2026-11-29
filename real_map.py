"""
Real-geometry version of the routing proof of concept.

simulate.py uses a stylized corridor. This script runs the SAME three-strategy
comparison on a REAL Mumbai road network pulled from OpenStreetMap, including
real one-way directions, so the counterflow option reflects actual streets.

RUN THIS IN YOUR OWN TERMINAL (not inside a restricted sandbox): it needs live
internet to reach OpenStreetMap's Overpass API.

    pip install osmnx networkx matplotlib
    python real_map.py

Honest scope: the geometry and one-way tags are real; the CONGESTION is still
modelled (we inflate travel time on the normal fastest route to represent a
jam). That is the honest next step up from simulate.py, short of a live feed.

If geocoding fails (name not found), the script falls back to approximate
coordinates for KEM Hospital, Parel and an origin near Dadar; edit ORIGIN_NAME
and DEST_NAME, or the fallback coords, to study a different corridor.
"""

import networkx as nx
import osmnx as ox

ORIGIN_NAME = "Dadar, Mumbai, India"
DEST_NAME = "King Edward Memorial Hospital, Parel, Mumbai, India"
ORIGIN_FALLBACK = (19.0186, 72.8426)     # (lat, lon)
DEST_FALLBACK = (18.9971, 72.8426)
JAM_FACTOR = 6.0                          # how much slower the jammed main route is
COUNTERFLOW_KMPH = 25.0                   # cautious against-flow speed (Reg 27(3)(iv))


def geocode(name, fallback):
    try:
        lat, lon = ox.geocode(name)
        print(f"  geocoded {name!r} -> ({lat:.5f}, {lon:.5f})")
        return lat, lon
    except Exception as e:
        print(f"  geocode failed for {name!r} ({e}); using fallback {fallback}")
        return fallback


def add_travel_times(G):
    """osmnx moved these to ox.routing in v2; try both so the script is version-robust."""
    try:
        G = ox.routing.add_edge_speeds(G)
        G = ox.routing.add_edge_travel_times(G)
    except AttributeError:
        G = ox.add_edge_speeds(G)
        G = ox.add_edge_travel_times(G)
    return G


def path_time(G, path):
    total = 0.0
    for u, v in zip(path[:-1], path[1:]):
        data = min(G.get_edge_data(u, v).values(), key=lambda d: d.get("travel_time", 1e9))
        total += data.get("travel_time", 0.0)
    return total / 60.0   # minutes


def main():
    print("Locating origin and destination...")
    o_lat, o_lon = geocode(ORIGIN_NAME, ORIGIN_FALLBACK)
    d_lat, d_lon = geocode(DEST_NAME, DEST_FALLBACK)

    mid = ((o_lat + d_lat) / 2, (o_lon + d_lon) / 2)
    span = ox.distance.great_circle(o_lat, o_lon, d_lat, d_lon)
    radius = span / 2 + 1500
    print(f"Downloading drive network around {mid} (radius {radius:.0f} m)...")
    G = ox.graph_from_point(mid, dist=radius, network_type="drive")
    G = add_travel_times(G)
    print(f"  network: {len(G.nodes)} nodes, {len(G.edges)} edges")

    o = ox.distance.nearest_nodes(G, o_lon, o_lat)
    d = ox.distance.nearest_nodes(G, d_lon, d_lat)

    # Strategy A: free-flow fastest route -> then declare it "jammed".
    base = nx.shortest_path(G, o, d, weight="travel_time")
    tA_free = path_time(G, base)

    # Inflate travel time on the middle 40% of that route to model a jam on it.
    Gj = G.copy()
    seg = base[int(len(base) * 0.3): int(len(base) * 0.7)]
    for u, v in zip(seg[:-1], seg[1:]):
        for k, data in Gj[u][v].items():
            data["travel_time"] = data.get("travel_time", 0.0) * JAM_FACTOR
    tA = path_time(Gj, base)                       # ambulance stuck on the jammed route

    # Strategy B: reroute on the jammed graph using legal moves only.
    pB = nx.shortest_path(Gj, o, d, weight="travel_time")
    tB = path_time(Gj, pB)

    # Strategy C: allow counterflow on one-way edges (legal in an utmost emergency).
    Gc = Gj.copy()
    added = 0
    for u, v, k, data in list(Gj.edges(keys=True, data=True)):
        oneway = data.get("oneway", False)
        if oneway in (True, "yes") and not Gc.has_edge(v, u):
            length = data.get("length", 0.0)
            Gc.add_edge(v, u, length=length,
                        travel_time=(length / 1000.0) / COUNTERFLOW_KMPH * 3600.0)
            added += 1
    pC = nx.shortest_path(Gc, o, d, weight="travel_time")
    tC = path_time(Gc, pC)
    print(f"  added {added} reverse (counterflow) edges on one-way streets")

    print("\n--- Travel time on the REAL network (modelled jam on the main route) ---")
    print(f"  free-flow main route           : {tA_free:5.1f} min")
    print(f"  A  baseline, stuck on jam      : {tA:5.1f} min")
    print(f"  B  reroute (legal)             : {tB:5.1f} min   (saved {tA - tB:4.1f})")
    print(f"  C  reroute + counterflow       : {tC:5.1f} min   (saved {tA - tC:4.1f})")

    # Map of the three routes.
    try:
        fig, ax = ox.plot_graph_routes(
            Gc, [base, pB, pC],
            route_colors=["#c1442e", "#2f6f4f", "#1f5fa6"],
            route_linewidth=3, node_size=0, bgcolor="white",
            save=True, filepath="real_map_result.png", show=False, close=True, dpi=150)
        print("\nSaved map -> real_map_result.png "
              "(red=baseline, green=reroute, blue=reroute+counterflow)")
    except Exception as e:
        print(f"\nRouting numbers are above; map plot skipped ({e}).")


if __name__ == "__main__":
    main()
