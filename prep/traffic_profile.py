"""Measured hour-by-hour speed profile by road class from Attica arterial detectors.

Inputs (see prep/TRAFFIC_DATA.md):
  prep/traffic_cache/attica/YYYY-MM-DD.json.gz   hourly legacy data (fetch_attica_traffic.py)
  prep/traffic_cache/attica_live/stations.json   station coordinates (log_attica_live.py)
  site/data/net.b64.json, site/data/meta.json    our street network

Each station is snapped to the nearest car street in our network (within SNAP_M), taking its OSM road class.
For each station: free speed = 85th percentile of hourly speeds 01:00-04:59 on weekdays; hourly speed = median
over weekdays. Speed ratio = hourly / free. These are compared, per class, with the current model's
factor 1 / (1 + (PEAK_MULT-1) * p(h)) (link speed only, junction delays and the +15% centre slowdown left out).

Writes prep/traffic_cache/profile_by_class.csv and prints a summary.
"""
import base64, glob, gzip, json, os, re, statistics as st
from collections import defaultdict
import numpy as np
from scipy.spatial import cKDTree

HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
CACHE = os.path.join(HERE, "traffic_cache")
SNAP_M = 35
CLASSES = ["motorway", "trunk", "primary", "secondary", "tertiary", "residential", "living", "pedestrian"]
FREE_KMH = [95, 65, 45, 38, 32, 25, 12, 0]
PEAK_MULT = [1.7, 1.8, 1.8, 1.7, 1.5, 1.3, 1.1, 1]
PROFILE = [[0,.05],[5,.05],[6,.15],[6.5,.3],[7,.55],[7.5,.85],[8,1],[9,.95],[9.5,.8],[10,.6],[11,.55],[12.5,.6],[13.5,.75],[14.5,.9],[15.5,.85],[16.5,.7],[17.5,.75],[19,.8],[20,.6],[21,.4],[22,.25],[23,.15],[24.5,.05]]


def p_of(h):  # congestion share at clock hour h (float), as congestion() in index.html
    if h < PROFILE[0][0]: return PROFILE[0][1]
    for (h0, p0), (h1, p1) in zip(PROFILE, PROFILE[1:]):
        if h0 <= h <= h1: return p0 + (p1 - p0) * (h - h0) / (h1 - h0)
    return PROFILE[-1][1]


def load_net():
    b = base64.b64decode(json.load(open(os.path.join(ROOT, "site/data/net.b64.json"))))
    N, E, P = np.frombuffer(b, np.uint32, 3, 0); o = 12
    xy = np.frombuffer(b, np.float32, 2 * N, o).reshape(-1, 2); o += 8 * N
    u = np.frombuffer(b, np.uint32, E, o); o += 4 * E
    v = np.frombuffer(b, np.uint32, E, o); o += 4 * E
    o += 4 * E  # len
    off = np.frombuffer(b, np.uint32, E + 1, o); o += 4 * (E + 1)
    pts = np.frombuffer(b, np.float32, 2 * P, o).reshape(-1, 2); o += 8 * P
    cls = np.frombuffer(b, np.uint8, E, o)
    return xy, u, v, off, pts, cls


