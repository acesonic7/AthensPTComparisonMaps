"""Log the live Region of Attica arterial detector feed (data.gov.gr `attica-region-traffic-data`, CC BY 4.0).

Feed: https://loader.data.gov.gr/data/attica-region-traffic-data  (JSON Lines, latest snapshot only,
no key; documented rate limit 30-60 requests/min). ~613 stations (MS ids, same as the legacy
`road_traffic_attica` deviceid) with latitude/longitude, 90-second count (veh/h flow rate),
occ (%), speed (km/h), vehicle ('all' or 'bus'), timestamp in UTC.

This replaced the legacy hourly API, whose data stop on 2026-09-23. It keeps no history, so we archive:
  prep/traffic_cache/attica_live/YYYY-MM-DD.csv.gz   MS,timestamp,count,occ,speed,vehicle
  prep/traffic_cache/attica_live/stations.json       latest station metadata (coordinates, road, direction)

  python3 prep/log_attica_live.py        # polls every 90 s until stopped
"""
import gzip, json, os, sys, time, urllib.request

URL = "https://loader.data.gov.gr/data/attica-region-traffic-data"
HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "traffic_cache", "attica_live")
META = ["MS", "onoma", "dimos", "odos", "kat_si", "perigrafi_thesis", "anichneytes", "latitude", "longitude"]
seen = set()  # (MS, timestamp, vehicle) already written in this run


def poll():
    req = urllib.request.Request(URL, headers={"User-Agent": "athens-transit-reach-research"})
    with urllib.request.urlopen(req, timeout=60) as r:
        lines = r.read().decode("utf-8").splitlines()
    recs = [json.loads(l) for l in lines if l.strip()]
    os.makedirs(OUT, exist_ok=True)
    stations = {r["MS"]: {k: r.get(k) for k in META} for r in recs if r.get("MS")}
    with open(os.path.join(OUT, "stations.json"), "w", encoding="utf-8") as f:
        json.dump(stations, f, ensure_ascii=False)
    new = 0
    for r in recs:
        ts = r.get("timestamp")
        if not ts or r.get("speed") is None:
            continue
        key = (r["MS"], ts, r.get("vehicle"))
        if key in seen:
            continue
        seen.add(key)
        with gzip.open(os.path.join(OUT, f"{ts[:10]}.csv.gz"), "at") as f:
            f.write(",".join(str(r.get(k, "")) for k in ["MS", "timestamp", "count", "occ", "speed", "vehicle"]) + "\n")
        new += 1
    if len(seen) > 200000:
        seen.clear()
    return len(recs), new


def main():
    while True:
        t0 = time.time()
        try:
            n, new = poll()
            print(time.strftime("%Y-%m-%dT%H:%M:%S"), n, new, file=sys.stderr)
        except Exception as e:
            print("error", e, file=sys.stderr)
        time.sleep(max(10, 90 - (time.time() - t0)))


if __name__ == "__main__":
    main()
