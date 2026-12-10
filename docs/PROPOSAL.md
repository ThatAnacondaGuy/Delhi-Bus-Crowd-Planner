<!-- Rendered to PROPOSAL.md by `python -m src.pipeline.run --until render`; PROPOSAL.pdf is made from it by `python docs/make_proposal_pdf.py`. Edit this template, never the .md: every number is a placeholder filled from the pipeline's own output. -->
<div class="band">

# Delhi Bus Crowding Planner

<p class="tag">Stand at any Delhi bus stop: see which buses are coming, which side to wait on, and how crowded the ride from here usually is. Honestly, with "no record" when we do not know.</p>

<p class="meta">Transport Stack Hackathon 2026 · Phase 1 · Problem 2: a crowdedness-aware journey planner · Team Kshama: Aniket Ingale and Ashish Maurya (Ash), Pune</p>

</div>

## The problem

Delhi riders choose buses by travel time alone, because no journey planner knows how full a bus will be. The fastest bus may be the one that is usually packed at 18:00, and leaving a few minutes later may mean a less crowded bus. Nobody counts people on Delhi buses stretch by stretch, so we estimate it from the one dataset that is recorded: **2,559,899 ONDC app tickets from October 2026**, matched to the official timetable and to GPS, scaled up to everyone on board, and tested against everything we can compare it with. The brief says a simple planner with a sound crowding model beats a polished planner with a weak one. We built the model and its evidence first, then a clear screen.

## What we built

<div class="gallery">

| <img src="assets/app-commuter-cp-to-anand-vihar.png" alt="Commuter screen with a Usually crowded chip and the crowded stretch named"> | <img src="assets/app-commuter-leave-later-chirag-delhi.png" alt="Commuter screen with a Leave later card"> | <img src="assets/app-operator-view.png" alt="Operator view: ranked extra trips and corridor map"> |
|:-:|:-:|:-:|
| **For a rider.** Three options per trip: Fastest, Less crowded, Leave later. Each has a level (No crowd seen, Usually standing, Usually crowded or No data), the crowded stretch by name, and how sure we are. English and Hindi. | **Leave later.** Offered only when a later bus is in a better level, still runs, and our ranges for the two options do not overlap. A *Why?* sheet shows the people-on-board range against the bus's seats and rated total. | **For an operator.** The extra trips that take the most people out of crowded buses, a corridor map with a time slider and a route heat strip, with CSV export. |

</div>

- **Crowding tables** for every route, direction, stretch and half hour, weekday and weekend, with an evidence state on every cell: *Seen often in tickets*, *Rough guess* or *No data*. 3,384,288 rows, rebuilt by one command.
- **At my stop.** Open it at a bus stop: the next buses, which side of the road to wait on, and the usual crowding on the ride from here. Buses seen on the Delhi Open Transit Data live feed come with a time range such as "4-7 min"; buses we cannot see are listed at their timetable time and labelled **Timetable**. Nearby stops, a stop name or a bus number get you in.
- **Open data finding.** Where do the most residents share the fewest buses that actually ran? WorldPop's 2020 1 km grid joined to the timetable and to our GPS check of which trips ran: the median ranked cell has 19 residents per bus that ran, and the cell around IGNOU has about 6,322. A modelled grid, bus services only, not a stop catchment. Population: WorldPop, CC BY 4.0.
- **Nearby places and surprising findings.** Each stretch lists what OpenStreetMap shows within 400 m, as context and never as a cause: hospitals, metro stations and colleges do not go with a large difference in crowding. Festival days carry -51% app riders (clear); rain barely moves them (-5%, weak). Every result is marked clear, weak or no effect, with its sample size. Comfort options, one-tap rider reports (kept out of the levels) and an offline mode are in too.
- **Honest by design.** No value is invented; a stretch with no bus that ran or no ticket seen is *No data*, never shown as comfortable, and "No crowd seen" is always a rough guess; every number in our documents is read from the pipeline's own output.

<div class="keep">

## How it works

<div class="diagram">

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/architecture-dark.svg">
  <img src="assets/architecture.svg" alt="System diagram: three inputs, the pipeline, outputs, the planner and API, and the commuter screen, operator view and live demo">
</picture>

</div>

