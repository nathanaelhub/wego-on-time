"""Summaries of the observed timepoint events, and the static site that shows them.

On time = no more than EARLY seconds early and no more than LATE seconds late.
The window is WeGo's own, from the glossary in its monthly board report: 59
seconds early to 5 minutes 59 seconds late, with early arrivals at the end of a
line counted as on time.
"""

from __future__ import annotations

import html
import json
import math
import statistics
from bisect import bisect_right
from collections import defaultdict
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

EARLY, LATE = 59, 359  # seconds; WeGo's definition (see DEFINITION_URL)
MIN_EVENTS = 100  # fewer than this and a route's percentage isn't shown
MIN_DAYS = 14  # fewer than this and routes and stops aren't ranked
TZ = ZoneInfo("America/Chicago")
PERIODS = [(0, 7, "Early morning (before 7am)"), (7, 9, "Morning rush (7–9am)"), (9, 15, "Midday (9am–3pm)"),
           (15, 18, "Evening rush (3–6pm)"), (18, 21, "Evening (6–9pm)"), (21, 30, "Night (after 9pm)")]
# First service day of each new WeGo timetable. Results are never pooled across one, so add the
# next date here when WeGo announces it (changes usually come in early January and early July).
TIMETABLE_CHANGES = ["20270103"]
REPO = "https://github.com/nathanaelhub/wego-on-time"
DEFINITION_URL = "https://www.wegotransit.com/assets/1/27/December_2026_MTA_Board_Materials.pdf"


def status(delay: int, early: int = EARLY, late: int = LATE, kind: str = "dep") -> str:
    """An early ARRIVAL at the end of the line strands nobody (schedules pad the last
    stretch), so there only lateness counts."""
    if delay > late:
        return "late"
    return "early" if delay < -early and kind != "arr" else "on_time"


def wilson(k: int, n: int, z: float = 1.96) -> tuple[float, float]:
    """95% interval for a proportion; honest about small samples where a plain k/n isn't."""
    if n == 0:
        return (0.0, 1.0)
    p = k / n
    centre = (p + z * z / (2 * n)) / (1 + z * z / n)
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / (1 + z * z / n)
    return (max(0.0, centre - half), min(1.0, centre + half))


T95 = [12.706, 4.303, 3.182, 2.776, 2.571, 2.447, 2.365, 2.306, 2.262]  # t, 1 to 9 degrees of freedom


def day_range(days: list[tuple[int, int]]) -> tuple[float, float]:
    """95% range for a share, from [(on time, departures)] per service day. Buses out on the
    same day share its weather and traffic, so days are what vary, not single departures.
    Never narrower than the range that counting departures alone would give."""
    k, n, d = sum(a for a, _ in days), sum(b for _, b in days), len(days)
    lo, hi = wilson(k, n)
    if d < 2 or not n:
        return (lo, hi)
    p, v, z = k / n, d - 1, 1.96
    t = T95[v - 1] if v <= len(T95) else z + (z**3 + z) / (4 * v) + (5 * z**5 + 16 * z**3 + 3 * z) / (96 * v * v)
    half = t * math.sqrt(d / v * sum((a - p * b) ** 2 for a, b in days)) / n
    return (max(0.0, min(lo, p - half)), min(1.0, max(hi, p + half)))


def summarize(rows: list[dict], early: int = EARLY, late: int = LATE) -> dict:
    n = len(rows)
    counts = defaultdict(int)
    by_day = defaultdict(lambda: [0, 0])
    for r in rows:
        st = status(r["delay"], early, late, r.get("kind", "dep"))
        counts[st] += 1
        by_day[r["service_date"]][0] += st == "on_time"
        by_day[r["service_date"]][1] += 1
    delays = sorted(r["delay"] for r in rows)
    lo, hi = day_range([tuple(x) for x in by_day.values()])
    return {
        "n": n, "on_time": counts["on_time"], "early": counts["early"], "late": counts["late"],
        "on_time_pct": counts["on_time"] / n if n else None, "ci": [lo, hi],
        "median_delay": statistics.median(delays) if delays else None,
        "p90_delay": delays[min(n - 1, int(0.9 * n))] if delays else None,
    }


