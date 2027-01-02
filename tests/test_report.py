"""The summaries and the page, on rows where the answer is known."""

from pathlib import Path

from wego_on_time.collect import collect, rows
from wego_on_time.report import build_report, day_range, page, period, status, summarize, wilson
from wego_on_time.schedule import Schedule, Stop, Trip, scheduled_epoch


def ev(delay, route="52", stop="S1", day="20261109", hour=8):
    return {"service_date": day, "route": route, "trip_id": f"t{delay}{hour}", "stop_id": stop, "seq": 1,
            "sched": scheduled_epoch(day, hour * 3600), "observed": 0, "delay": delay}


def test_on_time_uses_wegos_own_window():
    """59 seconds early to 5 minutes 59 seconds late, both inclusive (WeGo's board report glossary)."""
    assert [status(d) for d in (-60, -59, 0, 359, 360)] == ["early", "on_time", "on_time", "on_time", "late"]


def test_arriving_early_at_the_end_of_the_line_is_not_early():
    assert status(-400, kind="arr") == "on_time"
    assert status(400, kind="arr") == "late"


def test_summary_counts_and_interval():
    s = summarize([ev(d) for d in (-120, 0, 30, 200, 400)])
    assert (s["n"], s["early"], s["on_time"], s["late"]) == (5, 1, 3, 1)
    assert s["on_time_pct"] == 0.6 and s["median_delay"] == 30
    lo, hi = s["ci"]
    assert lo < 0.6 < hi and hi - lo > 0.5  # five departures say very little


def test_wilson_narrows_with_more_data_and_stays_in_bounds():
    assert wilson(0, 0) == (0.0, 1.0)
    a, b = wilson(80, 100), wilson(800, 1000)
    assert b[1] - b[0] < a[1] - a[0]
    assert wilson(10, 10)[1] <= 1.0


def test_periods_put_after_midnight_trips_in_the_night():
    assert period(ev(0, hour=8)) == "Morning rush (7–9am)"
    assert period(ev(0, hour=25)) == "Night (after 9pm)"  # 1am on the next calendar day
    assert period(ev(0, hour=5)) == "Early morning (before 7am)"


def test_routes_with_too_few_departures_are_listed_but_not_ranked():
    rows_ = [ev(0, route="52") for _ in range(120)] + [ev(400, route="3") for _ in range(5)]
    rows_ = [dict(r, trip_id=f"{r['trip_id']}-{i}") for i, r in enumerate(rows_)]
    rep = build_report(rows_, {"52": "52 Nolensville Pike", "3": "3 West End"}, {"S1": (0, 0, "MAIN ST")},
                       {"trips_seen": 125, "trips_scheduled": 250, "share": 0.5})
    shown = [r["route"] for r in rep["routes"] if r["shown"]]
    assert shown == ["52"]
    html = page(rep)
    assert "52 Nolensville Pike" in html and "fewer than 100" in html and "3 West End" in html
    assert "Early results" in html  # one day of data is labelled as such
    assert "125 of 250 scheduled trips" in html
    assert "59 seconds early to 5 minutes 59 seconds late" in html and "found published" not in html


def html_for(days: int) -> str:
    """A page over this many days, where route 52 is always late and route 3 never is."""
    rows_ = [dict(ev(delay, route=route, stop=stop, day=f"202611{9 + d:02}"), trip_id=f"{route}-{d}-{i}")
             for d in range(days) for i in range(120) for route, stop, delay in [("52", "S1", 400), ("3", "S2", 0)]]
    return page(build_report(rows_, {"52": "52 Nolensville Pike", "3": "3 West End"},
                             {"S1": (0, 0, "MAIN ST"), "S2": (0, 0, "SIDE ST")}, {}))


def test_no_route_or_stop_is_called_worst_on_less_than_two_weeks():
    html = html_for(13)
    assert html.index("3 West End") < html.index("52 Nolensville Pike")  # by number
    assert "Worst first" not in html and "Least reliable" not in html and "Main St" not in html


def test_routes_and_stops_are_ranked_from_two_weeks_on():
    html = html_for(14)
    assert html.index("52 Nolensville Pike") < html.index("3 West End")
    assert "Worst first" in html and "Least reliable" in html and "Main St" in html


def test_collector_keeps_each_report_once_and_survives_a_failed_poll(tmp_path: Path):
    from google.transit import gtfs_realtime_pb2 as g

    def feed(ts):
        f = g.FeedMessage()
        e = f.entity.add(id="1")
        e.vehicle.trip.trip_id, e.vehicle.trip.start_date, e.vehicle.trip.route_id = "t1", "20261109", "52"
        e.vehicle.vehicle.id, e.vehicle.timestamp = "2201", ts
        e.vehicle.position.latitude, e.vehicle.position.longitude = 36.16, -86.78
        f.entity.add(id="2").vehicle.vehicle.id = "idle"  # no trip, no position: skipped
        return f

    feeds = iter([feed(100), feed(100), RuntimeError("timeout"), feed(130)])

    def fetcher():
        x = next(feeds)
        if isinstance(x, Exception):
            raise x
        return x

    t = [0.0]
    out = tmp_path / "p.csv"
    res = collect(out, hours=4 * 30 / 3600, every=30, log=lambda m: None, fetcher=fetcher,
                  clock=lambda: t[0], sleep=lambda s: t.__setitem__(0, t[0] + 30))
    assert res == {"polls": 4, "errors": 1, "reports": 2}
    lines = out.read_text().splitlines()
    assert lines[0] == "ts,vehicle,trip_id,start_date,route_id,lat,lon" and len(lines) == 3
    assert len(rows(feed(1))) == 1


def test_the_range_comes_from_the_spread_between_days():
    # 10 days, 100 departures each. Same total (80%), but in one case every day is alike
    # and in the other half the days are at 95% and half at 65%.
    alike, uneven = [(80, 100)] * 10, [(95, 100), (65, 100)] * 5
    a, u = day_range(alike), day_range(uneven)
    assert a == wilson(800, 1000)  # never narrower than counting departures gives
    # by hand: sd of the day shares is 0.1581, over sqrt(10) = 0.05, times t(9) = 2.262
    assert abs((u[1] - u[0]) / 2 - 0.05 * 2.262) < 0.001
    assert u[0] < 0.8 < u[1]


def test_the_range_from_one_day_falls_back_to_the_count():
    assert day_range([(80, 100)]) == wilson(80, 100)
    assert day_range([]) == (0.0, 1.0)


def test_summary_uses_the_day_range():
    rows_ = [ev(d, day=day) for day, d in [("20261109", 0), ("20261110", 400), ("20261111", 0)] for _ in range(50)]
    lo, hi = summarize(rows_)["ci"]
    assert hi - lo > 2 * (wilson(100, 150)[1] - wilson(100, 150)[0])


def test_the_star_train_is_not_a_scheduled_bus():
    s = Schedule("t", {}, {}, {i: Trip(i, r, "", [Stop(1, "A", 0)], "wk") for i, r in [("a", "52"), ("b", "90")]},
                 {"wk": ({0}, "20261101", "20261130")})
    assert [t.route for t in s.scheduled_trips("20261109")] == ["52"]
