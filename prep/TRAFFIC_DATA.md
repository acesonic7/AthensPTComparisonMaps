# Measured traffic data for Athens: sources and status

Checked 2026-11-30. These are for calibrating the car model's speeds by road class and hour (see `FREE_KMH`, `PEAK_MULT`, `PROFILE` in `site/index.html`). Raw data is kept under `prep/traffic_cache/` (gitignored).

## A. Region of Attica arterial detectors

The Region of Attica Traffic Management Centre (ΚΔΚ) runs detectors on main arterials. Station ids are `MS…`. Most detectors are inductive loops and some are video (from a ΚΔΚ presentation, not checked).

### A1. Legacy hourly API (history, now frozen)

- Endpoint: `https://old.data.gov.gr/api/v1/query/road_traffic_attica?date_from=YYYY-MM-DD&date_to=YYYY-MM-DD`
- Access:
  - No token needed.
  - At most **one day per request**. A date filter is required: without one the API returns HTTP 400 with a JSON message.
  - Times are not accepted, only `YYYY-MM-DD`.
  - `limit`, `page` and `deviceid` are ignored, so every request returns the whole day.
  - A day is about 9,000 records, roughly 3 MB of JSON.
- Dataset metadata is at `https://old.data.gov.gr/api/v1/datasets/road_traffic_attica`. It gives `data_start_date` 2020-11-05, a last update of 2026-09-23, and null units and licence.
- Script: `prep/fetch_attica_traffic.py START END [--all-days]`.
- **Coverage** (one day sampled per month, plus probes):
  - No data before 2020-11.
  - 2020-11 to 2021-05 is partial: about 120 stations, some days.
  - From 2021-06, about 340–420 stations reporting 24 hours a day.
  - **The last day with data is 2026-09-22.** 2026-09-24 onwards is empty.
  - Some individual days are empty or partial, e.g. 2026-03-10 is empty and 2025-03-10 has only a third of the rows. Check each day before using it.

| field | meaning (as observed) |
|---|---|
| `deviceid` | station id, e.g. `MS464`; the same ids as A2 `MS` |
| `appprocesstime` | hour label, `YYYY-MM-DDTHH:00:00`, no offset. Probably local time: the slowest hours are 08 and 18. Whether it marks the start or end of the hour is unverified. |
| `countedcars` | **Not a vehicle count.** It looks like the sum of the hour's 40 ninety-second flow rates (veh/h): 93% of values are multiples of 40. **Vehicles per hour ≈ `countedcars / 40`.** This is inferred, not documented. |
| `average_speed` | km/h, the mean over the hour. Whether it is a time mean or flow-weighted is unverified. **0 together with `countedcars = 0` means no data** (about 10% of rows). |
| `road_name` | street name (Greek) |
| `road_info` | free-text position and direction, e.g. «ΚΥΡΙΟΣ ΔΡΟΜΟΣ ΜΕ ΚΑΤΕΥΘΥΝΣΗ ΚΗΦΙΣΙΑ ΠΡΙΝ ΑΠΟ ΤΗΝ ΑΓ. ΦΙΛΟΘΕΗΣ». Some stations are bus lanes («ΛΕΩΦΟΡΕΙΟΛΩΡΙΔΑ»), so exclude those from car speeds. |

The API has no coordinates. Take them from A2 by station id: 341 of the 346 ids seen on 2026-09-20 are in A2.

On 2025-11-25 (a Tuesday), the median station speed was about 47 km/h at 00–04, 31 at 08, 33–37 through the day and 28 at 18.

### A2. New live feed (coordinates, no history)

- Endpoint: `https://loader.data.gov.gr/data/attica-region-traffic-data`. It returns JSON Lines and always serves the latest snapshot.
- Docs: `https://loader.data.gov.gr/api-docs/attica-region-traffic-data/openapi.json`. No key; at most 60 requests a minute. The dataset appeared on data.gov.gr on 2026-10-20 with licence CC BY 4.0.
- About 613 stations: 604 have `latitude`/`longitude` (also UTM 34N), plus `odos` (road), `dimos` (municipality), `kat_si` (direction), `perigrafi_thesis` (the same text as A1 `road_info`) and `anichneytes` (number of detectors).
- Measurements:
  - `timestamp` is UTC, in 90-second steps.
  - `count` is a flow rate in veh/h; `occ` is occupancy in %; `speed` is in km/h.
  - `vehicle` is `all` or `bus`.
  - About 100 records have no measurement.
