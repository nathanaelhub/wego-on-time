# Findings: the analysis plan

Written December 31, 2026, before any delay in the re-scored data was read. Changes after that are
added below as dated amendments; this part isn't edited.

Already seen when this was written, on the live page of December 30 (old scoring, on time = 1 minute
early to 5 minutes late): 78% on time, 6% early, 16% late, and the top rows of the route table.

## 1. Decision

A rider, an advocate or a WeGo planner decides which routes and times need attention. Naming a route
"worst" wrongly is unfair to WeGo and misdirects them. Missing a bad route leaves its riders without
evidence.

## 2. Quantity

Of the scheduled timepoint departures on trips that ran and were tracked, the share that left on
time, for service days December 2 to 30, 2026, by route and by time of day.

- On time is WeGo's own window from its board report: 59 seconds early to 5 minutes 59 seconds late.
- Old and new scoring are always compared under the same window.
- Arrivals at the end of a line are reported separately. Only about 41% have a report near the stop,
  and an early arrival can't count against a route.

## 3. How the rows got here

- Collection runs when GitHub starts each shift, often hours late. In the old data, trips starting
  around 10am were seen 39% of the time, against about 70% at rush hour, and Monday middays 24%.
- A departure is a row only if the bus was matched to the stop. The old scorer needed a report within
  100 m, and buses report about every 30 seconds, so a bus that drove through was often missed: 82%
  of mid-route timepoints had a report within 100 m, but the path between reports passed within
  100 m of 98%. A bus running late has no reason to wait at a timepoint, so the misses may well
  depend on lateness itself.
- If the second timepoint was missed the whole trip was dropped (65% of route 22 trips, 67% of
  route 29, 40% of route 55), and trips starting after midnight were never scored.

## 4. Routes to the answer

- **Plain:** on-time departures over all observed departures.
- **Careful:** the same share, with each route × time of day × weekday/weekend group weighted to its
  share of scheduled timepoint departures.
- Expected: new scoring gives a lower on-time share than old scoring on the same shifts and window,
  because late buses were missed more. Weighting moves the total by less than the scoring fix does.
- Ranges come from the spread between service days, not from counting departures as independent.

## 5. What would change the call

- **Were the misses harmless?** On the same shifts, compare departures only the new scorer finds with
  those both find. A gap of 2 points or less in on-time share: harmless, and said so. More than 2
  points: the old figures are withdrawn.
- **Is a "worst route" stable?** Rank the routes in the first and second half of the window. Below a
  rank correlation of 0.7, no route is named worst, only groups.
- **Is a route worse than the system?** Only if its whole range is below the system figure.
- **Do odd days or cut-off trips drive it?** Leave out December 24 and 25; separately, leave out
  departures due in the 15 minutes before a collection gap, where late buses get cut off. A shift of
  more than 1 point in the total goes in the text.

## 6. Limits known now

One month, in winter, with holidays. A bus that never ran isn't counted as late. A few stops are
poorly matched whatever the method, because buses stop more than 100 m from the mapped point (the
airport, Hickory Hollow, Hillsboro Transit Center). This describes punctuality, not its causes.

## Amendment 1, December 31, 2026 (still before any delay was read)

WeGo publishes its own figures in its monthly board materials: a systemwide bus on-time share each
month and a table by route each quarter. That gives an outside figure to check against, which the
plan above didn't have.

- Compare the system figure, and the order of the routes, with WeGo's latest published ones. The
  periods differ (WeGo's are from before December), so an exact match isn't expected.
- If the system figure is more than 5 points from WeGo's, or a route is more than 10 points from
  WeGo's, find out why before publishing, by opening those rows rather than by reporting the gap.
- The window stays inside one timetable: WeGo's current one runs to January 2, 2027.

## Amendment 2, December 31, 2026 (still before any delay was read)

After the first rebuild most routes had about 85% of their trips scored, but routes 22 (24%),
29 (20%) and 55 (51%) hadn't moved. Many of their trips have two timepoints, the start and the end,
and the feed gives the bus its next trip's label shortly before it reaches the end. So the bus was
never "seen at a later timepoint" and its departure was dropped.

New rule: a trip has also started once the bus has got four fifths of the way from its first stop
to a later timepoint. The existing test for a bus that leaves and is only seen part of the way
(800 m of 1,100 m) still has to come out unscored.

## Amendment 3, December 31, 2026 (after the results were seen)

A separate check rebuilt the main figures from this plan and the data alone, without seeing the
script or its output. Every figure matched. It also found something this plan missed: on routes 22,
29 and 64 every observed departure is a trip's first stop, and across the system first stops are 90%
on time against 78% for later ones. First stops are from 10% to 100% of a route's departures, so part
of any route ranking is only that mix.

Change: routes are also compared like for like, first stops with first stops and later stops with
later stops, each at the route's own mix. A route is called below or above the system only if its
whole range says so both ways. Routes seen only at first stops aren't ranked.
