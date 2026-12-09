<!-- Rendered to README.md by `python -m src.pipeline.run --until render`. Edit this template, never README.md: every number below is a placeholder filled from the pipeline's own output. -->
<div align="center">

# Delhi Bus Crowding Planner

### Stand at any Delhi bus stop: see which buses are coming, which side to wait on, and how crowded the ride from here usually is. Honestly, with "no record" when we do not know.

[![Transport Stack Hackathon 2026](https://img.shields.io/badge/Transport%20Stack%20Hackathon%202026-Problem%202-1f4e79)](https://delhi.transportstack.in/hackathon/)
[![Python 3.12](https://img.shields.io/badge/python-3.12-0f766e)](requirements.lock)
[![Live demo](https://img.shields.io/badge/live%20demo-Hugging%20Face-b45309)](https://huggingface.co/spaces/ThatAnacondaGuy/delhi-bus-crowd-planner)
[![Tests](https://img.shields.io/badge/tests-pytest-0f766e)](tests)
[![Licence MIT](https://img.shields.io/badge/licence-MIT-5f6670)](LICENSE)

**[Live demo](https://huggingface.co/spaces/ThatAnacondaGuy/delhi-bus-crowd-planner)** ·
**[Technical note](docs/TECHNICAL_NOTE.md)** ·
**[Proposal (PDF)](docs/PROPOSAL.pdf)** ·
**[Validation report](data/processed/validation_report.md)**

<br>

<table>
  <tr>
    <td align="center" width="38%"><img src="docs/assets/app-commuter-leave-later-chirag-delhi.png" alt="Commuter screen: Chirag Delhi to Shivaji Stadium Terminal at 09:00, fastest option usually crowded, leaving later usually standing" width="300"></td>
    <td align="center" width="62%"><img src="docs/assets/app-operator-view.png" alt="Operator view: ranked extra trips, corridor map with a time slider and route heat strip" width="520"></td>
  </tr>
  <tr>
    <td align="center"><sub><b>Commuter screen, Leave later.</b> The fastest bus is usually crowded; a bus 20 minutes later is usually standing, on a trip of the same length. Offered only when our ranges for the two options do not overlap; where they overlap, no trade-off is offered and only the Fastest card is shown.</sub></td>
    <td align="center"><sub><b>Operator view.</b> Where one extra trip takes the most people out of crowded buses.</sub></td>
  </tr>
</table>

</div>

---

## Try it

**Live demo:** <https://huggingface.co/spaces/ThatAnacondaGuy/delhi-bus-crowd-planner>
It is a free static page with precomputed answers for a menu of well-known places and departure times, so it opens instantly and never sleeps. The full planner, where you type any pair of places, runs on your own computer from this repository ([Quick start](#quick-start)).

Five journeys to try first (weekday):

| # | Journey | Leaves | What it shows |
|---|---|---|---|
| 1 | ISBT Anand Vihar → Connaught Place | 18:00 | The brief's own example |
| 2 | Connaught Place → ISBT Anand Vihar | 18:00 | The reverse trip: the same road, a different answer by direction |
| 3 | Ambedkar Nagar → ITO | 09:00 | A morning trip on the Ambedkar Nagar – ITO corridor |
| 4 | Chirag Delhi → Shivaji Stadium Terminal | 09:00 | A **Leave later** card: a later bus that is really better |
| 5 | Ambedkar Nagar → AIIMS | 09:00 | A **Less crowded** option that costs a few minutes |

<p align="center"><img src="docs/assets/app-commuter-cp-to-anand-vihar.png" alt="Commuter screen: Connaught Place to ISBT Anand Vihar on a weekday at 18:00, with a Usually crowded chip, the crowded stretch named, and the one card marked Fastest and least crowded" width="240"><br><sub>Journey 2. The app tells you when it uses a nearby stop for the place you typed, as in the note at the top of the card.</sub></p>

## At my stop

Open the app at a bus stop and it lists the next buses there, which side of the road to wait on, and how crowded the ride from here usually is.

- **Three ways in.** Stops near you (the three nearest, with distance), a stop name, or a bus number. Stops on opposite sides of a road are shown as sides, each named by where its buses go.
- **Live now, or Timetable. Never mixed up.** A bus seen on the Delhi Open Transit Data live feed is shown with a time range such as "4-7 min", worked out from where it is along its route. A bus that is not moving, or is not heading to your stop, is not given minutes. A bus we cannot see is listed at its timetable time and labelled **Timetable**. If the live feed is old or off, the screen says so and shows timetable times only. Late at night fewer buses report, and about {{gps_trips_ran_share_weekday:.0%}} of scheduled weekday trips were seen running in October, so timetable rows say that.
- **A level per row, from the tickets.** Each row carries the usual crowding on the ride from this stop onward, for that route and hour, with how sure we are. It is the usual crowding, not the crowd on that bus: a live position shows where a bus is, not how full it is.
- **A way on.** Tap a row for the next ten stops, and "Plan a trip from here" opens the planner with this stop filled in.

The data behind it is served by `/v1/stops/near`, `/v1/stops/search` and `/v1/stops/{stop_id}/next`. Live positions are fetched by the server at most every 20 seconds, however many people look; the key and vehicle plates never leave the server.

## The problem

Delhi has thousands of buses, and every journey planner picks a trip by time alone. None of them can tell a rider that the fastest bus is the one that is usually packed at 18:00, or that a later bus can be the better one: on Chirag Delhi to Shivaji Stadium Terminal at 09:00 the fastest bus is usually crowded, and leaving at 09:20 is usually standing instead, on a trip of the same length. Nobody counts people on Delhi buses by stretch, so we estimate it from what *is* recorded: **{{tickets_clean:,}} ONDC app tickets from October 2026**, matched to the official timetable and to GPS traces, then scaled up to everyone on board and checked against everything we can compare it with.

The result is a crowding level for every route, direction, stretch between two stops and half hour, a planner that shows it beside each trip option, and a second screen that tells a bus operator where one extra trip helps most.

## How it works

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/assets/architecture-dark.svg">
    <img src="docs/assets/architecture.svg" alt="System diagram. Inputs: ONDC app tickets, GTFS timetable, GPS feed. Pipeline: clean, resolve, network clock and assets, GPS trips that ran, riders on stretches, alighting correction, supply, scale, levels and evidence, operator ranking, validate, render. Outputs: crowding tables, planner tables, reports. Then the planner and API, and the commuter screen, operator view and live demo." width="900">
  </picture>
</p>

<sub>Data packets move along the arrows and each stage lights up in pipeline order. Switch on "reduce motion" in your system settings and the picture stands still.</sub>

**One ticket's story.** Every ticket says where a rider boarded and where they got off. We spread it over the stretches that rider travelled, at the time the bus was on each stretch. We add up everyone on that stretch in a half-hour window, scale the app tickets up to all riders, divide by the buses that really ran, and compare the people on board with the seats and the bus's rated total.

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/assets/how-it-works-dark.svg">
    <img src="docs/assets/how-it-works.svg" alt="Five steps: a ticket from boarding to alighting, spread over the stretches it rides, scaled to people on board, compared with seats and rated total, shown as a level chip" width="900">
  </picture>
</p>

### What a rider sees

Every level is a word, dots and a colour, never colour alone, and each one comes in Hindi.

| Level | Meaning | Hindi |
|---|---|---|
| ●○○ **No crowd seen** | no crowd in the tickets we saw: people on board stay under {{seats_fraction:.0%}} of the seats. A rough guess, never a promise of a seat | भीड़ नहीं दिखी |
| ●●○ **Usually standing** | more than that, up to what the bus is rated to carry | आमतौर पर खड़े होकर जाना पड़ता है |
| ●●● **Usually crowded** | more people than the bus is rated to carry | आमतौर पर भारी भीड़ |
| ○○○ **No data** | no usable record for this stretch at this hour: no ticket seen, or no bus that ran; never shown as comfortable | जानकारी नहीं |

Each card also says **Seen often in tickets** (टिकटों में अक्सर दिखा) or **Rough guess** (अंदाज़ा), names the crowded stretch, and offers three roles: **Fastest**, **Less crowded** and **Leave later**. A **Why?** sheet shows the people-on-board range against the bus's seats and rated total, and says plainly that the data is app tickets, scaled up.

**Two rules keep the chips honest.** A stretch at an hour with no bus that ran, or with no ticket seen, is **No data**, never "no crowd seen": a quiet count with no rider behind it says nothing. And "Seen often in tickets" needs at least {{mask_t_firm}} tickets behind the cell; with fewer, the card says Rough guess. After these rules {{mask_no_data_after:.0%}} of the stretch-half-hours in our table are No data (it was {{mask_no_data_before:.0%}} before), {{mask_firm_after:.1%}} are firm and the rest, {{mask_rough_after:.0%}}, are a rough guess. The same rule on the offers: **Less crowded** and **Leave later** appear only when the better option's range sits clearly below the fastest option's; where the two ranges overlap, the options are treated as about the same and only the Fastest card is shown.

## What makes it trustworthy

We wrote down what we expected to see **before** the first full run (`validation/expectations.yaml`), then reported every hit and every miss. **No field count was possible**: the team is in Pune and no one has counted people on Delhi buses, so none of this measures how close a level is to the truth on a given bus. What we can do is test the model against everything that can be compared with it.

<p align="center">
  <img src="docs/assets/fig-levels-by-hour.svg" alt="Share of weekday bus-km by crowding level, by hour of day, peaking in the morning and the evening" width="760">
</p>

| Check | Result |
|---|---|
| **Run stops if broken.** Ticket conservation, rider-minutes within {{conservation_tol:.1%}}, buses for the riders, run times, schema, no NaN | All pass. Rider-minutes differ by {{rider_minutes_gate_deviation:.3%}}; run times by at most {{run_time_gate_max_deviation:.1%}} |
| **Peaks** written down in advance: morning 08–10, evening 17–20 | **Hit.** Busiest hours are {{am_peak_hour:02d}}:00 and {{pm_peak_hour:02d}}:00 |
| **Weekends** lower, flatter, later peak | **Hit** on all three |
| **Direction.** Inbound busier in the morning, outbound in the evening | **Hit.** {{radial_am_share:.0%}} of {{radial_pairs}} radial route pairs in the morning, {{radial_pm_share:.0%}} in the evening |
| **Week to week.** Two different weeks of the month, each alone | {{unchanged_level_share:.0%}} of rider-weighted cells keep their level; load correlation {{load_correlation_week_pairs:.2f}}. A held-out week lands inside our range in {{range_coverage_heldout:.0%}} of cells |
| **Published DTC bus-km per day** against {{dtc_bus_km_published:,.0f}} | **Hit.** Model {{dtc_bus_km_model:,.0f}}, once GPS measured the trips that ran; the timetable alone was {{dtc_bus_km_scheduled_ratio:.2f}} times the published figure |
| **Published load factor** band {{load_factor_band_low:.2f}}–{{load_factor_band_high:.2f}} | **Miss.** Model {{load_factor_model:.2f}}, below the band. See the bracket below |
| **Ten researched busy corridors** | {{corridor_hits_total}} of {{corridors_total}} by the rule we wrote down, **but chance alone gives {{corridor_hits_chance_expected:.1f}} of {{corridors_total}}**, so that proves little. The honest readings: {{corridor_top_decile_share_mean:.0%}} of corridor stretches sit in the top decile (chance {{corridor_top_decile_chance:.0%}}), and {{corridor_hits_both_ends}} of {{corridors_total}} hit with both ends on the corridor |

<details>
<summary><b>The load-factor miss, explained (it matters)</b></summary>

<br>

Published ridership, the trips GPS shows actually ran, and a bus's crush capacity do not fit together. With the model as it stands (no bus ever carries more than its crush load; riders no bus can carry are left unplaced) the weekday load factor is **{{load_factor_model:.2f}}**. With the capacity bound off and all published ridership placed it is **{{load_factor_full_allocation:.2f}}**. The published band of {{load_factor_band_low:.2f}}–{{load_factor_band_high:.2f}} lies between the two. We did not tune anything to close the gap; on routes where the capacity bound binds, **the crowding shown is a conservative, lower estimate.**

<p align="center">
  <img src="docs/assets/fig-load-factor-bracket.svg" alt="The model's load factor and the full-allocation load factor on either side of the published band" width="760">
</p>

</details>

<details>
<summary><b>More figures: the corridor check, trips that ran, travel-time factor</b></summary>

<br>

<p align="center">
  <img src="docs/assets/fig-corridor-check.svg" alt="Corridor check against its chance baseline" width="720"><br><br>
  <img src="docs/assets/fig-trips-ran-by-hour.svg" alt="Share of scheduled trips that ran, by hour, from GPS" width="720"><br><br>
  <img src="docs/assets/fig-travel-time-factor.svg" alt="Observed run time against the timetable by hour, DTC and cluster" width="720">
</p>

</details>

### How right are we, in five numbers

| What | Number | Reading |
|---|---|---|
| Tickets are about 1 in N riders | **1 in {{app_riders_one_in}}** | The base of every estimate; we scale up, never above what a bus holds |
| Two different weeks, each alone: cells that keep their level | **{{unchanged_level_share:.0%}}** | Hit |
| A held-out week lands inside our range | **{{range_coverage_heldout:.0%}}** of cells | Partial. A range, **not a confidence interval** |
| Fleet load factor against the published {{load_factor_band_low:.2f}}-{{load_factor_band_high:.2f}} | **{{load_factor_model:.2f}}** | **Miss**, below the band |
| Published DTC bus-km and our GPS check | agree on about **{{supply_share_low}}-{{supply_share_high}}%** of the timetable | DTC's own published figure against our GPS count of the trips that ran; DTC only |

The full account, with method, assumptions, sensitivity tests and the checks that did not come out our way, is in the **[technical note](docs/TECHNICAL_NOTE.md)** and the generated **[validation report](data/processed/validation_report.md)**.

## What open data adds: residents per bus that ran

Join the WorldPop 2020 1 km population grid to the timetable and to the GPS check of which trips ran, and ask where the most residents share the fewest buses. For each populated 1 km cell inside Delhi's boundary we count the distinct scheduled trips that enter an {{wp_radius_m}} m buffer around its centre, give each the share of its route-hour seen running on weekdays, and divide the cell's residents by that. Each trip is counted once, not once per stop it passes.

- **Most residents per bus that ran, in our model:** the cell around **{{wp_top_near}}** has about {{wp_top_residents:,}} residents and about {{wp_top_per_bus:,.0f}} residents for each bus that ran. The median across the {{wp_ranked_cells:,}} ranked cells is {{wp_median_per_bus:.0f}}. The full ranked list, top and bottom, is in `data/processed/findings.json` and served at `/v1/findings`; every cell is in `data/processed/findings_cells.csv`.
- **Not ranked, and said so:** {{wp_gps_none_cells}} cells ({{wp_gps_none_residents:,}} residents) where the timetable lists buses but GPS saw none run; {{wp_under_one_cells}} cells where fewer than {{wp_min_ran_trips:.0f}} bus a day ran in our model; cells under {{wp_min_population:,}} residents; and {{wp_no_bus_cells}} cells ({{wp_no_bus_residents:,}} residents) with no scheduled bus within {{wp_radius_m}} m. The rest, {{wp_served_share:.1%}} of residents, live in a cell with a scheduled bus in reach.
- **What it is not.** A modelled 2020 grid, not a stop catchment. Bus services only; Metro and RRTS are not counted. Residents only, not people who work, study or visit, which is why the centre of Delhi shows very few residents per bus. Edge cells may be served by stops outside Delhi that the timetable does not cover here. We also tried population against the model's crowding and it does not predict it, so we do not use population to estimate a level.

Population: WorldPop (www.worldpop.org), 2020 1 km grid, Creative Commons Attribution 4.0; DOI 10.5258/SOTON/WP00647. Delhi boundary: © OpenStreetMap contributors (ODbL).

## Limits, stated plainly

- **Most levels are a Rough guess, and a third have no record.** After the evidence rules above, {{mask_firm_after:.1%}} of stretch-half-hours rest on at least {{mask_t_firm}} tickets, {{mask_rough_after:.0%}} are a rough guess and {{mask_no_data_after:.0%}} are No data. The card says which one it is. "No crowd seen" is always a rough guess.
- **App tickets are about 1 in {{app_riders_one_in}} riders.** We scale them up, never to more than a bus can hold. Women riding free, pass holders and cash riders are not in this data, so buses can be fuller than shown.
- **Capped routes read low.** On {{capped_routes:,}} routes the scale is held to bus capacity; {{unallocated_share_dtc:.0%}} of published DTC ridership and {{unallocated_share_dimts:.0%}} of cluster ridership could not be placed.
- **One month.** October 2026, which includes a festival season; weekends are thin.
- **Timetables are templates.** The official run times are a straight-line template, so we take run times from ticket pairs. GPS runs about {{gps_runtime_ratio_min:.2f}} to {{gps_runtime_ratio_max:.2f}} times that clock on weekdays; we state it and do not apply it.
- **GPS is a check, not ground truth.** About {{gps_trips_ran_share_weekday:.0%}} of scheduled trips show up as having run; we use that to count buses.
- **Live arrivals are a range from a bus's position, not a promise.** There is no live load per bus: the level is what is *usually* so on that ride at that hour. The live feed covers fewer buses at night, so after 21:00 the rows are mostly the timetable and are labelled so.

## Quick start

Python 3.12 and [`uv`](https://docs.astral.sh/uv/). The raw ticket and GTFS files are not in the repository (size and terms of use); the small GPS aggregate that the pipeline needs is.

1. **Clone the repository.**
   ```bash
   git clone https://github.com/ThatAnacondaGuy/Delhi-Bus-Crowd-Planner && cd Delhi-Bus-Crowd-Planner
   ```
2. **Install the pinned packages.**
   ```bash
   uv venv --python 3.12 && source .venv/bin/activate
   uv pip install -r requirements.lock
   ```
3. **Place the data** from Transport Stack: `October-Delhi.csv` in `data/raw/` and the GTFS folder `delhi_buses_static_gtfs_v1/` in `data/raw/gtfs/`.
4. **Run the pipeline** (resumable: finished stages are skipped).
   ```bash
   python -m src.pipeline.run
   ```
5. **Start the planner**, then open <http://127.0.0.1:8000> for riders and <http://127.0.0.1:8000/operator> for operators.
   ```bash
   uvicorn src.api.main:app
   ```

Optional, after step 5:

- **The open-data finding.** Put the WorldPop 2020 1 km India grid (`ind_ppp_2020_1km.tif`, from worldpop.org, CC BY 4.0) in `data/raw/worldpop/` and run `python -m src.pipeline.findings`; it writes `data/processed/findings.json` and `findings_cells.csv`.
- **Live buses at a stop.** Set the Open Transit Data key in the environment variable `OTD_API_KEY` (or put it on one line in `~/.otd_key`) before starting the server. Without a key the screen shows timetable times and says so.

Tests: `python -m pytest`. Health check: `/v1/health` reports the data version and what is loaded. Interactive API docs: `/docs`.

## Repository map

```text
src/pipeline/    the eight stages: clean, resolve, network, gps, loads, operator, validate, render;
                 findings.py (residents per bus that ran), geotiff.py (a small numpy GeoTIFF reader)
src/live/        At my stop: live feed cache, arrival ranges, stop index, timetable fallback
src/routing/     the planner: frequency-based round search, option roles, headline rules
src/api/         FastAPI service, /v1/plan, /v1/crowding, /v1/corridors, /v1/operator/trips, /v1/stops/*, /v1/findings
frontend/        home, At my stop, planner and operator view (Hindi and English); no build step
validation/      expectations.yaml, written down before the first full run
docs/            technical note, proposal, figure and diagram scripts, docs/assets pictures
deploy/          bundle builder for the demo (aggregates only)
data/processed/  the small reports that are committed: validation report, coverage, data quality, findings
data/gps_aggregates/  the committed GPS aggregate (trips that ran, by route and hour)
tests/           unit, golden-journey and documentation tests
```

<sub>README, technical note and proposal are rendered from `*.tmpl.md` templates by the last pipeline stage, so every number in them comes from the run that produced the tables (run `{{run_id}}`, code `{{code_version}}`, finished {{pipeline_finished_ist}} IST).</sub>

## Data and credit

**Data: Transport Stack / IIIT Delhi; ticketing from ONDC e-ticketing.**

| Source | What we use | In this repository |
|---|---|---|
| ONDC e-ticketing, October 2026 | {{tickets_clean:,}} tickets, {{passengers_clean:,}} passengers, {{days_in_file}} days, {{route_strings:,}} route strings | No. Only aggregates |
| Static GTFS, DTC and cluster | {{gtfs_routes:,}} routes, stops, timetables, shapes | No |
| DTC bus GPS, October 2026 | Share of scheduled trips that ran, and run-time cross-check, from {{gps_sample_days}} sample days | Aggregate only |
| Delhi Open Transit Data, live bus positions | Where buses are now, for the At my stop screen; positions only, vehicle plates are hashed on arrival and never stored or served | No |
| WorldPop 2020 1 km population grid, CC BY 4.0 | Residents per 1 km cell, for the residents-per-bus finding | Aggregate results only (`findings.json`, `findings_cells.csv`) |
| OpenStreetMap, Delhi boundary, ODbL | The outline that decides which grid cells are inside Delhi | A 17 KB outline in `src/pipeline/delhi_boundary.json` |
| Economic Survey of Delhi 2025-26 and CAG audit | Published ridership, bus-km and load factor, used as outside checks | Cited in the technical note |

No ticket-level or vehicle-level data is committed or served; every response is an aggregate by route, stretch, corridor or scheduled trip.

## Phase 2

The aim is the same product with the evidence getting stronger: more months of tickets, so more cells rest on many tickets; a way to find out how many people really ride (a small on-bus count on a few corridors, if the transport department agrees); GPS stop times at scale to link a ticket to its exact trip; a measured accuracy check of the live arrival ranges; full Hindi stop search; and a hosted version that can serve many riders. The technical note lists them with the reason for each.

## Team

**Team Kshama**: **Aniket Ingale** and **Ashish Maurya (Ash)**, Pune. Transport Stack Hackathon 2026, Problem 2: a crowdedness-aware journey planner for Delhi buses.

<sub>MIT licence. Built with Python, DuckDB, pandas, FastAPI and plain JavaScript.</sub>
