"""Log the live Attiki Odos vehicle detector feed (Greek National Access Point, ODbL 1.0).

Feed: https://nap.imet.gr/attiki-odos/attiki-odos.xml, 1-minute data for ~590 detectors
(unitID, timestamp = local time at END of the minute, speed km/h, trafficFlow veh/h,
occupancy %, status 1=OK/0=malfunction). The NAP keeps no history, so we archive it.

Each poll appends compact rows to prep/traffic_cache/attiki_odos/YYYY-MM-DD.csv.gz
(gitignored). Run it in the background for several weekdays:

  python3 prep/log_attiki_odos.py            # polls every 60 s until stopped
"""
import gzip, os, re, sys, time, urllib.request

URL = "https://nap.imet.gr/attiki-odos/attiki-odos.xml"
HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "traffic_cache", "attiki_odos")
ROW = re.compile(r"<vdsData\s+([^>]*?)/?>")
ATTR = re.compile(r'(\w+)="([^"]*)"')
FIELDS = ["unitID", "timestamp", "speed", "trafficFlow", "occupancy", "status"]


def poll(last_ts):
    req = urllib.request.Request(URL, headers={"User-Agent": "athens-transit-reach-research"})
    with urllib.request.urlopen(req, timeout=50) as r:
        xml = r.read().decode("utf-8", "replace")
    rows = [dict(ATTR.findall(m)) for m in ROW.findall(xml)]
    rows = [r for r in rows if all(k in r for k in FIELDS)]
    if not rows:
        return last_ts, 0
    ts = max(r["timestamp"] for r in rows)
    if ts == last_ts:  # feed not refreshed yet
        return last_ts, 0
    os.makedirs(OUT, exist_ok=True)
    with gzip.open(os.path.join(OUT, f"{ts[:10]}.csv.gz"), "at") as f:
        for r in rows:
            f.write(",".join(r[k] for k in FIELDS) + "\n")
    return ts, len(rows)


def main():
    last = None
    while True:
        t0 = time.time()
        try:
            last, n = poll(last)
            if n:
                print(last, n, file=sys.stderr)
        except Exception as e:  # keep logging through transient failures
            print("error", e, file=sys.stderr)
        time.sleep(max(5, 60 - (time.time() - t0)))


if __name__ == "__main__":
    main()