def local_hour(r: dict) -> float:
    t = datetime.fromtimestamp(r["sched"], TZ)
    h = t.hour + t.minute / 60
    # trips after midnight belong to the previous service day's night
    return h + 24 if t.strftime("%Y%m%d") > r["service_date"] else h


def period(r: dict) -> str:
    h = local_hour(r)
    return next(label for lo, hi, label in PERIODS if lo <= h < hi)


def weekday(r: dict) -> bool:
    return datetime.strptime(r["service_date"], "%Y%m%d").weekday() < 5


def by_timetable(rows: list[dict]) -> list[tuple[str | None, list[dict]]]:
    """Rows split by the timetable they ran under, oldest first, each with the day the next
    timetable replaced it (None if none has). Timetables without rows are left out."""
    groups = defaultdict(list)
    for r in rows:
        groups[bisect_right(TIMETABLE_CHANGES, r["service_date"])].append(r)
    return [((TIMETABLE_CHANGES + [None])[i], groups[i]) for i in sorted(groups)]


def build_report(rows: list[dict], routes: dict[str, str], stops: dict[str, tuple], coverage: dict) -> dict:
    by_route, by_period, by_stop = defaultdict(list), defaultdict(list), defaultdict(list)
    for r in rows:
        by_route[r["route"]].append(r)
        by_period[period(r)].append(r)
        by_stop[r["stop_id"]].append(r)
    route_rows = []
    for rid, rs in by_route.items():
        s = summarize(rs)
        s.update(route=rid, name=routes.get(rid, rid), shown=s["n"] >= MIN_EVENTS,
                 weekday=summarize([r for r in rs if weekday(r)]), weekend=summarize([r for r in rs if not weekday(r)]))
        route_rows.append(s)
    route_rows.sort(key=lambda s: (not s["shown"], s["on_time_pct"] if s["shown"] else 0, s["name"]))
    stop_rows = []
    for sid, rs in by_stop.items():
        if len(rs) >= MIN_EVENTS:
            s = summarize(rs)
            s.update(stop=sid, name=stops.get(sid, (0, 0, sid))[2], routes=sorted({r["route"] for r in rs}, key=_route_key))
            stop_rows.append(s)
    stop_rows.sort(key=lambda s: s["on_time_pct"])
    days = sorted({r["service_date"] for r in rows})
    return {
        "generated": datetime.now(TZ).isoformat(timespec="minutes"),
        "thresholds": {"early_s": EARLY, "late_s": LATE},
        "days": days, "overall": summarize(rows),
        "by_daytype": {"Weekdays": summarize([r for r in rows if weekday(r)]),
                       "Weekends": summarize([r for r in rows if not weekday(r)])},
        "by_period": [{"period": label, **summarize(by_period[label])} for _, _, label in PERIODS if by_period[label]],
        "routes": route_rows, "worst_stops": stop_rows[:15], "coverage": coverage,
    }


def _route_key(r: str):
    return (0, int(r)) if r.isdigit() else (1, r)


# ---- the page --------------------------------------------------------------

def pct(x):
    return "–" if x is None else f"{100 * x:.0f}%"


def mins(s):
    if s is None:
        return "–"
    m = s / 60
    return f"{m:+.1f} min" if abs(m) >= 0.05 else "0 min"


def bar(s: dict) -> str:
    if not s["n"]:
        return ""
    w = {k: 100 * s[k] / s["n"] for k in ("early", "on_time", "late")}
    return (f'<span class="bar" role="img" aria-label="{w["early"]:.0f}% early, {w["on_time"]:.0f}% on time, {w["late"]:.0f}% late">'
            f'<i class="e" style="width:{w["early"]:.1f}%"></i><i class="o" style="width:{w["on_time"]:.1f}%"></i>'
            f'<i class="l" style="width:{w["late"]:.1f}%"></i></span>')


def row(label: str, s: dict, extra: str = "") -> str:
    ci = f'{pct(s["ci"][0])}–{pct(s["ci"][1])}' if s["n"] else "–"
    return (f"<tr><th scope=row>{label}{extra}</th><td class=num>{pct(s['on_time_pct'])}</td><td class=muted>{ci}</td>"
            f"<td>{bar(s)}</td><td class=num>{pct(s['early'] / s['n'] if s['n'] else None)}</td>"
            f"<td class=num>{pct(s['late'] / s['n'] if s['n'] else None)}</td><td class=num>{mins(s['median_delay'])}</td>"
            f"<td class=num>{s['n']:,}</td></tr>")


