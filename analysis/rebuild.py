"""Score saved shifts again from their raw GPS, into an empty data folder.

`wego process` keeps the first observation of a departure, so it can't correct one that an
older version of the scorer got wrong. This starts clean instead.

    uv run python analysis/rebuild.py --gtfs DIR --out DIR [--from 20261202] [--to 20261230] RAW_DIR [...]

RAW_DIR holds one folder per shift with positions.csv.gz (the workflow's artifacts). --gtfs
holds the schedules, named by version (first 12 characters of the zip's sha256). Each shift is
scored with the schedule that data/schedule_version.txt recorded at the time.
"""

import argparse
import json
from concurrent.futures import ProcessPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

from wego_on_time import arrivals, schedule

# when data/schedule_version.txt first recorded each version (UTC, end of the shift that did)
VERSIONS = [("2026-11-09T22:51", "5cdf6f79ce77"), ("2026-11-17T01:52", "7e6c57f7f20b"),
            ("2026-12-10T16:50", "80b67b1b52a2"), ("2026-12-22T01:08", "b6ac25a244f5")]
loaded = {}


def version(end: int) -> str:
    at = datetime.fromtimestamp(end + 300, timezone.utc).strftime("%Y-%m-%dT%H:%M")  # scoring follows within minutes
    return [v for since, v in VERSIONS if since <= at][-1]


def shift(job):
    path, gtfs = job
    pings = arrivals.read_positions(path)
    times = [p.ts for ps in pings.values() for p in ps]
    v = version(max(times))
    if v not in loaded:
        loaded[v] = schedule.load(gtfs / f"{v}.zip")
        assert loaded[v].version == v, f"{v}.zip is not that version"
    return min(times), path.parent.name, v, arrivals.events(loaded[v], path)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("raw", type=Path, nargs="+")
    ap.add_argument("--gtfs", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--from", dest="first", default="00000000")
    ap.add_argument("--to", dest="last", default="99999999")
    a = ap.parse_args()
    paths = {p.parent.name: p for d in a.raw for p in sorted(d.glob("*/positions.csv.gz"))}  # one copy of each shift
    with ProcessPoolExecutor(3) as pool:
        shifts = sorted(pool.map(shift, [(p, a.gtfs) for p in paths.values()], chunksize=4), key=lambda s: s[0])
    events = [e for s in shifts for e in s[3] if a.first <= e.service_date <= a.last]
    if (a.out / "arrivals").exists() and any((a.out / "arrivals").iterdir()):
        raise SystemExit(f"{a.out}/arrivals isn't empty")
    arrivals.write(events, a.out / "arrivals")
    using = {}
    for _, _, v, evts in shifts:  # the schedule of the first shift that saw a day counts its trips, as in cli.process
        for d in {e.service_date for e in evts}:
            using.setdefault(d, v)
    counts = {}
    for d, v in sorted(using.items()):
        if a.first <= d <= a.last:
            loaded.setdefault(v, None)
            loaded[v] = loaded[v] or schedule.load(a.gtfs / f"{v}.zip")
            counts[d] = len(loaded[v].scheduled_trips(d))
    (a.out / "scheduled_trips.json").write_text(json.dumps(counts, indent=1) + "\n", encoding="utf-8")
    print(f"{len(shifts)} shifts, {len(events):,} events before merging, {len(counts)} days")


if __name__ == "__main__":
    main()