- Logger: `prep/log_attica_live.py` polls every 90 s and writes to `traffic_cache/attica_live/`.

### A3. Third-party archive

The Hugging Face dataset `bluerRose/attica-traffic-datalake` holds monthly Parquet files, 2020-11 to 2026-05, scraped from A1. It has no licence and no dataset card, so I'd use A1 directly.

## B. Attiki Odos vehicle detectors (motorway)

- Live feed: `https://nap.imet.gr/attiki-odos/attiki-odos.xml`, listed on data.nap.gov.gr with licence **ODbL 1.0**. The server keeps only the current file, so there is no history.
- 590 detectors update every 60 s. Each reading has `unitID`, `timestamp` (local time, **end** of the minute), `speed` (km/h), `trafficFlow` (veh/h, i.e. count×60), `occupancy` (%) and `status` (1 = OK, 0 = fault). `speed = 0` with low flow is common; treat it as no speed reading.
- Metadata:
  - The XLS on the NAP gives Device ID, description, number of lanes, X/Y in **EGSA87 / EPSG:2100**, and carriageway. Some rows have X = Y = 0.
  - The carriageway codes are `ESS_Eastbound`/`Westbound` (main line), `IWPM_*` (Imittos ring, Mesogeion, Katehaki), `EWPM_*` (Egaleo ring) and ramps.
  - There is also a 2-page PDF describing the fields.
- Logger: `prep/log_attiki_odos.py` polls every 60 s and writes to `traffic_cache/attiki_odos/`, about 4–5 MB a day.

## Limitations for calibration

- Detectors measure **spot speeds at one point**, not travel times along a street. On arterials, the delay at signals happens away from the loop, so loop speeds overstate speed along the whole street. They are best used for **relative** congestion by hour and road (the shape of `PROFILE` and the `PEAK_MULT` ratios). Use them for absolute speeds only with a correction for signal delay.
- The detectors cover motorways and main arterials only (classes 0–3). Nothing measures tertiary or residential streets.
- The hourly history stops on 2026-09-22. The live feeds started being logged on 2026-11-30, so new data builds up only while the loggers are running.

## First result: measured weekday speed ratios vs the model (`prep/traffic_profile.py`)

These use 272 weekdays (2025-09-01 to 2026-09-23) and 362 arterial stations, each matched to the most major car street in our network within 35 m. The ratio is the median hourly speed divided by the station's night free speed (85th percentile of speeds 01–05). The model figure is `1/(1+(PEAK_MULT-1)·p(h))`, link speed only.

| class (stations) | 08 | 12 | 14 | 16 | 18 | 20 |
|---|---|---|---|---|---|---|
| trunk (55), measured / model | 0.61 / 0.56 | 0.76 / 0.68 | 0.73 / 0.58 | 0.75 / 0.64 | 0.78 / 0.61 | 0.88 / 0.71 |
| primary (184) | 0.68 / 0.56 | 0.78 / 0.68 | 0.74 / 0.58 | 0.73 / 0.64 | 0.69 / 0.61 | 0.82 / 0.71 |
| secondary (46) | 0.56 / 0.59 | 0.69 / 0.70 | 0.64 / 0.61 | 0.58 / 0.67 | 0.62 / 0.65 | 0.81 / 0.74 |

- The model's morning peak at 08 matches well: secondary roads exactly, primary roads somewhat too slow.
- At midday, in the afternoon and in the evening, the model slows trunk and primary roads 10–20 points more than the sensors show. The model's 14:30 peak, its long evening shoulder and its 20:00 value are the clearest mismatches.
- Secondary roads at 16:00 are slower in the data than in the model.
- Night free speeds roughly match `FREE_KMH` for trunk, primary and secondary (61, 48, 46 km/h vs the model's 65, 45, 38). The "motorway" stations here are mostly on Kifisou or Posidonos side carriageways and ramps; Attiki Odos data will cover real motorways.
- The congestion ratios within 2.5 km of Syntagma are the same as elsewhere. Spot sensors can't see delay at traffic lights, though, so this neither confirms nor rules out the +15% centre factor.
- **Caveat:** spot speeds miss queueing at signals, so true travel-time ratios on arterials are likely somewhat lower than these. Some of the model's extra slowdown may stand for that. A few measured door-to-door travel times would settle how much.