HEAD = ("<thead><tr><th scope=col></th><th scope=col>On time</th><th scope=col>95% range</th><th scope=col></th>"
        "<th scope=col>Early</th><th scope=col>Late</th><th scope=col>Typical delay</th><th scope=col>Departures</th></tr></thead>")


def long_day(d: str) -> str:
    x = date(int(d[:4]), int(d[4:6]), int(d[6:]))
    return f"{x:%B} {x.day}, {x.year}"


def day_span(days: list[str]) -> str:
    if not days:
        return "no days yet"
    return long_day(days[0]) if len(days) == 1 else f"{long_day(days[0])} to {long_day(days[-1])}"


def archive_name(replaced: str) -> str:
    """The page of a timetable that was replaced on this day, named for its last day."""
    return f"until-{datetime.strptime(replaced, '%Y%m%d').date() - timedelta(days=1)}"


def page(rep: dict, earlier: list[tuple[str, dict]] = (), replaced: str | None = None) -> str:
    """The front page, linking to the earlier timetables' pages; or, with `replaced` (the day a
    new timetable took over), one of those earlier pages."""
    e = html.escape
    o, days, cov = rep["overall"], rep["days"], rep["coverage"]
    span = day_span(days)
    prelim = len(days) < MIN_DAYS
    shown = [r for r in rep["routes"] if r["shown"]]
    if prelim:
        shown.sort(key=lambda r: _route_key(r["route"]))
    order = f"In route order: routes are ranked once there are {MIN_DAYS} days of results." if prelim else "Worst first."
    hidden = [r for r in rep["routes"] if not r["shown"]]
    routes = "".join(row(e(r["name"]), r) for r in shown)
    periods = "".join(row(e(p["period"]), p) for p in rep["by_period"])
    daytypes = "".join(row(k, v) for k, v in rep["by_daytype"].items() if v["n"])
    stops = "".join(row(e(s["name"].title()), s, f' <span class=muted>· routes {", ".join(s["routes"])}</span>')
                    for s in rep["worst_stops"])
    note = (f'<p class="note"><strong>Early results.</strong> This covers {len(days)} service '
            f'day{"s" if len(days) != 1 else ""}. Percentages settle after a few weeks of collection; '
            f'the 95% ranges show how much each could still move.</p>') if prelim else ""
    if replaced:
        note = (f'<p class="note"><strong>An earlier timetable.</strong> This page covers the timetable WeGo ran '
                f'before {long_day(replaced)}. <a href="./">See the current one</a>.</p>')
    elif earlier:
        links = " and ".join(f'<a href="{archive_name(day)}.html">{pct(r["overall"]["on_time_pct"])} on time, '
                             f'{day_span(r["days"])}</a>' for day, r in earlier)
        note = (f'<p class="note"><strong>New timetable.</strong> WeGo started a new timetable on {long_day(earlier[-1][0])}, '
                f'so this page starts over from that day. Before that: {links}.'
                f'{" It&#x27;s too soon to compare the two." if prelim else ""}</p>{note}')
    worst = "" if prelim else f"""<h2>Least reliable timepoints</h2>
<p class=hint>Timepoints with at least {MIN_EVENTS} observed departures.</p>
<div class="scroll"><table>{HEAD}<tbody>{stops}</tbody></table></div>
"""
    title = f"WeGo On Time: {span}" if replaced else "WeGo On Time"
    data = f"{archive_name(replaced)}.json" if replaced else "report.json"
    hidden_note = (f'<p class=hint>{len(hidden)} route{"s" if len(hidden) != 1 else ""} with fewer than {MIN_EVENTS} '
                   f'observed departures so far aren\'t shown: {e(", ".join(r["name"] for r in hidden))}.</p>') if hidden else ""
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title}</title>
<meta name="description" content="How often Nashville's WeGo buses leave their timepoints on time, measured from WeGo's own live GPS feed.">
<link rel="stylesheet" href="style.css">
</head>
<body>
<header class="top"><div class="wrap"><p class="eyebrow">WeGo On Time</p></div></header>
<main class="wrap">
<h1>Are Nashville's buses on time?</h1>
<p class="lede">Measured from WeGo's own live GPS feed: every bus, every 30 seconds, compared with the
published schedule at its timepoints. On time is WeGo's own definition: 59 seconds early to 5 minutes 59 seconds late.</p>
{note}
<div class="big"><p><span class="num-big">{pct(o['on_time_pct'])}</span> of {o['n']:,} observed departures and end-of-line arrivals were on time
<span class="muted">(95% range {pct(o['ci'][0])}–{pct(o['ci'][1])})</span>. {pct(o['early'] / o['n'] if o['n'] else None)} left early
and {pct(o['late'] / o['n'] if o['n'] else None)} were 6 or more minutes late.</p>
<p class="muted">{span} · {cov.get('trips_seen', 0):,} of {cov.get('trips_scheduled', 0):,} scheduled trips observed ({pct(cov.get('share'))}).</p></div>

