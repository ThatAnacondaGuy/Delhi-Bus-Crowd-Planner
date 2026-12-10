<!-- Rendered to TECHNICAL_NOTE.md by `python -m src.pipeline.run --until render`. Edit this template, never the .md: every number is a placeholder filled from the pipeline's own output or from config.py. -->
<div align="center">

# Technical note

### How we estimate how crowded a Delhi bus stretch usually is, and how far to trust it

Transport Stack Hackathon 2026 · Phase 1 · Problem 2 · Team Kshama: Aniket Ingale and Ashish Maurya (Ash)

<sub>Run `20261210-1933-01149542` · code `749afe8` · finished 2026-12-10 19:33 IST · every number below is read from that run</sub>

</div>

> **In one paragraph.** From 2,559,899 ONDC app tickets (October 2026) we estimate, for every Delhi bus route, direction, stretch between two stops and half hour, how many people are usually on board, and we show it to riders as a level: *No crowd seen*, *Usually standing*, *Usually crowded* or *No data*. App tickets are about 1 in 44 riders, so we scale them up, never to more than a bus can hold. **No field count was possible**, so we test the model against everything we can compare it with and report the misses beside the hits. Most levels (89% of bus-km) are a Rough guess, and the card says so.

**Contents:** [1 Data](#1-data-and-what-it-cannot-see) · [2 Method](#2-method) · [3 Assumptions](#3-assumptions) · [4 Brief checklist](#4-the-brief-checklist) · [5 App share and the hackathon figure](#5-reconciling-the-app-share) · [6 Validation](#6-validation-and-independent-checks) · [7 Coverage and weak spots](#7-coverage-and-the-least-reliable-areas) · [8 Phase 2](#8-phase-2) · [Appendix](#appendix)

---

## 1. Data and what it cannot see

**Tickets.** One CSV of ONDC app and QR tickets, 1–31 October 2026: 2,559,899 tickets, 2,753,606 passengers, 2,259 route strings. Each row has the route string, boarding and alighting stop names, passengers, fare, time (time-zone aware; we pin every operation to Asia/Kolkata) and, on 48.5% of rows, no vehicle number. Both ticket channels are bought on board and behave as one population, so we never use the missing-vehicle share to scale anything.

Known holes are cut out of every rider count: 2 October (public holiday) and 20 October (Dussehra) as whole days, and three windows (6 October morning, 17–19 October when one channel fell to a quarter of normal, 29 October evening). That leaves 29 clean days of 31.

**Timetable (GTFS).** 2,574 routes for DTC and the cluster operator, one service day for every day of the week. The scheduled times are a template: every stop-to-stop time equals the straight-line distance at a fixed 18 km/h, so they carry no information about real traffic. Direction is not in the feed; it is read from the route name (UP, DOWN, ring markers, A-B pairs).

**GPS.** The October 2026 DTC feed (about 11–12 s between pings for most buses). We do not publish it. We reduce it to one aggregate (the share of scheduled trips that ran, by route, hour and day type, and a run-time ratio) from 10 sample days, and only that aggregate is in the repository.

**Live positions (At my stop only).** The Delhi Open Transit Data vehicle-position feed, fetched by the server at most every 20 seconds. We keep a few recent snapshots in memory to see whether a bus is moving; vehicle plates are replaced by a salted hash in memory the moment a message is decoded, and neither plates nor the access key are logged, stored or served. None of it enters the crowding model.

**Population and boundary (open-data finding only).** WorldPop 2020 1 km population grid for India (Creative Commons Attribution 4.0) and the Delhi boundary from OpenStreetMap (ODbL). They are used only for the residents-per-bus finding in 2.11, never to estimate a crowding level.

**Outside figures** used only as checks: published daily ridership, bus-km and load factor (Economic Survey of Delhi 2025-26; CAG report 4 of 2024), and ten corridors researched without looking at our output.

**What the data cannot see.** Women riding free, pass holders and cash riders are not in app tickets. The month is one festival-season October. There is no count of people on a bus anywhere in it. Everything in this note follows from those three facts.

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="assets/architecture-dark.svg">
    <img src="assets/architecture.svg" alt="System diagram: inputs, pipeline stages, outputs, planner and API, screens" width="900">
  </picture>
</p>

---

## 2. Method

Eight resumable stages (`python -m src.pipeline.run`), each reading and writing tables in one DuckDB file. Each step below says what it does, why, and where it can be wrong.

### 2.1 Resolve tickets to the timetable

Stop names in tickets are free text ("Ito Agcr / Ito", "sec", "stn"). Names are first tidied (common abbreviations such as "stn" are expanded). For each route we then match each name only against that route's own stops: an exact match first, then a fuzzy match with a floor of 78 out of 100. Ties between equally good stops are broken by a second and third comparison; if still tied the ticket is rejected as ambiguous rather than guessed. Route strings that match no route exactly are tried against close aliases (for example the same number without a variant suffix such as STL or EXT) and accepted only when at least 80% of their tickets resolve in stop order on that route.

**Result:** 2,420,185 of 2,559,899 tickets resolved (94.5% of tickets, 94.5% of passengers). The 139,714 rejected are counted by reason in [Appendix A](#a-tickets-that-did-not-resolve). Ticket conservation is a gate: raw = resolved + rejected, per route string.

### 2.2 The travel-time clock

Because the timetable is a template, run times come from tickets. Two tickets bought on the same vehicle, route and day give the real time between two boarding stops. We compare that with the template time and average the ratio by operator and hour (and by route where it has at least 30 pairs).

| Hour of day | DTC: observed ÷ template | Cluster: observed ÷ template |
|---|---|---|
| 06:00 | 0.79 | 0.78 |
| 08:00 | 1.00 | 0.99 |
| 12:00 | 1.24 | 1.13 |
| 18:00 | 1.42 | 1.39 |
| 22:00 | 0.83 | 0.81 |

<sub>From 206,984 ticket pairs. Early morning is faster than the template, the evening peak is about 1.4 times slower.</sub>

**A choice we made after seeing numbers, so we show both.** A pair of consecutive tickets can span two different trips (a rider boards a later bus) or be a batch print. We keep pairs whose ratio is between 0.4-2.5 and drop the rest. The window was chosen after looking at the data, so here is the wider 0.25-4 window: the DTC 18:00 factor would be 1.521 instead of 1.423, and 08:00 would be 1.033 instead of 1.003. The 08:00 value stays near 1.0 under both windows.

**GPS disagrees a little, and we say so.** On weekdays between 05:00 and 21:00 GPS run times are 1.08 to 1.24 times the ticket clock (median 1.16), so real trips are roughly 10–20% slower than our clock. We state this and do not apply it. The ticket clock is measured between boarding stops of paying riders; we have not worked out which clock is closer to the truth, so planner travel times may be a little short.

<p align="center"><img src="assets/fig-travel-time-factor.svg" alt="Observed run time against the timetable by hour, DTC and cluster" width="720"></p>

### 2.3 Which scheduled trips really ran

The timetable lists 80,357 trips a day. DTC's published bus-km is far below what that schedule implies, so dividing riders by *scheduled* buses would spread them too thinly. From GPS we count a trip as run when one vehicle passes at least 80% of the route's stops in order (positions interpolated between pings, within 75 m of a stop). The share that ran is set only where at least 80% of the route's ticket-linked vehicles appear in the feed (1,733 of 2,574 routes). Everywhere else it falls back, in order, to the route's own value, then to the operator's value for that hour and day type, then to the operator's value for the day type. It is never set to 1.

**Result:** about 38% of scheduled trips show up as having run on weekdays. Applied to the timetable, DTC bus-km come to 496,158 a day against 501,000 published, which is an independent check on the trip-ran rule, not something the rule was fitted to (6.4 also says how far the timetable alone was off).

<p align="center"><img src="assets/fig-trips-ran-by-hour.svg" alt="Share of scheduled trips that ran, by hour, from GPS" width="720"></p>

### 2.4 Riders on each stretch

Each resolved ticket is placed on the stretches between its boarding and alighting stops, at the time the bus is on each stretch: purchase time plus the corrected run time from the boarding stop. Purchase time is a good proxy for boarding. Every stretch exists in every window with explicit zeros, so a quiet stretch is a measured zero, not a missing value.

**Alighting correction.** App tickets end at route terminals more often than they start there (people buy near the end of a ride): the median route-direction has 1.36 times as many terminal alightings as the reverse direction has terminal boardings, and one route direction in ten sits at the 2.0 cap (ratios are clamped there, so how far above it the true ratio goes is not visible). We cap terminal alightings at the reverse route's terminal boardings times the route's intermediate-stop ratio, and spread the excess over earlier stops in the same fare slab in proportion to the reverse direction's boardings. If the reverse route has fewer than 5 terminal boardings in the month it is uninformative, so we apply no correction and flag the route instead. Of 1,674 route directions, 1,012 have a known ratio, 816 were corrected (145,061 passengers moved) and 662 are flagged *alighting-sensitive*: their last 2 stretches show a Rough guess at best. The result is published with and without the correction (6.5).

### 2.5 Buses and riders per bus

Riders and buses are counted in a centred 90-minute window, reported every 30 minutes on weekdays (120 and 60 on weekends, where tickets are thinner). Buses on a stretch are the scheduled buses passing in that window times the share that ran. If no bus is scheduled while riders exist, we widen the window by 30 minutes each side, then to the route-hour; if there is still none the cell says "no bus scheduled" and riders see No data. We never divide by a floor value. After the fallback, 0.72% of rider volume has no bus (the gate allows 1%). App riders per bus ℓ is riders divided by buses, per clean day.

### 2.6 Scaling app riders up to people on board

This is the step that matters most and the one we are least able to verify, so we describe it in full.

1. **Operator scale E.** Published daily ridership divided by app passengers resolved per clean day: **34.8** for DTC and **77.2** for the cluster operator. One citywide factor would be wrong: app use differs by operator and by route, so a single factor would put some routes far above what a bus can hold.
2. **Capacity bound per route.** B = a route's crush load divided by the 95th percentile of its weekday-peak app riders per bus, over cells with at least 30 tickets. A route's scale is E or B, whichever is smaller; the operator's E is raised (by bisection, "water-filling") so that the totals still match published ridership. Routes where the bound binds are flagged *scaled to bus capacity (high app use)*: **1,257** routes (847 DTC, 410 cluster).
3. **A ceiling of 3 times E.** Without it, thin cluster routes absorbed riders the model could not justify. With the ceiling, the operator scale reaches 104.4 for DTC and 231.5 for the cluster, the ceiling binds for both, and **59% of published DTC ridership and 73% of published cluster ridership is left unplaced.** We report that instead of forcing the totals to match. The ceiling was a modelling choice; 2× and 5× change 1.4% and 1.7% of levels.
4. **People on board** L = route scale × ℓ, shown as a range that combines the sampling error (day-to-day variation) and the scale uncertainty (0.7–1.3 times the route scale, upper end capped at B). Displayed people on board are capped at the crush load, with a flag *full: real demand is likely higher*.

What the caps mean: on capped routes the crowding we show is a **conservative, lower estimate**. We may under-call a crowded bus; the design avoids the opposite error.

### 2.7 Levels and evidence

Levels use each route's bus mix (seats, rated total, crush; Appendix B). *No crowd seen*: L below 70% of seats, because reserved seats are rarely free. The name says what we saw, not what we promise: it is always a rough guess. *Usually standing*: L up to the rated total. *Usually crowded*: L above the rated total. Mixed fleets use share-weighted thresholds.

Every cell also carries an evidence state:
- **Seen often in tickets:** the level is the same across the whole range, and the cell has at least 6 tickets behind it.
- **Rough guess:** the range spans two levels, or the route is flagged *low app use* (app riders per scheduled trip below 33% of the shared-stretch median). A quiet count on a route that does sell app tickets is evidence of a quiet bus, so *No crowd seen* is allowed, as a rough guess.
- **No data:** the route's app riders per scheduled trip are below the network 25th percentile, or no bus is scheduled. It is never shown as comfortable.

**The evidence rules for display** (`src/routing/evidence_mask.py`, one helper used by the planner and the API; thresholds are team choices, not measurements, in `config.py`):
- A stretch-window with **no bus that ran**, or with **fewer than 1 ticket seen**, is No data. A quiet count with no rider behind it, or a division by no buses, is not evidence of a quiet bus.
- *Seen often in tickets* needs at least **6** tickets. Below that the best a cell can be is a Rough guess.
- Result over all 3,384,288 stretch-half-hours in the table: No data goes from 9.6% to **33.5%**; firm cells from 9.2% to **3.5%**; the rest, 63.0%, is a Rough guess. 246,090 of the stretch-windows have no bus that ran. These shares count every stretch-half-hour, including the small hours, so they differ from the bus-km shares in section 7, which weight by service.
- "Usually seats" was renamed *No crowd seen* and "Based on many tickets" *Seen often in tickets* so the words do not promise more than the tickets show.

There is no shrinkage and no bunching factor: sparse cells are handled by the wider windows and these rules.

### 2.8 The planner

A frequency-based round search suits buses that run to headways, not timetables; waits are half the headway from buses that really ran. The planner returns three roles:

- **Fastest.**
- **Less crowded:** within the larger of 15 minutes or 30% of the fastest, with the fewest minutes crowded and then standing, using the upper end of the range. Not offered if more than half of it is No data, or if its advantage rests on legs flagged *low app use*, or (range rule) if the two options' ranges overlap: it is offered only when its upper end is better than the fastest option's lower end, otherwise the options are treated as about the same and no trade-off card is shown, only the Fastest.
- **Leave later** (+10 to +40 minutes): offered only if the later trip's whole range is in a better level, the route still runs, and, under the same range rule, its ranges do not overlap the fastest option's.

The **headline** level is the worst level the rider spends at least 5 minutes in, with the crowded stretch named. If more than 50% of the ride is No data, the headline is *No data* (it is never *No crowd seen* over a mostly unknown ride). Routes with fewer than 3 scheduled trips a day are timetable-only and are not used by the planner (they remain in all tables and in the operator view). Before 5:00 and after 23:00 options are marked "timetable uncertain".

### 2.9 The operator view

For each route-direction and departure window, we walk one extra bus down its route at the times it reaches each stretch (buses become S + 1), and count the riders whose level improves and the *crowded rider-minutes* removed. Weekdays and weekends are ranked separately. On weekdays the best single extra trip for DTC is route **578DOWN at 08:30**, removing about 19,589 crowded rider-minutes and moving about 7,363 riders down a level; for the cluster it is **539UP at 18:30** (16,940 and 8,867). These are model estimates scaled from app tickets, not counts.

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="assets/how-it-works-dark.svg">
    <img src="assets/how-it-works.svg" alt="One ticket becomes a crowding level in five steps" width="900">
  </picture>
</p>

### 2.10 At my stop

The screen for a rider standing at a stop (`src/live/`, `src/api/stops.py`). `/v1/stops/near` and `/v1/stops/search` return stops grouped by name within 100 m, each with its **sides** (the stops of a group, named by where their buses go). `/v1/stops/{stop_id}/next` returns the next buses there.

- **Live rows.** For each route through the stop, the live buses are placed on the route line (a bus more than 100 m from it is not placed) and checked for forward movement over about a minute; a bus waiting at its first stop, not moving, or whose last position is older than five minutes is not given minutes. The rest get a range, for example "4-7 min", from the bus's distance along the route and the corrected clock of 2.2. The band is as wide as the error we measured on recorded buses (6.8): 2.5 minutes either side under 8 minutes out, 5.0 for 8 to 15, 8.5 for 15 to 30; a bus more than 30 minutes away is not given a live time and the stop shows the timetable instead.
- **Timetable rows** are routes with no live bus, at their scheduled time up to two hours ahead, labelled **Timetable** with a note that only about 38% of scheduled weekday trips were seen running in October. After 21:00 and before 05:00 fewer buses report live and the rows say so.
- **Rider reports.** A rider can tap *seats*, *standing* or *packed* for a route at a stop (`POST /v1/reports`, `GET /v1/reports/summary`, `src/api/reports.py`). Reports are stored in a local SQLite file kept out of git and out of the Space bundle, limited per device and per day, and the device address is never stored (only a keyed hash that changes each day). They are shown separately as "Rider reports (not in the model)" and never change a level, a plan or any file the model reads. The Space disk is ephemeral, so reports there last until the Space restarts.
- **Status.** The feed is *live* under a minute old, *stale* up to five minutes, then *offline*; the screen shows which, and offline means timetable rows only.
- **The level on a row** is the usual crowding on the ride from this stop onward (about 20 minutes or twelve stops) for that route and hour, from the same masked table as the planner (2.7). It is usual crowding, not the load on that bus. How close the ranges come to what happened is measured on recorded days (6.8), not yet on live buses; they are shown as ranges, not minutes.

### 2.11 Residents per bus that ran (open data)

`python -m src.pipeline.findings` joins the WorldPop 2020 1 km grid to the timetable and to the trips-that-ran share of 2.3 (definitions fixed in the module before any ranking was read).

- **Cells.** Populated 1 km cells whose centre is inside the Delhi boundary: 1,969 cells and 19,771,808 residents in the grid's own model.
- **Buses.** Distinct scheduled trips that enter an 800 m buffer around the cell centre, each counted once per route (not once per passing), at the weekday share of that route-hour seen running in GPS. School and DAF routes, and routes with fewer than 3 trips a day, are left out, as in the planner. Route-hours with no GPS of their own use the pipeline's fallback share (operator and hour, then operator and day).
- **Ranking.** Residents divided by that count of trips that ran. Not ranked, and reported on their own: cells under 2,000 residents; cells where the timetable lists buses but GPS saw none run (18 cells, 133,962 residents); cells with fewer than 1 bus a day that ran in our model, where one GPS sample moves the ratio too far (2 cells, 7,970 residents); and cells with no scheduled bus in the buffer (398 cells, 1,443,991 residents, so 92.7% of residents have a scheduled bus in reach). The 800 m radius, the population floor and the one-bus floor are team choices.
- **Result.** 1,364 cells are ranked; the median is 19 residents per bus that ran. The most is the cell around **IGNOU**, about 6,322 residents per bus that ran. The central cells have the fewest, because few people live where many buses pass; the grid counts residents, not people who work, study or visit.
- **Caveats.** A modelled 2020 grid, not a stop catchment; bus services only (Metro and RRTS not counted); cells on the boundary may be served by stops outside Delhi that the timetable does not cover. Population does not predict our crowding levels (an exploratory check outside the pipeline, over 3,772 stops with enough weekday evening windows, gave a Spearman correlation of about -0.01), so it is not an input to them.
- **Supply, in one sentence.** DTC's published bus-km and our GPS check agree on about 43-44% of the timetable (6.4), DTC only, the published figure being DTC's own.

Population: WorldPop (www.worldpop.org), 2020 1 km grid, CC BY 4.0, DOI 10.5258/SOTON/WP00647. Boundary: (c) OpenStreetMap contributors, ODbL. The ranked list and every cell are in `data/processed/findings.json` and `findings_cells.csv`, and are served at `/v1/findings`; `/v1/findings/cells` returns every cell as GeoJSON (rank 1 is the most residents per bus that ran; unranked cells carry the reason) for the map on the operator view.

### 2.12 Nearby places (OpenStreetMap)

`python -m src.pipeline.context` counts, for every stretch (the line between two consecutive stops of a route), the OpenStreetMap places within 400 m of that line, and writes aggregate counts to `data/processed/stretch_context.json`.

- **Source.** The Delhi (National Capital Territory) extract published by OpenStreetMap France, downloaded once into `data/raw/osm/` (about 27 MB, ODbL, not committed). The public Overpass server refused this machine, so the extract is the fallback; it is read with a small dependency-free PBF reader (`src/pipeline/osmpbf.py`).
- **What is counted.** Metro stations, other railway stations, colleges and universities, hospitals, markets and malls, offices and schools: 4,151 places inside the Delhi boundary after merging duplicates (same kind and name within 150 m; stations within 400 m). Ways are placed at the centre of their bounding box. Relations (multipolygons) are not read, so a campus mapped only as a relation is missed and every count is a floor; OpenStreetMap is volunteer-mapped and uneven (offices and schools are the least complete).
- **Per stretch.** A place counts when it is within 400 m of the stretch line (point to line distance). 12,080 of 15,119 stretches have at least one. The same place near two consecutive stretches counts in both, so the counts of neighbouring stretches must not be added.
- **Words.** The planner's stretch sheet and the At my stop rows carry `why` and `why_hi`: "Nearby: 1 metro station · 2 hospitals", at most three kinds in a fixed order, with minimum counts for offices (5) and schools (2). The wording is "nearby" because 2.13 finds no clear link between these places and how crowded a stretch is. The Hindi wording needs a native speaker's review.

### 2.13 Surprising findings

`python -m src.pipeline.surprises` (also run by `src.pipeline.findings`) asks whether rain, festival days and nearby places go with more crowding. Every result is marked **clear**, **weak** or **no effect**, with its sample size, in `findings.json` (`surprises`) and on the operator view. The rules were written into the module before any result was read.

- **Rain.** Open-Meteo archive, hourly precipitation for one point in central Delhi in October 2026 (CC BY 4.0, non-commercial use; ERA5 reanalysis). A rainy hour has at least 1 mm. Each rainy weekday hour (06:00 to 21:59, outside the data holes listed in section 1) is compared with the average dry weekday hour at the same time of day; the 95% range resamples whole days, because the rainy hours of a day are not independent. "Clear" needs the range to exclude zero, an effect of at least 5% and at least 5 rainy days.
- **Festival days.** The days in our calendar that are cut out of the model, 2 October (Gandhi Jayanti, a public holiday) and 20 October (Dussehra), against the dry ordinary weekdays, 06:00 to 18:59. With two days no interval is claimed: "clear" means both days lie outside the ordinary weekdays' range on the same side and the mean differs by at least 10%.
- **Nearby places.** The share of weekday peak-hour (08:00-10:00, 17:00-20:00) stretch-windows that the table rates crowded, among those it can rate (after the evidence mask), for stretches with a place of that kind within 400 m against those without; stretches with a stop outside the Delhi boundary are left out. The 95% range resamples stretches. "Clear" needs the range to exclude zero and a gap of at least 2 points. There is no adjustment for route, time of day or stop spacing.

| Comparison | Result | Estimate (95% range) | Sample |
|---|---|---|---|
| Festival days, app riders | **clear** | -51% | 2 days against 11 |
| Festival days, app riders per bus | **clear** | -22% | same |
| Rainy hours, app riders | **weak** | -5.3% (-8.0 to +4.0) | 21 hours on 4 days against 241 dry hours |
| Rainy hours, app riders per bus | **no effect** | +0.3% (-2.3 to +3.8) | same |
| Heavy-rain days (at least 15 mm), app riders | **no effect** | -2.8% | 3 days against 11 |
| Hospital within 400 m, crowded share | **weak** | -1.1 points (-1.6 to -0.7) | 5,357 stretches against 6,308 |
| Metro station within 400 m | **weak** | -1.8 points (-2.3 to -1.3) | 4,058 against 7,607 |
| College or university within 400 m | **no effect** | -0.1 points (-0.7 to +0.6) | 2,162 against 9,503 |

2 of the 13 comparisons we ran are clear, 5 weak and 6 show no effect (the others are in `findings.json`). "No effect" means we cannot detect one with this sample; it is not proof that there is none. These are app tickets (about 1 in 44 riders) from one month, so the festival and rain results rest on a few days, and "riders per bus" counts buses that sold at least one app ticket that hour, not buses on the road. None of this says why.

Weather data by Open-Meteo.com (CC BY 4.0). Places: (c) OpenStreetMap contributors, ODbL.

---

## 3. Assumptions

Every constant below lives in code, mostly in [`src/pipeline/config.py`](../src/pipeline/config.py), with its source. The last column is from the sensitivity runs in 6.5 (share of commuter-facing cells whose level changes).

| Assumption | Value | Where | Why | If it is wrong |
|---|---|---|---|---|
| 12 m AC bus: seats / rated total / crush | 35 / 63 / 100 | `BUS_SPECS` | DTC e-bus tender and CESL tender (seats); Tata and Switch data sheets (rated total); DTC tenders "peak loading of over 100" (crush) | Capacity ±10%: 0.4% / 0.3% of cells |
| 9 m DEVI bus | 23 / 36 / 42 | `BUS_SPECS` | Press reports of the DEVI order (23 seated, 13 standing); highest stated 9 m capacity | As above |
| 12 m non-AC CNG bus | 37 / 63 / 100 | `BUS_SPECS` | The seat figure has the weakest source | As above |
| "Comfortable capacity" alternative | 12 m 77, 9 m 32 | `BUS_SPECS` | Seats plus four standees per m², the CESL off-peak cap | 1.7% of cells |
| *No crowd seen* below this share of seats | 70% | `SEATS_FRACTION` | Reserved seats are rarely free | Not varied |
| Evidence rules for display | No data under 1 ticket or with no bus that ran; *Seen often in tickets* from 6 tickets | `T_SHOW`, `T_FIRM` | A quiet count with no rider behind it is not a quiet bus; team choices, not measurements | No data 10% before the rules, 33% after (2.7) |
| Residents-per-bus buffer and floors | 800 m; 2,000 residents; 1 bus a day that ran | `RADIUS_M`, `MIN_POPULATION`, `MIN_RAN_TRIPS` in `findings.py` | Team choices for the open-data finding (2.11) | Changes which cells are ranked, not any crowding level |
| Scale range around a route's scale | 0.7–1.3 × | `SCALE_RANGE` | Honest width for the scale uncertainty | E −30% / +30%: 9.2% / 8.2% |
| Capacity bound | 95th percentile, cells with 30+ tickets | `BOUND_PERCENTILE`, `BOUND_MIN_TICKETS` | Stops a thin route absorbing impossible loads | Bound off: **38.5%** |
| Operator scale ceiling | 3 × E | `E_SCALE_CEILING_MULT` | Stops unbounded scale on thin routes; leaves ridership unplaced | 2×: 1.4%; 5×: 1.7% |
| Load window, weekday / weekend | 90 min every 30; 120 min every 60 | `WINDOWS` | Enough tickets per cell without blurring the peak | Not varied |
| Widen when no bus is scheduled | ±30 min, then route-hour | `SUPPLY_WIDEN_MIN` | Never divide by a floor | Gate: under 1% of volume |
| Ticket-pair ratio window | 0.4-2.5 (alternative 0.25-4) | `PAIR_RATIO_BOUNDS` in `network.py` | Drop pairs that span two trips | DTC 18:00 factor 1.423 vs 1.521 |
| A trip counted as run | at least 80% of stops, in order | `GPS_TRIP_STOP_SHARE` | A conservative definition of a trip that ran, fixed before we compared bus-km with the published figure; the agreement in 6.4 is an independent check that corroborates it, not the reason for the rule | Not varied |
| GPS used for a route | at least 80% of its linked vehicles in the feed | `GPS_COVERAGE_MIN` | Avoids a share built on a few buses | Fallback chain (2.3) |
| 9 m bus rule | route starts with D-, or at least 50% of vehicles that sell 5+ tickets on D- routes | `DEVI_ROUTE_SHARE`, `DEVI_VEHICLE_MIN_TICKETS` | The D- routes are DEVI buses; the rest is an inference | 90%: 0.4% |
| Alighting correction | ratio clamped to 0.5–2.0; reverse uninformative under 5 boardings | `ALIGHTING_MIN_REVERSE_BOARD` | Corrects terminal asymmetry without erasing it | Correction off: 1.0% |
| Low app use / No data | under 33% of the shared-stretch median; under the network 25th percentile | `LOW_APP_USE_FRACTION`, `NO_DATA_PERCENTILE` | Quiet is not the same as unknown | Not varied |
| Published ridership | DTC 2,429,000, cluster 1,530,000 a day | `PUBLISHED_RIDERSHIP` | Economic Survey of Delhi 2025-26 | Scales every level; see 6.5 |
| Planner thresholds | slack 15 min or 30%; headline from 5 min; No data above 50%; routes under 3 trips a day skipped | `config.py`, `planner.py` | Planner rules, not data | Product choices |

---

## 4. The brief checklist

The Problem 2 brief names six things to handle. For each: what we did, the evidence and what risk remains.

| Item in the brief | What we did | Evidence | Remaining risk |
|---|---|---|---|
| **Running count per trip** | Not used. We estimate people on board per stretch and half hour, then divide by buses. | App tickets are about 1.2 per scheduled trip (95,782 a weekday for 80,357 trips), so a per-trip count would be nearly all zeros and ones. | One bus can differ from the average of its window; "usually" is the claim. |
| **Pass and free riders** | Not in app tickets. We scale app riders to published daily ridership, which we take to include them, then cap at bus capacity. | The app-share reconciliation (section 5); women's free journeys are about 43% of published ridership, rough. | App users may ride different routes and hours from free-ride and pass users; the scale is by operator and route, not by rider type. If published ridership excludes them, buses are fuller still. |
| **Planned vs actual alighting** | A ticket gives the stop the rider paid to, not where they got off. We correct the one asymmetry we can see: terminal alightings. | Median terminal ratio 1.36; 816 routes corrected, 145,061 passengers moved; 662 routes flagged. | Mid-route differences are not measured. Correction off changes 1.0% of cells. |
| **Bus size (12 m vs 9 m)** | Seats, rated total and crush by bus type, per route mix (Appendix B). | D- routes are DEVI 9 m buses (302 route rows, high confidence); 222 more by a vehicle rule (inference); capacity ±10% changes 0.4% of cells. | The 12 m non-AC seat count has a weak source; the vehicle rule is an inference. |
| **Thin routes and hours** | Evidence state on every cell; wider windows; no shrinkage; No data where tickets are too few; planner skips timetable-only routes. | 4.7% of bus-km rests on many tickets, 89% is Rough guess, 6.4% No data; 603 routes are No data. | Most of the network is a Rough guess. Two weeks apart, 76% of cells keep their level. |
| **Simple display** | Three option cards; a word, dots and a colour for every level; Hindi for chips, roles and the headline sentence; plain evidence labels; a Why? sheet. | 16 px text, 48 px tap targets, no raw percentages shown. | Not tested with real riders. Stop names stay in English as in the timetable. |

---

## 5. Reconciling the app share

We say app tickets are about **1 in 44** riders, or **2.3%** of published ridership of 3,959,000 riders a day. The hackathon pages put e-ticketing at **3%–4%** of bus tickets. Both can be true, because the two shares have different bases.

- Ours divides by *all riders* (published ridership).
- Theirs divides by *bus tickets*, and a free ride or a pass is a rider but not a ticket.
- If app tickets are 3% of tickets while being 2.3% of riders, then 25% of riders are outside the ticket base. At 4% it is 43%.
- The Economic Survey reports 56.21 crore free journeys by women in 2025-26 up to February. Spread over 334 days, that is about 16.8 lakh a day, roughly 43% of published ridership. That sits inside the range above.

This is consistent, not proven: pass holders are counted nowhere we can see, the period end and the year of the cluster figure differ, and the free-ride number is a rough division. What matters for the product is the direction of the error. Free and pass riders are missing from the tickets, so buses can only be **fuller** than the tickets alone suggest, and every Why? sheet says so.

---

## 6. Validation and independent checks

**No field count was possible.** The team is in Pune and no on-bus count of Delhi buses is public. So none of the checks below measures how close a level is to the truth on a given bus. They test whether the model behaves the way an honest model of Delhi buses must, and where it does not, we say so. We never use the word "accuracy" for a level. Live arrival times are different: recorded positions show when a bus really reached a stop, so 6.8 measures those.

### 6.1 Checks that stop the run (gates)

| Gate | Result |
|---|---|
| Ticket conservation (raw = resolved + rejected, per route string) | pass |
| Rider-minutes in the output equal the resolved tickets' rider-minutes (limit 0.5%) | pass; difference 0.020% |
| Rider volume with no bus after the fallback (limit 1%) | pass; 0.72% |
| Modelled hourly run times within 15% of ticket-pair run times | pass; worst 6.1% |
| Time-zone invariance, schema, no NaN or infinity | pass |
| The stored result is rebuilt exactly from the inputs | 3,384,288 of 3,384,288 rows identical |

### 6.2 Expectations written down before the first full run

`validation/expectations.yaml` was committed before any model output existed, each item with a source. Misses are reported, not tuned away.

| Expectation | Result |
|---|---|
| Morning peak in 08–10, evening peak in 17–20 | **Hit.** Busiest hours 09:00 and 19:00 |
| Weekend lower, flatter, with a later peak | **Hit** on all three |
| Radial routes busier inbound in the morning, outbound in the evening | **Hit.** 79.7% and 78.3% of 359 route pairs |
| DTC bus-km within ±20% of 501,000 a day | **Hit.** Model 496,158 (band 400,800–601,200), once GPS measured the trips that ran; the timetable alone was a miss (6.4) |
| Fleet load factor inside the published 0.78–0.89 band | **Miss.** Model 0.54 (6.4) |
| Ten researched corridors | 6.3 |
| GPS stop-time activity rises with boardings and alightings | Not built in Phase 1; not counted as a miss |

<p align="center"><img src="assets/fig-levels-by-hour.svg" alt="Share of weekday bus-km by crowding level, by hour of day" width="760"></p>

### 6.3 The corridor check, and why 10 of 10 is weak

We researched ten busy corridors without looking at our output and wrote them down: 2 strong, 4 moderate, 4 weak evidence. A corridor counts as a hit if at least one of its mapped stretches is in the top decile of weekday crowded rider-minutes per km in its stated peak.

By that rule: strong 2 of 2, moderate 4 of 4, weak 4 of 4, **10 of 10 in all**. **That rule turned out to be too easy.** Each corridor maps to many stretches, so picking the same number at random would already give 10.0 of 10 hits (seeded simulation, 2000 draws per corridor, seed 25, stretches drawn without replacement from the 12,603 weekday stretches with service). We keep the rule because we pre-registered it, and report two stricter readings:

- **Enrichment:** on average 19.0% of a corridor's mapped stretches are in the top decile, against 10% by chance.
- **Both ends on the corridor:** 7 of 10 hit.

<p align="center"><img src="assets/fig-corridor-check.svg" alt="Corridor check against its chance baseline" width="720"></p>

### 6.4 Published figures and the load-factor bracket

**Bus-km: hit, but only after we measured the trips that ran.** With the timetable alone, the same check was a miss: scheduled DTC bus-km are 1,147,445 a day, 2.29 times the 501,000 published, which implies that only about 44% of scheduled service ran. We did not tune a parameter to close that gap. We replaced the assumption that every scheduled trip runs with a measurement: the GPS trips-that-ran layer (2.3), whose rule for a run trip was fixed beforehand. With it, the share that ran is 43% (bus-km weighted) and the modelled 496,158 a day falls inside the band. Published bus-km and GPS are independent sources that agree on how much service ran, which is the best evidence we have that the bus supply is roughly right.

**Load factor: miss.** Weekday passenger-km over seat-km is 0.54 for the model as it stands (DTC 0.55, cluster 0.51), below the published 0.78–0.89. The definitions differ (DTC computes load factor from revenue against seating capacity; the cluster figure uses another formula), so this is a rough check. Two cases bracket the published band:

| Case | Weekday load factor |
|---|---|
| Model as it stands: no bus above crush load; riders no bus can carry are left unplaced | 0.54 |
| Capacity bound off, all published ridership placed, people on board capped at crush | 1.07 |
| Capacity bound off, all published ridership placed, uncapped | 1.70 |
| Published band | 0.78–0.89 |

Published ridership, the trips GPS shows ran, and a bus's crush capacity **do not fit together**: placing all published riders on the buses that ran needs more people per bus than a bus can hold. The model never exceeds crush load, so on capped routes the crowding it shows is a conservative lower estimate, and the true load factor lies between the two cases. We did not tune anything to close this gap.

<p align="center"><img src="assets/fig-load-factor-bracket.svg" alt="The model's load factor and the full-allocation load factor around the published band" width="760"></p>

### 6.5 Sensitivity: what moves the levels

Share of commuter-facing cells whose level changes when one assumption moves.

| Change | Cells whose level changes |
|---|---|
| Operator scale E down 30% | 9.2% |
| Operator scale E up 30% | 8.2% |
| **Capacity bound switched off** | **38.5%** |
| "Comfortable capacity" thresholds instead of rated totals | 1.7% |
| Bus capacity −10% / +10% | 0.4% / 0.3% |
| 9 m vehicle rule at 90% instead of 50% | 0.4% |
| Scale ceiling 2× / 5× instead of 3× | 1.4% / 1.7% |
| Terminal alighting correction switched off | 1.0% |

The capacity bound is the assumption that matters. Everything else moves under one cell in ten.

### 6.6 Repeatability: do two different weeks agree?

We split the weekdays into four blocks (5–9, 12–16, 21–23 and 26–30 October), rebuild the levels from each block alone, and compare two blocks at a time, weighted by riders. The word "accuracy" is not used.

| Comparison | Result |
|---|---|
| **Two different weeks, each alone** (headline) | **76.2%** of rider-weighted cells keep their level; load correlation **0.78** |
| A held-out week against the range built from the others | lands **inside our range in 62.6%** of cells |
| One week left out of the full month (secondary) | 94.7% unchanged; correlation 0.96 |

The last row looks better but is not independent: the runs share three weeks of data. The honest figure is the first one. A range that contains the held-out week only 63% of the time is **not** a confidence interval, and we do not describe it as one.

**Other cross-checks.** Tickets with a vehicle number and tickets without one (two halves of the data) correlate at 0.86 on 14,299 route-hours, so the missing vehicle number does not bias what the tickets say. GPS run times against the ticket clock are in 2.2.

### 6.7 What we did not validate

Choice stability for alternatives with the same origin, destination and hour is not measured. The GPS stop-time check is not built. The figures above never measure a level against a real count.

### 6.8 Live arrival ranges against recorded buses

Unlike the crowding levels, the live arrival ranges of 2.10 can be checked against what happened, because recorded positions show when a bus actually reached a stop. `python -m src.live.backtest` does this on 5 recorded GPS days (3 weekdays and 2 weekend days of October), writes `data/processed/arrival_accuracy.json` and is repeatable (a seeded sample).

- **Method.** On each day, every 15 minutes from 06:00 to 22:00, the same arrival engine that serves At my stop is given only the positions recorded up to that moment, for the routes through 30 randomly chosen stops with at least three routes, and says when each shown bus will arrive. The recorded positions afterwards give the moment that same bus's position along its route reached the stop (linear between two consecutive reports). Error is actual minus predicted: positive means the bus was later. The recorded day files are opened read-only and only aggregates are kept.
- **Result.** 29,388 arrivals were timed. 80% came inside the range shown to the rider (the shown whole minutes; an arrival that rounds to a shown minute counts as inside), 12% later and 7% earlier than the range. The median absolute error is 2.0 minutes.

| Predicted how far out | Arrivals timed | Inside the shown range | 80% of errors within | Half-width shown |
|---|---|---|---|---|
| under 8 min | 12,231 | 76% | 2.3 min | 2.5 min |
| 8 to 15 min | 7,089 | 83% | 5.0 min | 5.0 min |
| 15 to 30 min | 10,068 | 83% | 8.2 min | 8.5 min |

The shown half-width is set to the measured 80th-percentile error, rounded up to the next half minute, so about four in five arrivals should land inside the range and one in five will not: the range is not a guarantee. A first run with narrower ranges (2.2, 4.5 and 6.5 minutes) put only about three arrivals in four inside, so they were widened to the figures above and the check was run again. Further out, the error grows, which is why a bus more than 30 minutes away is not given a live time.

- **No-shows.** 5.3% of the buses shown with minutes did not reach the stop within an hour. That counts a bus that went silent, left its route or ended its trip, so it is an upper bound on buses that skipped the stop. 897 further arrivals could not be timed (the reports around the crossing were more than four minutes apart) and are left out of the error figures.
- **What this does not cover.** Buses that arrived but were never shown with minutes (waiting at the first stop, not moving, or off the route line) are not measured, and neither are ring routes. The run-time factors the engine uses were fitted on the same October days, so this checks the method on recorded positions, not a fully held-out week, and it says nothing about live feed delays on the day.

---

## 7. Coverage and the least reliable areas

Share of scheduled bus-km by level, from `coverage.csv` (both operators):

| | No crowd seen | Usually standing | Usually crowded | No data |
|---|---|---|---|---|
| Weekday 08:00–11:00 | 53.4% | 29.4% | 12.7% | 4.5% |
| Weekday 11:00–17:00 | 80.1% | 10.3% | 2.0% | 7.5% |
| Weekday 17:00–21:00 | 63.5% | 23.3% | 9.2% | 3.9% |
| All weekday | 69.6% | 17.9% | 6.2% | 6.3% |
| All weekend | 77.7% | 13.5% | 2.3% | 6.4% |

These are the pipeline's levels **before** the evidence rules of 2.7; the rules then turn the cells with no bus that ran or no ticket into No data (to 33% of all stretch-half-hours).

93.6% of scheduled bus-km has a level riders can see; **4.7% rests on many tickets, 89.0% is a Rough guess and 6.4% is No data.**

**Where to trust it least**, with the number for each:

1. **Anywhere with few tickets.** Rough guess is the common case, not the exception, and only 3.5% of stretch-half-hours have the 6 tickets that earn *Seen often in tickets*. Weekends are thinner than weekdays.
2. **Routes the capacity bound caps:** 1,257 routes. Their crowding is a lower estimate; 59% of DTC and 73% of cluster published ridership is unplaced, so cluster loads are, if anything, understated.
3. **Terminal-end stretches** of the 662 alighting-sensitive routes (last 2 stretches).
4. **No-data routes:** 603 routes fall below the network's 25th percentile of app riders per scheduled trip.
5. **Unresolved tickets:** 139,714 tickets (94.5% resolved overall); 164 route strings with at least 50 tickets resolve under 80% and hold 5.9% of all tickets.
6. **Special services:** 127 office-special, 65 school and 44 DAF routes run on their own pattern; the planner treats them with the rest of the network and the operator view flags them.
7. **Bus type:** 222 route rows get their 9 m status by inference from vehicles.
8. **Hours.** Before 5:00 and after 23:00 timetables are uncertain and we mark the options so.
9. **Where GPS has no say.** GPS covers 1,733 of 2,574 routes; 8% of weekday bus-km uses a fallback share of trips that ran.
10. **One month.** October 2026 includes Navratri, Dussehra and the run-up to Diwali.

---

## 8. Phase 2

What we would do with more time, in order of how much it would change the answer:

1. **Replace the scale assumption with a measurement.** A small on-bus count on a few corridors, with the transport department's help, would turn the unverifiable step (2.6) into a calibrated one.
2. **More months of tickets**, so more cells move from Rough guess to many tickets and seasonal effects can be separated.
3. **Link a ticket to its exact trip with GPS stop times** (the stop-time check we designed and did not build), to replace the share-that-ran estimate with a per-trip one and to settle which clock, ticket or GPS, is right.
4. **Use free-ride and pass counts** if the operator can share them by route, to scale by rider type.
5. **Extend the arrival check.** 6.8 measured the live arrival ranges of 2.10 on recorded days. A held-out week and the delay of the live feed on the day are still unmeasured, and live load per bus is still missing, so levels are "usually" and not yet "now".
6. **Full Hindi stop search** and user testing with real riders.
7. **A hosted service** that can serve many riders at once, in place of the free static demo.

---

## Appendix

### A. Tickets that did not resolve

| Reason | Tickets |
|---|---|
| Stop name matched no stop on the route | 62,309 |
| Route string matched no route | 36,819 |
| Alighting stop before boarding stop (reversed) | 20,604 |
| Two stops equally likely (ambiguous) | 16,245 |
| Boarding and alighting stop the same | 3,737 |
| **Total rejected** | **139,714** |

### B. Bus specifications

| Bus | Seats | Rated total | Crush | Comfortable |
|---|---|---|---|---|
| 12 m AC (electric or CNG) | 35 | 63 | 100 | 77 |
| 9 m DEVI | 23 | 36 | 42 | 32 |
| 12 m non-AC CNG | 37 | 63 | 100 | 79 |

Route bus mix is decided by: DEVI route name (302 route rows); the vehicle rule (222); the bus's AC flag in tickets (1331); otherwise the default (719).

### C. Glossary

- **Stretch.** The road between two consecutive stops of a route.
- **Window.** A centred 90-minute span, reported every 30 minutes on weekdays.
- **People on board (L).** Estimated people on a bus on a stretch in a window, with a range.
- **Rated total.** Seats plus the standing places a bus is rated to carry. **Crush load** is the most it can physically hold.
- **Crowded rider-minutes.** Riders on Usually-crowded cells times the minutes they spend there.
- **Evidence state.** *Seen often in tickets*, *Rough guess* or *No data*.
- **Residents per bus that ran.** Residents of a 1 km cell divided by the scheduled trips within 800 m, each counted at the share of its route-hour GPS saw running (2.11).

### D. Reproduce

```bash
git clone https://github.com/ThatAnacondaGuy/Delhi-Bus-Crowd-Planner && cd Delhi-Bus-Crowd-Planner
uv venv --python 3.12 && source .venv/bin/activate && uv pip install -r requirements.lock
# put October-Delhi.csv in data/raw/ and the GTFS folder in data/raw/gtfs/
python -m src.pipeline.run        # resumable; the last stage renders this note
python -m pytest
# optional open-data finding: put ind_ppp_2020_1km.tif (WorldPop, CC BY 4.0) in data/raw/worldpop/
python -m src.pipeline.findings  # writes data/processed/findings.json and findings_cells.csv
# optional nearby places and surprising findings (downloads about 27 MB from OpenStreetMap France, ODbL; a few KB from Open-Meteo)
python -m src.pipeline.context --download
python -m src.pipeline.surprises --fetch-weather
python -m src.live.backtest      # arrival accuracy on recorded GPS days (needs the recorded day files)
```

### E. Sources

- Economic Survey of Delhi 2025-26, chapter 12 (transport): <https://delhiplanning.delhi.gov.in/sites/default/files/Planning/12_chapter_12_transport.pdf>
- CAG, Performance audit of DTC, Report 4 of 2024.
- DTC e-bus tender (cl. 28.2), CESL tender, JBM Ecolife release, PTI report on DEVI buses (seats and capacities).
- WorldPop, 2020 1 km population grid (CC BY 4.0), DOI 10.5258/SOTON/WP00647: <https://www.worldpop.org>
- OpenStreetMap contributors, Delhi boundary (ODbL): <https://www.openstreetmap.org/copyright>
- OpenStreetMap contributors, Delhi extract from OpenStreetMap France (ODbL): <https://download.openstreetmap.fr/extracts/asia/india/national_capital_territory_of_delhi-latest.osm.pbf>
- Open-Meteo.com archive API, hourly precipitation (CC BY 4.0, non-commercial use): <https://open-meteo.com/en/docs/historical-weather-api>
- Delhi Open Transit Data, vehicle positions: <https://otd.delhi.gov.in>
- Transport Stack hackathon pages and Problem 2 brief: <https://delhi.transportstack.in/hackathon/>

<sub>**Data: Transport Stack / IIIT Delhi; ticketing from ONDC e-ticketing.** Aggregates only: no ticket-level or vehicle-level data is published.</sub>
