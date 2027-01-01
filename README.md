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
| Time | The bus is at a stop while within 100 m and has left once it is 300 m away. Its **departure** is the last report at the stop plus half the gap to the next; at the end of a line it's the **arrival**. |
| Score | Delay = observed − scheduled. **On time = 59 seconds early to 5 minutes 59 seconds late**, WeGo's own definition. At the end of a line only lateness counts. |
| Report | Percentages with 95% (Wilson) ranges; routes and stops with fewer than 100 observed departures aren't ranked. |

What's deliberately left out, and why:

- **Only timepoints are scored.** WeGo's schedule marks some stops as timepoints (about 4 per trip);
  times at the others are interpolated by scheduling software and aren't promises.
- **A pass seen through a gap of more than 2 minutes between reports isn't scored**: the bus could
  have been anywhere in between.
- **A "delay" of more than an hour is dropped** as a trip mislabelled in the feed, not lateness.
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

Collection started November 9, 2026. Findings will be written here once there are enough days for
the percentages to settle; until then the site labels its results as early.

## Data

- `data/arrivals/YYYY-MM-DD.csv.gz`: one row per scored timepoint departure (route, trip, stop,
  scheduled and observed time, delay, bus), committed after every shift.
- `data/scheduled_trips.json`: how many trips the schedule had each collection day (the coverage
  denominator).
- Raw positions from each shift are kept for 30 days as a workflow artifact, so any scored event
  can be checked against the GPS reports behind it.

### Data gap and recovery

From November 10 to December 10, 2026, 42 shifts recorded bus positions but their results were
never committed: the commit step hit a conflict on the compressed day files and dropped the
shift's events. The fix landed December 10. The raw positions from those shifts had been saved, and
on December 30 they were scored again against the schedule each one ran under, taken from the
[Mobility Database](https://mobilitydatabase.org) archive of WeGo's feed (dataset hashes match the
versions this repository recorded at the time: 6 shifts on `5cdf6f79ce77`, 36 on `7e6c57f7f20b`).
That added 62,409 departures and raised coverage for those days from 39% to 61% of scheduled
trips, against 64% for December 12 to 29. Events already committed were kept; no departure is
counted twice.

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
  repository sees no activity for 60 days; gaps show up as lower coverage, not as wrong numbers.
- Shift times are set for Central Standard Time; under daylight time each starts an hour earlier.
