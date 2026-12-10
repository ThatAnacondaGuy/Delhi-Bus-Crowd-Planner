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
**[60-second demo film](docs/assets/demo-60s.mp4)** ·
**[Technical note](docs/TECHNICAL_NOTE.md)** ·
**[Proposal (PDF)](docs/PROPOSAL.pdf)** ·
**[Validation report](data/processed/validation_report.md)**

<br>

<a href="docs/assets/demo-60s.mp4"><img src="docs/assets/round2-demo-video.jpg" alt="Thumbnail of the 60-second demo film: the planner on a phone, the fastest bus usually standing and a less crowded bus two minutes later, with a Watch the 60-second demo button" width="760"></a>

<sub><b>60-second walk-through</b> of the real app, captions only: the rider app on a phone, then the operator view. <a href="docs/assets/demo-60s.mp4">Watch or download (MP4, 720p, 4 MB)</a>.</sub>

<br><br>

<img src="docs/assets/round2-rider.png" alt="Four phone screens of the rider app: At my stop at ITO with the next buses and their usual crowding, one bus opened to show how sure we are and its next stops, Fastest against Less crowded for ISBT Anand Vihar to Connaught Place, and the At my stop screen in Hindi" width="100%">

<sub><b>At my stop</b> (ITO, weekday 18:00) · <b>tap a bus</b>: how sure, what is nearby, next stops · <b>fastest or less crowded</b> · <b>हिन्दी</b> throughout</sub>

</div>

---

## Round 2: what is new since Phase 1

Phase 1 answered one question: *how crowded is this trip, usually?* For the final we made it something a rider uses while standing at the stop, and an operator uses to decide where one more bus helps most. Then we checked what we added.

<p align="center"><img src="docs/assets/round2-operator.png" alt="Two laptop screens of the operator view: the ranked extra trips with the corridor map, and the residents-per-bus map of Delhi in 1 km squares above the surprising findings" width="100%"><br><sub><b>Operator view.</b> Left: the departures where one extra bus takes the most people out of crowded buses, and the corridor map. Right: residents per bus that ran, in 1 km squares, and the start of the surprising findings.</sub></p>

