"""The figures in the README's Findings, following docs/findings-plan.md.

    uv run python analysis/findings.py --gtfs DIR --old DIR [--data data/arrivals] [--json out.json]

--old is the same window scored by the old scorer (data/arrivals as of commit 2ffda2c).
"""

import argparse
import csv
import json
import math
from collections import defaultdict
from pathlib import Path

from wego_on_time import arrivals, report, schedule
from wego_on_time.report import T95, period, status

HERE = Path(__file__).parent
FIRST, LAST, HALF = "20261202", "20261230", "20261216"  # second half starts on HALF
VERSIONS = [("20261202", "7e6c57f7f20b"), ("20261210", "80b67b1b52a2"), ("20261222", "b6ac25a244f5")]


def ok(r):
    return status(r["delay"], kind=r["kind"]) == "on_time"


def share(rows):
    return sum(map(ok, rows)) / len(rows) if rows else None


def spread(full, parts):
    """95% range by leaving out one service day at a time."""
    d = len(parts)
    v = d - 1
    t = T95[v - 1] if v <= len(T95) else 1.96 + (1.96**3 + 1.96) / (4 * v)
    m = sum(parts) / d
    half = t * math.sqrt((d - 1) / d * sum((x - m) ** 2 for x in parts))
    return full - half, full + half


def weighted(rows, weights, key):
    """On-time share with each group at its share of the schedule; groups never seen are left out."""
    n, k = defaultdict(int), defaultdict(int)
    for r in rows:
        g = key(r)
        n[g] += 1
        k[g] += ok(r)
    w = sum(weights[g] for g in n if g in weights)
    return sum(weights[g] * k[g] / n[g] for g in n if g in weights) / w


def with_range(rows, fn):
    by = defaultdict(list)
    for r in rows:
        by[r["service_date"]].append(r)
    full = fn(rows)
    if len(by) < 5:
        return full, None
    lo, hi = spread(full, [fn([r for d, rs in by.items() if d != out for r in rs]) for out in by])
    return full, (max(0, lo), min(1, hi))


def like_for_like(rows, route):
    """A route's on-time share less the system's, first stops against first stops and later
    stops against later stops, at the route's own mix; with a range over service days."""
    def first(r):
        return r["seq"] == 1

    tally = defaultdict(lambda: [0, 0])
    for r in rows:
        for who in ("all", "route") if r["route"] == route else ("all",):
            c = tally[(r["service_date"], who, first(r))]
            c[0] += ok(r)
            c[1] += 1
    days = sorted({r["service_date"] for r in rows if r["route"] == route})

    def diff(out=None):
        s = defaultdict(lambda: [0, 0])
        for (d, who, f), (k, n) in tally.items():
            if d != out:
                s[(who, f)][0] += k
                s[(who, f)][1] += n
        n = sum(s[("route", f)][1] for f in (True, False))
        return sum(s[("route", f)][0] - s[("route", f)][1] * s[("all", f)][0] / s[("all", f)][1] for f in (True, False)) / n

    return diff(), spread(diff(), [diff(d) for d in days])


def spearman(a, b):
    def rank(x):
        s = sorted(range(len(x)), key=x.__getitem__)
        r = [0] * len(x)
        for i, j in enumerate(s):
            r[j] = i
        return r
    ra, rb, n = rank(a), rank(b), len(a)
    return 1 - 6 * sum((i - j) ** 2 for i, j in zip(ra, rb)) / (n * (n * n - 1))


def p1(x):
    return "–" if x is None else f"{100 * x:.1f}%"


