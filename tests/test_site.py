"""The built site: one page per WeGo timetable, never two timetables in one table."""

import json

import pytest

from wego_on_time import cli
from wego_on_time.arrivals import Event, write
from wego_on_time.schedule import Schedule, scheduled_epoch


def event(day, trip, delay, hour=8):
    sched = scheduled_epoch(day, hour * 3600)
    return Event(day, "52", trip, 1, "S1", "dep", sched, sched + delay, delay, "2201")


@pytest.fixture
def build(tmp_path, monkeypatch):
    """Build the site from these events; gives back the output folder."""
    def go(events, scheduled):
        monkeypatch.setattr(cli, "EVENTS", tmp_path / "arrivals")
        monkeypatch.setattr(cli, "SCHEDULED", tmp_path / "scheduled.json")
        monkeypatch.setattr(cli, "load_schedule", lambda path: Schedule("t", {"S1": (0, 0, "MAIN ST")}, {"52": "52 Nolensville Pike"}, {}))
        write(events, tmp_path / "arrivals")
        (tmp_path / "scheduled.json").write_text(json.dumps(scheduled))
        return cli.site(tmp_path / "out", None)
    return go


def report(out, name="report.json"):
    return json.loads((out / name).read_text())


OLD = [event("20270101", "a", 0), event("20270102", "b", 0), event("20270102", "late-night", 0, hour=25)]
NEW = [event("20270103", "c", 900)]
TRIPS = {"20270101": 10, "20270102": 20, "20270103": 40}


def test_the_front_page_covers_only_the_newest_timetable(build):
    rep = report(build(OLD + NEW, TRIPS))
    assert rep["days"] == ["20270103"]
    assert (rep["overall"]["n"], rep["overall"]["late"]) == (1, 1)
    assert (rep["coverage"]["trips_seen"], rep["coverage"]["trips_scheduled"]) == (1, 40)


def test_an_earlier_timetable_keeps_its_own_page(build):
    out = build(OLD + NEW, TRIPS)
    rep = report(out, "until-2027-01-02.json")
    assert rep["days"] == ["20270101", "20270102"]
    assert rep["overall"]["n"] == 3  # with the 1am trip, which belongs to January 2's service day
    assert (rep["coverage"]["trips_seen"], rep["coverage"]["trips_scheduled"]) == (3, 30)
    html = (out / "until-2027-01-02.html").read_text()
    assert "January 1, 2027 to January 2, 2027" in html
    assert 'href="until-2027-01-02.json"' in html and 'href="report.json"' not in html


def test_the_pages_link_to_each_other(build):
    out = build(OLD + NEW, TRIPS)
    front, before = (out / "index.html").read_text(), (out / "until-2027-01-02.html").read_text()
    assert 'href="until-2027-01-02.html"' in front and "new timetable on January 3, 2027" in front
    assert "100% on time" in front  # the earlier result, next to the link
    assert 'href="./"' in before and "before January 3, 2027" in before


def test_a_few_days_of_a_new_timetable_are_not_offered_as_a_comparison(build):
    assert "too soon to compare" in (build(OLD + NEW, TRIPS) / "index.html").read_text()


def test_nothing_changes_until_the_new_timetable_has_data(build):
    out = build(OLD, TRIPS)
    assert report(out)["days"] == ["20270101", "20270102"]
    assert sorted(p.name for p in out.iterdir()) == ["index.html", "report.json", "style.css"]
    assert "until-" not in (out / "index.html").read_text()
