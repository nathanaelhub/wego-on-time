# WeGo On Time

**Are Nashville's buses on time?** A collector reads WeGo Public Transit's own live GPS feed every
30 seconds, works out when each bus actually left each timepoint, and compares that with the
published schedule. The results are on a page anyone can read, by route, time of day and stop.

**Live site:** https://nathanaelhub.github.io/wego-on-time/

Riders know their bus is "always late", and WeGo reports its own on-time figures to its board: a
systemwide number each month and a table by route each quarter. This measures the same thing
independently, from WeGo's public GPS feed, by route, stop and time of day, with the method and the
raw counts open, so the numbers can be checked rather than argued about.

## How it's measured

| Step | What happens |
|---|---|
| Collect | Every 30 s, WeGo's [GTFS-Realtime](https://gtfs.org/realtime/) vehicle positions: each bus, the trip it's serving, where it is, and when it reported. Four GitHub Actions shifts of about 5¼ hours cover the service day. |
| Match | Each trip's reports are walked in time order against its **timepoints** in stop order, so a loop route passing the same corner twice is matched to the right visit. |
| Time | The bus is at a stop while within 100 m and has left once it is 300 m away. Its **departure** is the last report at the stop plus half the gap to the next; at the end of a line it's the **arrival**. A bus that drives through between two reports is timed where the line between them passes within 100 m of the stop. |
| Score | Delay = observed − scheduled. **On time = 59 seconds early to 5 minutes 59 seconds late**, WeGo's own definition. At the end of a line only lateness counts. |
| Report | Percentages with 95% ranges that come from how much service days differ, because buses out on the same day share its weather and traffic. Routes and stops with fewer than 100 observed departures aren't ranked, and none are until there are 14 days of results. |

What's deliberately left out, and why:

- **Only timepoints are scored.** WeGo's schedule marks some stops as timepoints (about 4 per trip);
  times at the others are interpolated by scheduling software and aren't promises.
- **A pass seen through a gap of more than 2 minutes between reports isn't scored**: the bus could
  have been anywhere in between.
- **A "delay" of more than an hour is dropped** as a trip mislabelled in the feed, not lateness.
- **Two timetables are never pooled.** WeGo changes its timetable about twice a year, and a route can look
  better or worse only because its schedule changed. The site's front page covers the newest timetable and
  each earlier one keeps its own page. The first split is January 3, 2027, when route 73 starts and
  routes 8 and 19 run more often. The change dates are `TIMETABLE_CHANGES` in `src/wego_on_time/report.py`,
  which needs the next one added by hand, usually early July.
- **Coverage is reported, not assumed.** The page says how many of the scheduled trips on
  collection days produced at least one scored timepoint.

**The on-time definition is WeGo's own.** The glossary in its
[monthly board report](https://www.wegotransit.com/assets/1/27/December_2026_MTA_Board_Materials.pdf)
counts a timepoint departure as on time from 59 seconds early to 5 minutes 59 seconds late, uses
arrivals at the last stop of a trip, and counts early arrivals there as on time.

**Correction, December 31, 2026.** Until then this README said WeGo's definition wasn't found
published, and the site used 1 minute early to 5 minutes late, a range common among US agencies.
That was wrong: WeGo publishes its definition every month. The old window called a bus late almost
a minute sooner than WeGo does, so the site's percentages were lower than they should have been.
The recorded delays didn't change, only where the line is drawn. The thresholds are settings in
`src/wego_on_time/report.py`.

## Checking the method

The first version was run on 90 minutes of the live feed (Nov 9, 2026, 3:11–4:41pm) and every
implausible result was traced back to its GPS reports before anything was published. Three kinds
of false "early departures" turned up, all from buses carrying a trip's label before the trip
really starts, and each is now a test in `tests/test_arrivals.py`:

| What the bus did | What the first version scored | Rule now |
|---|---|---|
| Pulled from the bay to a layover spot 83 m away and waited 50 minutes | Left 50 minutes early | A bus has only left once it's 300 m away |
| GPS wobbled across the 100 m line during a layover (46 → 119 → 46 m) | Left 14 minutes early | Same rule: crossing 100 m isn't leaving |
| Ended its previous trip at the stop, or drove empty past downtown timepoints on the way to the start | Left 23–54 minutes early | A trip starts at its last visit to its first stop before it's seen at the next timepoint; nothing earlier counts |

On that sample, departures from a trip's first stop recorded as early fell from 9.7% to 2.1%, the
most extreme early departure went from 54 minutes to 4½, and a random audit of scored events
matched their GPS tracks. Timing is to within about 15 seconds (half the 30-second reporting
interval), well inside the on-time window.

## Findings

**December 2 to 30, 2026: 82% of departures from WeGo's timepoints were on time** (81.6%, range
80.6 to 82.5%), by WeGo's own definition. 7% left early and 11% left 6 minutes late or more. That's 190,109
departures, 80% of those scheduled on those 29 days.