def rng(x):
    return "no range" if x is None else f"{100 * x[0]:.1f}–{100 * x[1]:.1f}%"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--gtfs", type=Path, required=True)
    ap.add_argument("--old", type=Path, required=True)
    ap.add_argument("--data", type=Path, default=HERE.parent / "data" / "arrivals")
    ap.add_argument("--json", type=Path)
    a = ap.parse_args()
    out = {}

    def window(folder):
        return [r for r in arrivals.read_events(folder) if FIRST <= r["service_date"] <= LAST]

    every, old = window(a.data), window(a.old)
    rows = [r for r in every if r["kind"] == "dep"]
    days = sorted({r["service_date"] for r in rows})
    scheds = {v: schedule.load(a.gtfs / f"{v}.zip") for _, v in VERSIONS}
    names = scheds[VERSIONS[-1][1]].routes

    # the schedule: departures promised per route x time of day x kind of day. A weekday on a
    # holiday timetable (Dec 25) counts as the kind of day its timetable is.
    weights, daykind, trips = defaultdict(int), {}, 0
    for d in days:
        s = scheds[[v for since, v in VERSIONS if since <= d][-1]]
        ts = s.scheduled_trips(d)
        trips += len(ts)
        daykind[d] = "weekday" if len(ts) > 2400 else "weekend"
        for t in ts:
            for st in t.stops:
                if not st.last or st.first:
                    e = {"sched": schedule.scheduled_epoch(d, st.sched), "service_date": d}
                    weights[(t.route, period(e), daykind[d])] += 1

    def cell(r):
        return r["route"], period(r), daykind[r["service_date"]]

    seen = {cell(r) for r in rows}
    missing = sum(w for g, w in weights.items() if g not in seen) / sum(weights.values())
    print(f"{len(days)} service days, {len(rows):,} departures, {len(every) - len(rows):,} arrivals, "
          f"{len({(r['service_date'], r['trip_id']) for r in every}):,} of {trips:,} scheduled trips; "
          f"{len(rows) / sum(weights.values()):.1%} of scheduled departures; "
          f"{missing:.2%} of scheduled departures are in groups never seen")

    print("\n1. Old scorer against new, same shifts, same window")
    ko = {(r["service_date"], r["trip_id"], r["seq"]) for r in old}
    both = [r for r in rows if (r["service_date"], r["trip_id"], r["seq"]) in ko]
    only = [r for r in rows if (r["service_date"], r["trip_id"], r["seq"]) not in ko]
    olddep = [r for r in old if r["kind"] == "dep"]
    for name, rs in (("old scorer", olddep), ("found by both", both), ("found only by the new", only), ("new scorer", rows)):
        n = len(rs)
        e = sum(status(r["delay"], kind=r["kind"]) == "early" for r in rs) / n
        print(f"   {name:22s} n={n:7,}  on time {p1(share(rs))}  early {p1(e)}  late {p1(1 - share(rs) - e)}")
    print("   by part of trip, on time (both | only new): " + "; ".join(
        f"{lab} {p1(share([r for r in both if f(r)]))} | {p1(share([r for r in only if f(r)]))} (n={sum(map(f, only)):,})"
        for lab, f in (("first stop", lambda r: r["seq"] == 1), ("later stops", lambda r: r["seq"] > 1))))
    slow = [dict(r, delay=r["delay"] + 16) if (r["seq"] > 1 and (r["service_date"], r["trip_id"], r["seq"]) not in ko) else r
            for r in rows]
    print(f"   if path times ran 16 s later: {p1(share(slow))}")

    print("\n2. The system")
    plain, pr = with_range(rows, share)
    wt, wr = with_range(rows, lambda rs: weighted(rs, weights, cell))
    early = sum(status(r["delay"]) == "early" for r in rows) / len(rows)
    print(f"   plain {p1(plain)} ({rng(pr)}), early {p1(early)}, late {p1(1 - plain - early)}")
    print(f"   weighted to the schedule {p1(wt)} ({rng(wr)})")
    w_early = {}
    for what in ("early", "late"):
        n, k = defaultdict(int), defaultdict(int)
        for r in rows:
            n[cell(r)] += 1
            k[cell(r)] += status(r["delay"]) == what
        w_early[what] = sum(weights[g] * k[g] / n[g] for g in n) / sum(weights[g] for g in n)
    print(f"   weighted early {p1(w_early['early'])}, late {p1(w_early['late'])}")
    arr = [r for r in every if r["kind"] == "arr"]
    print(f"   arrivals at the end of a line, late under 6 minutes: {p1(share(arr))} (n={len(arr):,}); "
          f"departures and arrivals together, as WeGo counts: {p1(share(every))}")
    print("   WeGo: 80.7% in October 2026, 83.3% for all fixed routes July to September 2026")

    print("\n3. What could move it")
    print(f"   without Dec 24 and 25: {p1(share([r for r in rows if r['service_date'] not in ('20261224', '20261225')]))}")
    with open(HERE / "collection_windows.csv", encoding="utf-8", newline="") as f:
        ends = [int(r["end"]) for r in csv.DictReader(f)]
    kept = [r for r in rows if not any(0 <= e - r["sched"] <= 900 for e in ends)]
    print(f"   without departures due in the 15 minutes before a gap: {p1(share(kept))} ({len(rows) - len(kept):,} left out)")

    print("\n4. Routes")
    with open(HERE / "wego_published_2026_jul_sep.csv", encoding="utf-8", newline="") as f:
        wego = {r["route"]: float(r["wego_on_time_pct"]) / 100 for r in csv.DictReader(f)}
    by = defaultdict(list)
    for r in rows:
        by[r["route"]].append(r)
    table = []
    for rt, rs in by.items():
        pl = share(rs)
        w, r95 = with_range(rs, lambda x: weighted(x, weights, cell))
        e = sum(status(r["delay"]) == "early" for r in rs) / len(rs)
        sch = sum(v for g, v in weights.items() if g[0] == rt)
        table.append(dict(route=rt, name=names[rt], n=len(rs), observed=len(rs) / sch, plain=pl, weighted=w, range=r95,
                          early=e, late=1 - pl - e, wego=wego.get(rt), days=len({r["service_date"] for r in rs})))
    table.sort(key=lambda t: t["weighted"])
    print(f"   {'route':32s} {'n':>6s} {'seen':>5s} {'plain':>6s} {'weighted':>8s} {'range':>13s} {'early':>6s} {'late':>6s} {'WeGo':>6s} {'1st stops':>9s} {'like for like':>20s}  vs system")
    for t in table:
        t["first_stops"] = sum(r["seq"] == 1 for r in by[t["route"]]) / t["n"]
        t["like_for_like"], lr = like_for_like(rows, t["route"])
        t["like_for_like_range"] = lr
        v = ("" if not t["range"] or t["n"] < 100 or t["first_stops"] > .99
             else "below" if t["range"][1] < wt and lr[1] < 0 else "above" if t["range"][0] > wt and lr[0] > 0 else "")
        t["against_system"] = v
        print(f"   {t['name'][:32]:32s} {t['n']:6,} {t['observed']:5.0%} {p1(t['plain']):>6s} {p1(t['weighted']):>8s} {rng(t['range']):>13s} "
              f"{p1(t['early']):>6s} {p1(t['late']):>6s} {p1(t['wego']):>6s} {t['first_stops']:9.0%} {100 * t['like_for_like']:+6.1f} ({100 * lr[0]:+.1f} to {100 * lr[1]:+.1f})"
              f"  {v}{'  first stops only' if t['first_stops'] > .99 else ''}{'  n<100' if t['n'] < 100 else ''}")
    full = [t for t in table if t["n"] >= 100 and t["wego"]]
    print(f"   rank correlation with WeGo's table: {spearman([t['weighted'] for t in full], [t['wego'] for t in full]):.2f} ({len(full)} routes); "
          f"more than 10 points apart: {', '.join(t['name'] for t in full if abs(t['weighted'] - t['wego']) > .10) or 'none'}")
    h = {rt: [[r for r in rs if (r["service_date"] >= HALF) == half] for half in (False, True)] for rt, rs in by.items()}
    good = [rt for rt, (x, y) in h.items() if min(len(x), len(y)) >= 100]
    rho = spearman([share(h[rt][0]) for rt in good], [share(h[rt][1]) for rt in good])
    print(f"   rank correlation, Dec 2–15 against Dec 16–30: {rho:.2f} ({len(good)} routes with 100+ departures in each half)")
    for half in (0, 1):
        print("   lowest five, half", half + 1, [names[rt] for rt in sorted(good, key=lambda rt: share(h[rt][half]))[:5]])

    for s in (-15, 15):
        x = [status(r["delay"] + s) for r in rows]
        print(f"   if every time were {s:+d} s: on time {p1(x.count('on_time') / len(x))}, early {p1(x.count('early') / len(x))}, late {p1(x.count('late') / len(x))}")
    firsts = [r for r in rows if r["seq"] == 1]
    print(f"   first stops {p1(share(firsts))} (n={len(firsts):,}), later stops {p1(share([r for r in rows if r['seq'] > 1]))}")
    print(f"   more than 10 minutes early: {sum(r['delay'] < -600 for r in rows)}")

    print("\n5. Time of day and kind of day")
    times = []
    for lab, f in [(p, (lambda r, p=p: period(r) == p)) for _, _, p in report.PERIODS] + [
            ("Weekday timetable", lambda r: daykind[r["service_date"]] == "weekday"),
            ("Weekend timetable", lambda r: daykind[r["service_date"]] == "weekend")]:
        rs = [r for r in rows if f(r)]
        w, r95 = with_range(rs, lambda x: weighted(x, weights, cell))
        e = sum(status(r["delay"]) == "early" for r in rs) / len(rs)
        times.append(dict(group=lab, n=len(rs), plain=share(rs), weighted=w, range=r95, early=e, late=1 - share(rs) - e))
        print(f"   {lab:28s} n={len(rs):7,} plain {p1(share(rs))} weighted {p1(w)} ({rng(r95)}) early {p1(e)} late {p1(1 - share(rs) - e)}")
    if a.json:
        out.update(days=days, departures=len(rows), plain=plain, plain_range=pr, weighted=wt, weighted_range=wr,
                   routes=table, times=times, rank_halves=rho)
        a.json.write_text(json.dumps(out, indent=1) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