Each ticket says where a rider boarded and got off. We spread it over the stretches travelled, at the time the bus was there, add up everyone per stretch and half hour, scale the app tickets up to all riders, divide by the buses that really ran (from GPS) and compare people on board with the bus's seats and rated total. Seats, rated total and crush load are set by bus type: 12 m AC 35/63/100, 9 m DEVI 23/36/42.

</div>

<div class="keep">

## Evidence, with the misses

**No field count was possible**: we are in Pune and no one has counted people on Delhi buses. So we wrote our expectations down before the first full run and report every hit and every miss.

<div class="tiles">

| **94.5%** | **1 in 44** | **76%** | **496,158** |
|:-:|:-:|:-:|:-:|
| of 2,559,899 tickets resolved to a route and stops | riders are in the app data; we scale up, never above what a bus holds | of cells keep their level between two different weeks | DTC bus-km a day modelled; 501,000 published |

</div>

| Check written down in advance | Result |
|---|---|
| Morning and evening peaks | **Hit**: busiest hours 09:00 and 19:00 |
| Weekends lower, flatter, later peak | **Hit** on all three |
| Inbound busier in the morning, outbound in the evening | **Hit**: 80% and 78% of 359 route pairs |
| Published DTC bus-km | **Hit**: within the band once GPS measured the trips that ran (the timetable alone was 2.29 times the published figure); GPS and the published figure are independent |
| Published fleet load factor (0.78–0.89) | **Miss**: 0.54. Published ridership, GPS trips and bus capacity do not fit together, so on capped routes crowding shown is a lower estimate |
| Ten researched busy corridors | 10 of 10 by our rule, but chance alone gives 10.0, so we also report: 19% of corridor stretches are in the top decile (chance 10%); 7 of 10 hit with both ends on the corridor |
| Residents per bus that ran, and DTC's own bus-km | DTC's published bus-km and our GPS check agree on about 43-44% of the timetable (DTC only) |
| Week to week, two different weeks | 76% unchanged; a held-out week lands in our range in 63% of cells |

</div>

## Limits, stated plainly

- **Most levels are a Rough guess, and a third have no record:** after our evidence rules (no bus that ran or no ticket seen is No data; "seen often" needs 6 tickets), 3.5% of stretch-half-hours are firm, 63% a rough guess and 33% No data. The card says which.
- **Live arrivals are ranges from a bus's position, not promises**, and fewer buses report at night. Checked on 5 recorded GPS days: 80% of 29,388 arrivals landed inside the range shown. There is no live load per bus.
- **App tickets only.** Women riding free, pass holders and cash riders are not in the data, so buses can be fuller than shown.
- **Capped routes read low:** on 1,257 routes the scale is held to bus capacity; 59% of DTC and 73% of cluster published ridership could not be placed.
- **One month**, a festival-season October. Timetable times are a template, so run times come from ticket pairs; GPS runs about 1.08–1.24 times that clock on weekdays and we say so instead of applying it.

## Phase 2

An on-bus count on a few corridors to replace our one unverifiable step, the scale-up from app riders to everyone; more months of tickets so more cells rest on many tickets; GPS stop times to link a ticket to its exact trip; free-ride and pass counts by route if the operator can share them; a longer, held-out accuracy check of the live arrival ranges (a first one on recorded days is done) and live load per bus; full Hindi stop search; and a hosted service for many riders. The technical note gives the reason for each.

## Links and credit

<div class="links">

| | |
|---|---|
| **Live demo** | <https://huggingface.co/spaces/ThatAnacondaGuy/delhi-bus-crowd-planner> (precomputed answers for well-known places and times; the full planner runs locally) |
| **Code, README, technical note** | <https://github.com/ThatAnacondaGuy/Delhi-Bus-Crowd-Planner> |
| **Team** | Team Kshama: Aniket Ingale and Ashish Maurya (Ash) |

</div>

<p class="credit">Data: Transport Stack / IIIT Delhi; ticketing from ONDC e-ticketing. Live positions: Delhi Open Transit Data. Population: WorldPop 2020 1 km grid, CC BY 4.0 (DOI 10.5258/SOTON/WP00647). Delhi boundary and nearby places: (c) OpenStreetMap contributors, ODbL. Rain: Open-Meteo.com, CC BY 4.0. Aggregates only: no ticket-level or vehicle-level data is published. Figures rendered from run 20261210-1933-01149542, code 749afe8, 2026-12-10.</p>
