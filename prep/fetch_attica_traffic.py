"""Download hourly arterial traffic data for Attica (Region of Attica traffic monitoring network).

Source: data.gov.gr dataset `road_traffic_attica`, served by the legacy API at
https://old.data.gov.gr/api/v1/query/road_traffic_attica?date_from=YYYY-MM-DD&date_to=YYYY-MM-DD
(one day per request, no token required as of 2026-11-30). The new CKAN catalogue
(https://data.gov.gr/dataset/road_traffic_attica) holds only a small CSV snapshot.

Each record: deviceid, countedcars, appprocesstime (hour), road_name, road_info, average_speed.
Raw days are kept gzipped under prep/traffic_cache/attica/ (gitignored).

Usage:
  python3 prep/fetch_attica_traffic.py 2025-10-01 2025-11-30            # weekdays only
  python3 prep/fetch_attica_traffic.py 2025-10-01 2025-11-30 --all-days
"""
import argparse, datetime as dt, gzip, json, os, sys, time, urllib.request, urllib.error

API = "https://old.data.gov.gr/api/v1/query/road_traffic_attica?date_from={d}&date_to={d}"
HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "traffic_cache", "attica")


def fetch_day(day: str, retries: int = 3):
    """Return (status, records). status is 'ok', 'empty', or an error string."""
    for attempt in range(retries):
        try:
            req = urllib.request.Request(API.format(d=day), headers={"Accept": "application/json",
                                                                       "User-Agent": "athens-transit-reach-research"})
            with urllib.request.urlopen(req, timeout=180) as r:
                ctype = r.headers.get("Content-Type", "")
                body = r.read()
            if "json" not in ctype:
                return f"non-json ({ctype})", None
            recs = json.loads(body)
            if isinstance(recs, dict):  # API error object, e.g. date filter messages
                return f"api-error {recs}", None
            return ("ok" if recs else "empty"), recs
        except urllib.error.HTTPError as e:
            if e.code == 429 or e.code >= 500:
                time.sleep(10 * (attempt + 1)); continue
            return f"http {e.code}", None
        except (urllib.error.URLError, TimeoutError) as e:
            time.sleep(10 * (attempt + 1)); last = str(e)
    return f"failed {last if 'last' in dir() else ''}", None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("start"); ap.add_argument("end")
    ap.add_argument("--all-days", action="store_true", help="include weekends")
    ap.add_argument("--pause", type=float, default=1.5, help="seconds between requests")
    a = ap.parse_args()
    os.makedirs(OUT, exist_ok=True)
    d, end = dt.date.fromisoformat(a.start), dt.date.fromisoformat(a.end)
    log = open(os.path.join(OUT, "fetch_log.tsv"), "a")
    while d <= end:
        if a.all_days or d.weekday() < 5:
            path = os.path.join(OUT, f"{d}.json.gz")
            if not os.path.exists(path):
                status, recs = fetch_day(d.isoformat())
                n = len(recs) if recs else 0
                if recs:
                    with gzip.open(path, "wt", encoding="utf-8") as f:
                        json.dump(recs, f, ensure_ascii=False)
                log.write(f"{d}\t{status}\t{n}\n"); log.flush()
                print(d, status, n, file=sys.stderr)
                time.sleep(a.pause)
        d += dt.timedelta(days=1)


if __name__ == "__main__":
    main()