<h2>By route</h2>
<p class=hint>{order} An early bus is as much a problem as a late one: riders who arrive on time miss it.
Buses do best at the first stop of a trip. Routes 22, 29 and 64 are only timed at the ends of the line, so their figures look better than a like-for-like comparison would.</p>
<div class="scroll"><table>{HEAD}<tbody>{routes}</tbody></table></div>
{hidden_note}

<h2>By time of day</h2>
<div class="scroll"><table>{HEAD}<tbody>{periods}</tbody></table></div>

<h2>Weekdays and weekends</h2>
<div class="scroll"><table>{HEAD}<tbody>{daytypes}</tbody></table></div>

{worst}
<section class="about">
<h2>How it's measured</h2>
<ul>
<li>A collector reads WeGo's public GTFS-Realtime vehicle positions every 30 seconds and keeps each bus's
reports for the trip it's serving.</li>
<li>Only <strong>timepoints</strong> are scored: the stops with real scheduled times (other stops' times are
estimates the schedule interpolates). Departure time is when the bus leaves the stop; at the end of a line,
when it arrives.</li>
<li>At the end of a line only lateness counts: arriving early at the last stop strands no one.</li>
<li>A bus that drives through a stop between two reports is timed where the line between them passes it.</li>
<li>A pass is only scored when reports are no more than 2 minutes apart around it, and a "delay" of more than
an hour is treated as a mislabelled trip, not lateness.</li>
<li>Coverage is the share of trips scheduled on collection days that produced at least one scored timepoint.
Collection runs in shifts, so some trips around shift changes, and any outage of the feed, are missed.
A bus that never ran isn't counted as late: it looks the same as one that wasn't watched.</li>
<li>WeGo changes its timetable about twice a year. Each timetable's results are kept on their own page, because a
route's trips and running times change with it.</li>
<li>The 95% ranges come from how much service days differ: buses out on the same day share its weather and traffic.</li>
<li>The on-time window is the one WeGo defines in its <a href="{DEFINITION_URL}">monthly board report</a> (Operations
Dashboard Glossary). Until the end of 2026 this page used a stricter one, 1 minute early to 5 minutes late, so its
percentages were lower. Not affiliated with WeGo.</li>
</ul>
<p class=hint>Updated {e(rep['generated'])}. Data and code: <a href="{REPO}">github.com/nathanaelhub/wego-on-time</a>
· <a href="{data}">{data}</a></p>
</section>
</main>
</body>
</html>
"""


def write_site(rep: dict, out: Path, css: Path, earlier: list[tuple[str, dict]] = ()) -> Path:
    out.mkdir(parents=True, exist_ok=True)
    (out / "index.html").write_text(page(rep, earlier), encoding="utf-8")
    (out / "report.json").write_text(json.dumps(rep, indent=1), encoding="utf-8")
    for replaced, r in earlier:
        (out / f"{archive_name(replaced)}.html").write_text(page(r, replaced=replaced), encoding="utf-8")
        (out / f"{archive_name(replaced)}.json").write_text(json.dumps(r, indent=1), encoding="utf-8")
    (out / "style.css").write_text(css.read_text(encoding="utf-8"), encoding="utf-8")
    return out