| New for the final | What it does |
|---|---|
| **At my stop** | The next buses at a stop, which side of the road to wait on, an arrival range for each bus and how crowded the ride from here usually is ([below](#at-my-stop)) |
| **Hindi first** | The first screen asks the language once; every screen, label, server note and "how sure" line is in Hindi, and about 50 major hubs can be searched by their Hindi names |
| **Where to? and bus numbers** | Hubs one bus reaches from this stop, one tap to plan; type a bus number to see all its stops in both directions |
| **Each stretch, and what is nearby** | Tap the colour bar of a trip to see the crowding between every two stops, with the places OpenStreetMap lists nearby (orientation only, never a cause) |
| **Comfort options** | *Need a seat*, *Night (women)*, *Less walking*, *Prefer AC* re-rank the same trips; no seat or safety promise |
| **Residents per bus** | WorldPop population against the buses that actually ran: where each bus serves the most people |
| **Surprising findings** | Festival days, rain, and stops near hospitals, metro stations and colleges, each rated clear, weak or no effect |
| **Rider reports, saved stops, offline** | One-tap "seats / standing / packed" kept apart from the model; pinned routes; the last results stay on screen when the network drops |
| **The full app online** | The Hugging Face Space now runs the whole app (planner, At my stop, operator view), not a page of precomputed answers |

**Checked, not just built.**

- **Arrival ranges:** on 5 recorded GPS days, **80% of 29,388 timed arrivals landed inside the range shown**, median error 2.0 minutes ([details](#at-my-stop)).
- **Surprising findings:** 2 of 13 comparisons are clear, 5 weak and 6 show no effect. Festival days had -51% app riders against ordinary weekdays (rated: clear); rainy hours -5% (rated: weak) ([table](#what-open-data-adds-nearby-places-and-findings-that-surprised-us)).
- **What we tried and did not ship.** After Phase 1 we tried four changes to the crowding model (free riders as a range, borrowing strength from neighbouring hours, a GPS clock correction, night-time trip data) and measured each against the same checks. The changes were small, about a point at most and some of it built into how we measured, and the GPS clock correction made arrival times slightly worse. So the crowding estimates are still the Phase 1 model's; what changed is how we show them (for example the *No crowd seen* label, which promises nothing about seats, and *No data* where tickets are too few).

**Live arrivals, and what happens when the feed is down.** In December 2026 Delhi's Open Transit Data feed moved to the Transport Stack backend and now takes its key in an `x-api-key` header; the app reads it there (over 5,000 buses were reporting on a weekday evening). The key stays on the server (`OTD_API_KEY` or `~/.otd_key`). If the feed fails, the app says so instead of hiding it: run locally, it replays real buses recorded on an October day at the same time of day, and every such row says **Replay**; where no key is set it shows timetable times, labelled **Timetable**.

**What would make it sharper.** The transport department already holds the numbers this model has to estimate. Every DTC and cluster bus has had a cashless ticket machine since October 2025 ([ETV Bharat](https://www.etvbharat.com/en/!state/dtc-cashless-ticketing-system-now-implemented-on-all-delhi-buses-enn25100503259)), and since 1 October 2026 a woman's free ride counts only when her Pink Saheli card is tapped on that machine ([ThePrint](https://theprint.in/india/pink-ticket-facility-extended-for-women-passengers-in-delhi-till-sep-30/3045807/)). Our tickets are the app share only, which the [hackathon page](https://delhi.transportstack.in/hackathon/) puts at 3-4% of bus tickets. With October totals by route and day from every ticket channel, and Pink Saheli taps by route and hour, the scaling step would become a measurement instead of an assumption.

## Try it

**Live demo:** <https://huggingface.co/spaces/ThatAnacondaGuy/delhi-bus-crowd-planner>
It runs the full app: type any two places, open any stop, and see the operator view at `/operator`. On a phone, open the app directly at <https://thatanacondaguy-delhi-bus-crowd-planner.hf.space> (it can be added to the home screen). The first request after the Space has been idle can take about 15 seconds while it wakes up. The same app runs on your own computer from this repository ([Quick start](#quick-start)).

Five journeys to try first (weekday):

| # | Journey | Leaves | What it shows |
|---|---|---|---|
| 1 | ISBT Anand Vihar → Connaught Place | 18:00 | The brief's own example |
| 2 | Connaught Place → ISBT Anand Vihar | 18:00 | The reverse trip: the same road, a different answer by direction |
| 3 | Ambedkar Nagar → ITO | 09:00 | A morning trip on the Ambedkar Nagar – ITO corridor |
| 4 | Chirag Delhi → Shivaji Stadium Terminal | 09:00 | A **Leave later** card: a later bus that is really better |
| 5 | Ambedkar Nagar → AIIMS | 09:00 | A **Less crowded** option that costs a few minutes |

<div align="center">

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

<p align="center"><img src="docs/assets/app-commuter-cp-to-anand-vihar.png" alt="Commuter screen: Connaught Place to ISBT Anand Vihar on a weekday at 18:00, with a Usually crowded chip, the crowded stretch named, and the one card marked Fastest and least crowded" width="240"><br><sub>Journey 2. The app tells you when it uses a nearby stop for the place you typed, as in the note at the top of the card.</sub></p>

## At my stop

Open the app at a bus stop and it lists the next buses there, which side of the road to wait on, and how crowded the ride from here usually is.

- **Three ways in.** Stops near you (the three nearest, with distance), a stop name, or a bus number. Stops on opposite sides of a road are shown as sides, each named by where its buses go.
- **Live now, or Timetable. Never mixed up.** A bus seen on the Delhi Open Transit Data live feed is shown with a time range such as "4-7 min", worked out from where it is along its route. A bus that is not moving, or is not heading to your stop, is not given minutes. A bus we cannot see is listed at its timetable time and labelled **Timetable**. If the live feed is old or off, the screen says so and shows timetable times only. Late at night fewer buses report, and about 38% of scheduled weekday trips were seen running in October, so timetable rows say that.
- **A level per row, from the tickets.** Each row carries the usual crowding on the ride from this stop onward, for that route and hour, with how sure we are. It is the usual crowding, not the crowd on that bus: a live position shows where a bus is, not how full it is.
- **A way on.** Tap a row for the next ten stops, and "Plan a trip from here" opens the planner with this stop filled in.
- **What is nearby, never why.** The expanded row (and each stretch of a planned trip) lists what OpenStreetMap shows within 400 m of that stretch, for example "Nearby: 1 metro station · 2 hospitals". It is context for orientation. We tested whether such places go with more crowding and found no clear link (below), so the wording is "nearby", never "because".

The data behind it is served by `/v1/stops/near`, `/v1/stops/search` and `/v1/stops/{stop_id}/next`. Live positions are fetched by the server at most every 20 seconds, however many people look; the key and vehicle plates never leave the server.

**The arrival ranges have been checked, and the check is done.** `python -m src.live.backtest` replays 5 recorded GPS days, asks the same arrival engine when each shown bus will reach a stop, and compares that with when it did. Of 29,388 timed arrivals, **80% landed inside the range shown**, the median error was 2.0 minutes, and 5.3% of buses shown with minutes never reached the stop within an hour. The ranges were widened to the measured error (2.5, 5.0 and 8.5 minutes either side by distance out). It checks the method on recorded days, not a held-out week or live feed delays; the technical note (6.8) has the table.

### Also in the app

- **Comfort options** on the planner: *Need a seat*, *Night (women)*, *Less walking*, *Prefer AC*. They re-rank by fewer crowded stretches, shorter walks, fewer changes or a higher AC share. They never promise a seat and make no safety claim; the card says so, and notes that AC fares are usually higher.
- **Where to?** chips at a stop, a stop list when you type a bus number, and Hindi names for about 50 major hubs in search (the Hindi names are waiting for a native speaker's review).
- **Rider reports.** One tap says "seats", "standing" or "packed" for a route at a stop. They are shown on their own as "Rider reports (not in the model)", never mixed into a level, stored without raw addresses and rate-limited. The demo Space's storage is ephemeral, so reports there do not last.
- **Population map** on the operator view (the residents-per-bus finding below) and **offline mode**: the last results stay on screen with an "Offline" banner when the network drops.
- **Hindi** for the server's own notes and "how sure" lines, as well as the screens.

## The problem

Delhi has thousands of buses, and every journey planner picks a trip by time alone. None of them can tell a rider that the fastest bus is the one that is usually packed at 18:00, or that a later bus can be the better one: on Chirag Delhi to Shivaji Stadium Terminal at 09:00 the fastest bus is usually crowded, and leaving at 09:20 is usually standing instead, on a trip of the same length. Nobody counts people on Delhi buses by stretch, so we estimate it from what *is* recorded: **2,559,899 ONDC app tickets from October 2026**, matched to the official timetable and to GPS traces, then scaled up to everyone on board and checked against everything we can compare it with.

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
| ●○○ **No crowd seen** | no crowd in the tickets we saw: people on board stay under 70% of the seats. A rough guess, never a promise of a seat | भीड़ नहीं दिखी |
| ●●○ **Usually standing** | more than that, up to what the bus is rated to carry | आमतौर पर खड़े होकर जाना पड़ता है |
| ●●● **Usually crowded** | more people than the bus is rated to carry | आमतौर पर भारी भीड़ |
| ○○○ **No data** | no usable record for this stretch at this hour: no ticket seen, or no bus that ran; never shown as comfortable | जानकारी नहीं |

Each card also says **Seen often in tickets** (टिकटों में अक्सर दिखा) or **Rough guess** (अंदाज़ा), names the crowded stretch, and offers three roles: **Fastest**, **Less crowded** and **Leave later**. A **Why?** sheet shows the people-on-board range against the bus's seats and rated total, and says plainly that the data is app tickets, scaled up.

**Two rules keep the chips honest.** A stretch at an hour with no bus that ran, or with no ticket seen, is **No data**, never "no crowd seen": a quiet count with no rider behind it says nothing. And "Seen often in tickets" needs at least 6 tickets behind the cell; with fewer, the card says Rough guess. After these rules 33% of the stretch-half-hours in our table are No data (it was 10% before), 3.5% are firm and the rest, 63%, are a rough guess. The same rule on the offers: **Less crowded** and **Leave later** appear only when the better option's range sits clearly below the fastest option's; where the two ranges overlap, the options are treated as about the same and only the Fastest card is shown.

## What makes it trustworthy

We wrote down what we expected to see **before** the first full run (`validation/expectations.yaml`), then reported every hit and every miss. **No field count was possible**: the team is in Pune and no one has counted people on Delhi buses, so none of this measures how close a level is to the truth on a given bus. What we can do is test the model against everything that can be compared with it.

<p align="center">
  <img src="docs/assets/fig-levels-by-hour.svg" alt="Share of weekday bus-km by crowding level, by hour of day, peaking in the morning and the evening" width="760">
</p>

| Check | Result |
|---|---|
| **Run stops if broken.** Ticket conservation, rider-minutes within 0.5%, buses for the riders, run times, schema, no NaN | All pass. Rider-minutes differ by 0.020%; run times by at most 6.1% |
| **Peaks** written down in advance: morning 08–10, evening 17–20 | **Hit.** Busiest hours are 09:00 and 19:00 |
| **Weekends** lower, flatter, later peak | **Hit** on all three |
| **Direction.** Inbound busier in the morning, outbound in the evening | **Hit.** 80% of 359 radial route pairs in the morning, 78% in the evening |
| **Week to week.** Two different weeks of the month, each alone | 76% of rider-weighted cells keep their level; load correlation 0.78. A held-out week lands inside our range in 63% of cells |
| **Published DTC bus-km per day** against 501,000 | **Hit.** Model 496,158, once GPS measured the trips that ran; the timetable alone was 2.29 times the published figure |
| **Published load factor** band 0.78–0.89 | **Miss.** Model 0.54, below the band. See the bracket below |
| **Ten researched busy corridors** | 10 of 10 by the rule we wrote down, **but chance alone gives 10.0 of 10**, so that proves little. The honest readings: 19% of corridor stretches sit in the top decile (chance 10%), and 7 of 10 hit with both ends on the corridor |

<details>
<summary><b>The load-factor miss, explained (it matters)</b></summary>

<br>

Published ridership, the trips GPS shows actually ran, and a bus's crush capacity do not fit together. With the model as it stands (no bus ever carries more than its crush load; riders no bus can carry are left unplaced) the weekday load factor is **0.54**. With the capacity bound off and all published ridership placed it is **1.70**. The published band of 0.78–0.89 lies between the two. We did not tune anything to close the gap; on routes where the capacity bound binds, **the crowding shown is a conservative, lower estimate.**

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
| Tickets are about 1 in N riders | **1 in 44** | The base of every estimate; we scale up, never above what a bus holds |
| Two different weeks, each alone: cells that keep their level | **76%** | Hit |
| A held-out week lands inside our range | **63%** of cells | Partial. A range, **not a confidence interval** |
| Fleet load factor against the published 0.78-0.89 | **0.54** | **Miss**, below the band |
| Published DTC bus-km and our GPS check | agree on about **43-44%** of the timetable | DTC's own published figure against our GPS count of the trips that ran; DTC only |

The full account, with method, assumptions, sensitivity tests and the checks that did not come out our way, is in the **[technical note](docs/TECHNICAL_NOTE.md)** and the generated **[validation report](data/processed/validation_report.md)**.

## What open data adds: residents per bus that ran

Join the WorldPop 2020 1 km population grid to the timetable and to the GPS check of which trips ran, and ask where the most residents share the fewest buses. For each populated 1 km cell inside Delhi's boundary we count the distinct scheduled trips that enter an 800 m buffer around its centre, give each the share of its route-hour seen running on weekdays, and divide the cell's residents by that. Each trip is counted once, not once per stop it passes.

- **Most residents per bus that ran, in our model:** the cell around **IGNOU** has about 13,350 residents and about 6,322 residents for each bus that ran. The median across the 1,364 ranked cells is 19. The full ranked list, top and bottom, is in `data/processed/findings.json` and served at `/v1/findings`; every cell is in `data/processed/findings_cells.csv`.
- **Not ranked, and said so:** 18 cells (133,962 residents) where the timetable lists buses but GPS saw none run; 2 cells where fewer than 1 bus a day ran in our model; cells under 2,000 residents; and 398 cells (1,443,991 residents) with no scheduled bus within 800 m. The rest, 92.7% of residents, live in a cell with a scheduled bus in reach.
- **What it is not.** A modelled 2020 grid, not a stop catchment. Bus services only; Metro and RRTS are not counted. Residents only, not people who work, study or visit, which is why the centre of Delhi shows very few residents per bus. Edge cells may be served by stops outside Delhi that the timetable does not cover here. We also tried population against the model's crowding and it does not predict it, so we do not use population to estimate a level.

Population: WorldPop (www.worldpop.org), 2020 1 km grid, Creative Commons Attribution 4.0; DOI 10.5258/SOTON/WP00647. Delhi boundary: © OpenStreetMap contributors (ODbL).

## What open data adds: nearby places, and findings that surprised us

**Nearby places.** From the OpenStreetMap Delhi extract we counted colleges and universities, schools, hospitals, offices, markets and malls, metro stations and railway stations (4,151 places in Delhi after merging duplicates) within 400 m of each of 15,119 stretches, and 12,080 have something listed. Counts only are kept (`data/processed/stretch_context.json`), and they appear as "Nearby: ..." on stretches. Volunteer-mapped data is uneven and multipolygon campuses are not read, so the counts are a floor.

**Findings that surprised us, each marked clear, weak or no effect** (rules written in `src/pipeline/surprises.py` before the results were read; sample sizes in `/v1/findings` and on the operator view). *No effect* means we could not detect one with this sample, not that there is none. None of these says why.

| Question | What we found | Rated |
|---|---|---|
| Do festival and holiday days (2 Oct, 20 Oct) carry fewer app riders? | -51% riders and -22% riders per bus against 11 ordinary dry weekdays; both days lie outside the ordinary range | **clear** |
| Do rainy hours (at least 1 mm) change app riders? | -5% (range -8% to +4%) over 21 hours on 4 days | **weak** |
| ...and app riders per bus? | +0.3% (range -2.3% to +3.8%) | **no effect** |
| Are peak-hour stretches near a hospital more often crowded? | -1.1 points (range -1.6 to -0.7), 5,357 stretches with one against 6,308 without | **weak** |
| ...near a metro station? | -1.8 points (range -2.3 to -1.3), 4,058 against 7,607 | **weak** |
| ...near a college or university? | -0.1 points (range -0.7 to +0.6) | **no effect** |

In all, 2 of 13 comparisons are clear, 5 weak and 6 show no effect. What stands out is how small the place effects are: the gaps for hospitals, metro stations and colleges are within a couple of points either way and none is large, so "nearby" is orientation and not an explanation. The data are app tickets (about 1 in 44 riders) from one October, so festival days and rain rest on a handful of days. Weather: Open-Meteo.com (CC BY 4.0, non-commercial use); places: © OpenStreetMap contributors (ODbL).

## Limits, stated plainly

- **Most levels are a Rough guess, and a third have no record.** After the evidence rules above, 3.5% of stretch-half-hours rest on at least 6 tickets, 63% are a rough guess and 33% are No data. The card says which one it is. "No crowd seen" is always a rough guess.
- **App tickets are about 1 in 44 riders.** We scale them up, never to more than a bus can hold. Women riding free, pass holders and cash riders are not in this data, so buses can be fuller than shown.
- **Capped routes read low.** On 1,257 routes the scale is held to bus capacity; 59% of published DTC ridership and 73% of cluster ridership could not be placed.
- **One month.** October 2026, which includes a festival season; weekends are thin.
- **Timetables are templates.** The official run times are a straight-line template, so we take run times from ticket pairs. GPS runs about 1.08 to 1.24 times that clock on weekdays; we state it and do not apply it.
- **GPS is a check, not ground truth.** About 38% of scheduled trips show up as having run; we use that to count buses.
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
- **Nearby places and the surprising findings.** `python -m src.pipeline.context --download` fetches the OpenStreetMap Delhi extract (about 27 MB, ODbL) into `data/raw/osm/` and writes `data/processed/stretch_context.json`; then `python -m src.pipeline.surprises --fetch-weather` downloads October's hourly rain from Open-Meteo and adds the findings to `findings.json`. `python -m src.pipeline.findings` runs both comparisons again with the rest of the finding.
- **Arrival accuracy.** `python -m src.live.backtest` replays recorded GPS days and writes `data/processed/arrival_accuracy.json`.
- **Live buses at a stop.** Set the Open Transit Data key in the environment variable `OTD_API_KEY` (or put it on one line in `~/.otd_key`) before starting the server. Without a key the screen shows timetable times and says so.

Tests: `python -m pytest`. Health check: `/v1/health` reports the data version and what is loaded. Interactive API docs: `/docs`.

## Repository map

```text
src/pipeline/    the eight stages: clean, resolve, network, gps, loads, operator, validate, render;
                 findings.py (residents per bus that ran), geotiff.py (a small numpy GeoTIFF reader),
                 context.py and osmpbf.py (OpenStreetMap places near each stretch), surprises.py (rain, festivals, places)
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

<sub>README, technical note and proposal are rendered from `*.tmpl.md` templates by the last pipeline stage, so every number in them comes from the run that produced the tables (run `20261210-1958-1c8b213d`, code `d248d21`, finished 2026-12-10 19:58 IST).</sub>

## Data and credit

**Data: Transport Stack / IIIT Delhi; ticketing from ONDC e-ticketing.**

| Source | What we use | In this repository |
|---|---|---|
| ONDC e-ticketing, October 2026 | 2,559,899 tickets, 2,753,606 passengers, 31 days, 2,259 route strings | No. Only aggregates |
| Static GTFS, DTC and cluster | 2,574 routes, stops, timetables, shapes | No |
| DTC bus GPS, October 2026 | Share of scheduled trips that ran, and run-time cross-check, from 10 sample days | Aggregate only |
| Delhi Open Transit Data, live bus positions | Where buses are now, for the At my stop screen; positions only, vehicle plates are hashed on arrival and never stored or served | No |
| WorldPop 2020 1 km population grid, CC BY 4.0 | Residents per 1 km cell, for the residents-per-bus finding | Aggregate results only (`findings.json`, `findings_cells.csv`) |
| OpenStreetMap, Delhi boundary, ODbL | The outline that decides which grid cells are inside Delhi | A 17 KB outline in `src/pipeline/delhi_boundary.json` |
| OpenStreetMap contributors, Delhi extract from OpenStreetMap France, ODbL | Colleges, schools, hospitals, offices, markets and stations, counted within 400 m of each stretch | Counts only (`stretch_context.json`); the extract stays in `data/raw/osm/` |
| Open-Meteo.com archive, CC BY 4.0 (non-commercial use) | Hourly rain for one point in central Delhi, October 2026, for the rain comparison | Aggregate results only (`findings.json`) |
| Economic Survey of Delhi 2025-26 and CAG audit | Published ridership, bus-km and load factor, used as outside checks | Cited in the technical note |

No ticket-level or vehicle-level data is committed or served; every response is an aggregate by route, stretch, corridor or scheduled trip.

## Phase 2

The aim is the same product with the evidence getting stronger: more months of tickets, so more cells rest on many tickets; a way to find out how many people really ride (a small on-bus count on a few corridors, if the transport department agrees); GPS stop times at scale to link a ticket to its exact trip; a longer, held-out accuracy check of the live arrival ranges (a first one on recorded days is done); a native-speaker review of the Hindi wording and full Hindi stop search; and a hosted version that can serve many riders. The technical note lists them with the reason for each.

## Team

**Team Kshama**: **Aniket Ingale** and **Ashish Maurya (Ash)**, Pune. Transport Stack Hackathon 2026, Problem 2: a crowdedness-aware journey planner for Delhi buses.

<sub>MIT licence. Built with Python, DuckDB, pandas, FastAPI and plain JavaScript.</sub>