def edge_samples(xy, u, v, off, pts, edges, step=15.0):
    """Points every ~step metres along each edge (nodes + intermediate vertices), with their edge index."""
    P, Eidx = [], []
    for e in edges:
        line = np.vstack([xy[u[e]], pts[off[e]:off[e + 1]], xy[v[e]]])
        for a, b in zip(line[:-1], line[1:]):
            n = max(1, int(np.hypot(*(b - a)) // step))
            t = np.arange(n + 1)[:, None] / n
            P.append(a + (b - a) * t); Eidx.append(np.full(n + 1, e))
    return np.vstack(P), np.concatenate(Eidx)


def main():
    meta = json.load(open(os.path.join(ROOT, "site/data/meta.json")))
    lat0, lon0, mlat, mlon = meta["lat0"], meta["lon0"], meta["mPerDegLat"], meta["mPerDegLon"]
    xy, u, v, off, pts, cls = load_net()
    car = np.where(cls <= 5)[0]
    sp_pts, sp_e = edge_samples(xy, u, v, off, pts, car)
    tree = cKDTree(sp_pts)

    stations = json.load(open(os.path.join(CACHE, "attica_live", "stations.json")))
    snap = {}
    for ms, s in stations.items():
        if not s.get("latitude"): continue
        x = (s["longitude"] - lon0) * mlon; y = (s["latitude"] - lat0) * mlat
        idx = tree.query_ball_point([x, y], SNAP_M)
        if not idx: continue
        # detectors sit on main roads: take the most major class within SNAP_M
        c = int(min(cls[sp_e[idx]]))
        snap[ms] = (c, float(np.hypot(x, y)), 0.0)

    # hourly speeds per station, weekdays only (the cache holds weekdays)
    sp = defaultdict(lambda: defaultdict(list)); bus = set(); ndays = 0
    for f in sorted(glob.glob(os.path.join(CACHE, "attica", "*.json.gz"))):
        ndays += 1
        for r in json.load(gzip.open(f, "rt", encoding="utf-8")):
            if "ΛΕΩΦΟΡΕΙΟΛΩΡΙΔΑ" in (r.get("road_info") or ""): bus.add(r["deviceid"]); continue
            v, c = r.get("average_speed"), r.get("countedcars") or 0
            if not v or c <= 0: continue
            sp[r["deviceid"]][int(r["appprocesstime"][11:13])].append(v)

    rows = []  # per station: class, dist to Syntagma, free, ratios by hour
    for ms, byh in sp.items():
        if ms not in snap or ms in bus: continue
        night = [v for h in range(1, 5) for v in byh.get(h, [])]
        if len(night) < 50: continue
        free = float(np.percentile(night, 85))
        ratios = {h: st.median(byh[h]) / free for h in range(24) if len(byh.get(h, [])) >= 30}
        if len(ratios) < 24: continue
        rows.append((ms, *snap[ms], free, ratios))

    print(f"weekdays: {ndays}; stations with data: {len(sp)}; bus-lane stations dropped: {len(bus)}; "
          f"snapped within {SNAP_M} m and complete: {len(rows)}")
    out = open(os.path.join(CACHE, "profile_by_class.csv"), "w")
    out.write("class,n_stations,free_kmh_median,model_free_kmh," + ",".join(f"r{h:02d}" for h in range(24))
              + "," + ",".join(f"m{h:02d}" for h in range(24)) + "\n")
    for c in range(6):
        R = [r for r in rows if r[1] == c]
        if not R: continue
        free = st.median(r[4] for r in R)
        meas = [st.median(r[5][h] for r in R) for h in range(24)]
        model = [1 / (1 + (PEAK_MULT[c] - 1) * p_of(h + 0.5)) for h in range(24)]
        out.write(f"{CLASSES[c]},{len(R)},{free:.1f},{FREE_KMH[c]}," + ",".join(f"{v:.3f}" for v in meas)
                  + "," + ",".join(f"{v:.3f}" for v in model) + "\n")
        print(f"\n{CLASSES[c]}: {len(R)} stations, night free speed median {free:.0f} km/h (model {FREE_KMH[c]})")
        print("  hour      " + " ".join(f"{h:>4}" for h in range(0, 24, 2)))
        print("  measured  " + " ".join(f"{meas[h]:4.2f}" for h in range(0, 24, 2)))
        print("  model     " + " ".join(f"{model[h]:4.2f}" for h in range(0, 24, 2)))
    core = [r for r in rows if r[2] < 2500]; rest = [r for r in rows if r[2] >= 2500 and r[1] in {2, 3}]
    if core and rest:
        f = lambda R, h: st.median(r[5][h] for r in R)
        print(f"\ncentre (<2.5 km, {len(core)} stations) vs primary/secondary elsewhere ({len(rest)}): "
              + " ".join(f"{h}h {f(core, h):.2f}/{f(rest, h):.2f}" for h in (3, 8, 13, 18)))


if __name__ == "__main__":
    main()
