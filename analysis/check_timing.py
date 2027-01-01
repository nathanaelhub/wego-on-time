"""Is the time read off the path right? A test on passes where the answer is known.

Takes drive-throughs that do have a report within 100 m of the stop, hides that report, and
compares the time the path gives with the time the report gave. No delays are read.

    uv run python analysis/check_timing.py GTFS.zip positions.csv.gz [...]
"""

import sys
from pathlib import Path

from wego_on_time import arrivals, schedule
from wego_on_time.arrivals import MAX_GAP, NEAR, metres, on_path


def main(gtfs, files):
    s = schedule.load(Path(gtfs))
    to_report, to_old, hidden, lost = [], [], 0, 0
    for f in files:
        for (trip_id, _), pings in arrivals.read_positions(Path(f)).items():
            trip = s.trips.get(trip_id)
            if not trip:
                continue
            p = sorted({x.ts: x for x in pings}.values(), key=lambda x: x.ts)
            for st in trip.stops[1:-1]:
                lat, lon, _ = s.stops[st.stop_id]
                near = [metres(x.lat, x.lon, lat, lon) < NEAR for x in p]
                for k in range(1, len(p) - 1):
                    if near[k] and not near[k - 1] and not near[k + 1] and p[k + 1].ts - p[k - 1].ts <= MAX_GAP:
                        hidden += 1
                        q = on_path(p[k - 1], p[k + 1], lat, lon)
                        if q is None:
                            lost += 1
                            continue
                        to_report.append(q.ts - p[k].ts)
                        to_old.append(q.ts - round((p[k].ts + p[k + 1].ts) / 2))
    print(f"{hidden} hidden reports; the path still finds the stop for {1 - lost / hidden:.1%}")
    for name, d in (("against the hidden report", to_report), ("against the old scorer's time", to_old)):
        d.sort()
        n = len(d)
        print(f"{name}: median {d[n // 2]:+d} s, middle 90% {d[int(.05 * n)]:+d} to {d[int(.95 * n)]:+d} s, "
              f"within 15 s {sum(abs(x) <= 15 for x in d) / n:.1%}, within 30 s {sum(abs(x) <= 30 for x in d) / n:.1%}")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2:])