- **It agrees with WeGo's own figure.** Counting arrivals at the end of a line as WeGo does, it's
  82.4%. WeGo reported [80.7% for October](https://www.wegotransit.com/assets/1/27/December_2026_MTA_Board_Materials.pdf)
  and [83.3% across its fixed routes for July to September](https://www.wegotransit.com/assets/1/27/November_2026_MTA_Board_Materials.pdf)
  (that one includes its train), against a goal of 85%. The months differ, so this is a check on the method, not a trend.
- **Buses start on time and lose it along the way.** 90% of departures from a trip's first stop were
  on time, and 78% of those after it.
- **The evening rush is the weak spot.** 75% on time from 3 to 6pm (range 73 to 78%), with 17% late.
  Before 7am it's 89%.

City routes clearly below the system:

| Route | On time | Range | Early | Late | Like for like | WeGo, Jul–Sep |
|---|---|---|---|---|---|---|
| 41 Golden Valley | 73% | 66–80% | 1% | 25% | −8.3 | 72% |
| 8 8th Avenue South | 77% | 75–79% | 15% | 7% | −4.5 | 83% |
| 56 Gallatin Pike | 78% | 76–80% | 8% | 14% | −2.5 | 79% |
| 55 Murfreesboro Pike | 79% | 77–81% | 11% | 11% | −3.8 | 80% |

*Like for like* is the gap to the system in points, comparing first stops with first stops and later
stops with later stops, because first stops do so much better. A route is listed only if its whole
range is below the system both ways. 6 Lebanon Pike (78%) misses that by a little.

The most reliable on the same test were 28 Meridian (93%), 42 St. Cecilia - Cumberland (92%) and 70
Bellevue (91%). Routes 22, 29 and 64 aren't ranked: their only timepoints are the two ends of the
line, so every departure is a first stop. The order of the routes held between the first and second
half of the month (rank correlation 0.90), and for the 27 city routes it's close to WeGo's own
(0.80, with 21 of them within 5 points).

**Regional express routes are a separate case.** Routes 86, 87, 89, 93 and 95 score 61 to 75%, and
each is early more often than late. Regional buses seldom leave their first stop early (5%); it
happens further along. On 87, 89, 93 and 95, 73% of the early departures are on morning trips after the
first stop. Those trips mostly head into Nashville, so riders there may be getting off rather than
waiting, but the data doesn't show who is on board. These routes also rest on few departures (149 to
475 each). Three of them (87, 89 and 95) are more than 10 points below WeGo's figures for reasons this
data can't settle, and 13 weekday trips on 87, 89 and 94 never appeared in the feed at all.

Shares in the table are weighted to the schedule, so hours that were watched less count in full. The
plan for this analysis was [written first](docs/findings-plan.md), with later changes dated. A second
Claude agent rebuilt the main figures from that plan without seeing these, and they matched. It also
caught the first-stop problem above, which the plan had missed. The script is
[`analysis/findings.py`](analysis/findings.py) and its full output, with every route, is
[`analysis/findings.txt`](analysis/findings.txt).

### Correction: the scorer was missing buses

Until this was written the scorer needed a GPS report within 100 m of a stop. Buses report about every
30 seconds, so one that drove through was often missed, and if that happened at the second timepoint
the whole trip was dropped. Two in three trips on routes 22 and 29 were lost that way. Trips starting
after midnight were never scored at all, because the feed and the schedule date them differently.

The same GPS, scored both ways, December 2 to 30:

| | Before | After |
|---|---|---|
| Departures and final arrivals scored | 158,035 | 209,436 |
| Scheduled trips seen | 63% | 83% |
| On time, WeGo's definition | 82.7% | 82.4% |

So a quarter of the departures were missing and the overall answer was still nearly right. That was
luck. The plan expected the missed buses to be the late ones. Past the first stop they were on time
only a little less often (76% against 79%). The change most people will notice, from the 78% this page used to
show, comes from using WeGo's definition.

## Data

- `data/arrivals/YYYY-MM-DD.csv.gz`: one row per scored timepoint departure (route, trip, stop,
  scheduled and observed time, delay, bus), committed after every shift. Starts December 2, 2026.
- `data/arrivals-v1/`: November 9 to December 1, 2026, from the scorer that missed buses. Most of the
  raw GPS behind it has expired, so it can't be scored again. It isn't in any figure on the site.
- `data/scheduled_trips.json`: how many trips the schedule had each collection day (the coverage
  denominator).
- Raw positions from each shift are kept for 90 days as a workflow artifact, so any scored event
  can be checked against the GPS reports behind it.

### Data gap and recovery

From November 10 to December 10, 2026, 42 shifts recorded bus positions but their results were
never committed: the commit step hit a conflict on the compressed day files and dropped the
shift's events. The fix landed December 10. The raw positions from those shifts had been saved, and
on December 30 they were scored again against the schedule each one ran under, taken from the
[Mobility Database](https://mobilitydatabase.org) archive of WeGo's feed (dataset hashes match the
versions this repository recorded at the time: 6 shifts on `5cdf6f79ce77`, 36 on `7e6c57f7f20b`).
That added 62,409 departures and raised coverage for those days from 39% to 61% of scheduled
trips, against 64% for December 12 to 29. Those counts are from the scorer before its correction on
December 31. The December shifts have been scored again since; the November ones are in
`data/arrivals-v1/`.

Sources: WeGo's [GTFS-Realtime vehicle positions](http://transitdata.nashvillemta.org/TMGTFSRealTimeWebService/vehicle/vehiclepositions.pb)
(served over http only) and [static GTFS schedule](https://www.wegotransit.com/GoogleExport/google_transit.zip).
Not affiliated with WeGo Public Transit.

## Stack

- **Python 3.11+** with [uv](https://docs.astral.sh/uv/); one dependency, `gtfs-realtime-bindings`
- **GitHub Actions** for the collection shifts, scoring, and the Pages deploy
- **Static HTML** generated by Python; no JavaScript

## Run

```bash
cd wego-on-time
uv sync
uv run wego collect --hours 0.5 --out positions.csv   # record 30 minutes of positions
uv run wego process positions.csv                     # score timepoints into data/arrivals/
uv run wego site                                      # build _site/
uv run pytest -q                                      # tests on hand-built GPS tracks
```

## Limits

- GPS is noisy near tall buildings, and a bus can stop short of or past the stop's mapped point;
  the 100 m pass radius and the "within 25 m of its closest point" dwell rule absorb most of that.
- Scheduled workflows on GitHub can start late or be skipped under load, and are paused if a
  repository sees no activity for 60 days. Gaps mostly fall between 8am and noon and on Mondays. The
  findings are weighted to the schedule to allow for that; the site's own tables aren't.
- **A bus that never ran isn't counted as late.** It looks the same as one that wasn't watched, so these
  figures say how punctual the buses that ran were, not how many were missing.
- Some stops are poorly matched because buses stop more than 100 m from the mapped point (the airport,
  Hickory Hollow, Hillsboro Transit Center).
- 305 of the 190,109 departures (0.2%) are more than 10 minutes early. About half are probably matching
  mistakes, mostly route 56 at Rivergate Station and route 52 at Harding Place. Leaving out the suspect
  ones moves the total by 0.1 points.
- The early share is sensitive to timing. If every time were 15 seconds off, on time would be 80 to 82%
  and early 6 to 9%.
- Shift times are set for Central Standard Time; under daylight time each starts an hour earlier.
