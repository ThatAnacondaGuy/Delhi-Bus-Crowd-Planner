---
title: Delhi Bus Crowding Planner
emoji: 🚌
colorFrom: green
colorTo: yellow
sdk: docker
app_port: 7860
pinned: false
short_description: Plan a Delhi bus trip and see how crowded each stretch is
---

# Delhi bus crowding planner

Pick where you are going and when, and the planner shows the bus options with how crowded each stretch is likely to
be: seats free, standing, or crowded, with the evidence behind each estimate.

**At my stop** shows the next buses at one stop, found from where you are, by name or by bus number, with the usual
crowding on the ride from there. Live arrivals appear only when the live feed is connected; otherwise the page lists
the timetable and says so. Replaying recorded positions is a laptop-only demo and is not part of this Space.

A second screen, `/operator`, ranks the extra trips that would take the most crowding off the network, and shows the
corridors that need them. `/v1/findings` gives the open-data finding on how many residents share each bus that ran.

The API is documented at `/docs`; `/v1/health` reports the data version and what is loaded.

This Space serves aggregate outputs only: crowding by route, stretch, corridor and scheduled trip, the planner
tables, and headline numbers by 1 km grid cell. It contains no ticket-level or vehicle-level data.

To turn live arrivals on, add the Space secret `OTD_API_KEY`.

Data: Transport Stack / IIIT Delhi; ticketing from ONDC e-ticketing.
Live positions: Delhi Open Transit Data.
Population: WorldPop (CC BY 4.0).
