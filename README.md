# Siting Under Constraint

A first-screen siting tool for hyperscale data centres in India. For each candidate
site it answers five questions: is it allowed here, will it stay safe, will there be
water now and in 2050, can it get power, and will the neighbours accept it and on
what terms. It returns a shortlist with a verdict per site and cited evidence.

> **Prototype.** Built for a hackathon; not a product. Screening, not certification:
> output is a list of sites to investigate, never a substitute for a hydrological,
> environmental or legal study.

Project context, decisions and open questions live in [CLAUDE.md](CLAUDE.md).
Implementation steps are in [docs/build-plan.md](docs/build-plan.md).

## Status

| Part | State |
|---|---|
| API on Cloud Run (`/health`, `/screen/point`) | Working |
| Protected areas (OpenStreetMap + WDPA) | Working for Maharashtra, screening grade |
| Water stress today and 2050 (WRI Aqueduct) | Working, basin scale |
| Region onboarding pipeline (builds region packs) | Stage runner, checkpoint A and stage 2 (OpenStreetMap snapshot, outline, districts) working locally, with a Build screen to watch it; other stages designed ([docs/onboarding.md](docs/onboarding.md)) |
| Industrial parcels, parcel facts, map layers (pack stages 8–10) | Parcels and facts built for Maharashtra (1,393 parcels; draft pack in `regions/maharashtra/`); map layers not built ([docs/pack-build.md](docs/pack-build.md)) |
| Funnel (rules, measurements, shortlist), runs API | Designed; building for 4 Oct |
| Agents (water, policy, community, adjudicator, critic) | Designed; building for 4 Oct; every agent, build and run time, in [docs/agents.md](docs/agents.md) |
| Front end (Brief, Pipeline, Workspace, Decide) | Mocked up; React + Vite app started with the Build screen (`web/`) |

How it all fits together: [docs/architecture.md](docs/architecture.md). Decisions
and their reasons: [docs/decisions.md](docs/decisions.md). New to agents or Google
Cloud: [docs/stack-primer.md](docs/stack-primer.md). Every agent in depth:
[docs/agents.md](docs/agents.md). Building the pack's data within OpenStreetMap
and Earth Engine limits: [docs/pack-build.md](docs/pack-build.md).

## Data: partial, synthetic and what to trust

- **Protected areas are partial.** The public World Database on Protected Areas
  (WDPA) contains none of India's national parks or wildlife sanctuaries, because
  India restricts them from the public release. We take those from OpenStreetMap,
  which is volunteer-mapped and not survey-grade. Any site flagged inside a
  protected area should be verified with the forest department.
- **Eco-sensitive zones come from OpenStreetMap as mapped.** For the hackathon
  they are used without checking against the gazette notices; several shapes in
  `regions/maharashtra/esz/osm_esz_unverified.geojson` are marked "Proposed" and
  may follow a draft. Screening against them is not built yet.
- **Water stress is basin-scale.** One value covers a whole river basin, so it
  can't clear an individual parcel.
- **Illustrative numbers on the landing page.** The HUD panels on the web page
  (power availability, grid capacity, fibre density and similar) are decorative
  placeholders, not data. The site-check panel is the only part that shows real
  results.

## Data sources and licences

| Source | Used for | Licence / terms |
|---|---|---|
| [OpenStreetMap](https://www.openstreetmap.org/copyright) | National parks, wildlife sanctuaries, draft eco-sensitive zones | © OpenStreetMap contributors, [ODbL](https://opendatacommons.org/licenses/odbl/). `regions/*/protected_areas.geojson` and `regions/*/esz/*.geojson` are derived databases and stay under ODbL |
| [WDPA](https://www.protectedplanet.net/) (UNEP-WCMC and IUCN), via Earth Engine | Ramsar, World Heritage and Biosphere sites | Non-commercial use only; see the WDPA terms |
| [WRI Aqueduct 4.0](https://www.wri.org/aqueduct), via Earth Engine | Water stress today and 2050 | See WRI's terms of use for Aqueduct data |
| [Google Earth Engine](https://earthengine.google.com/) | Spatial computation | Registered for noncommercial use |

Because WDPA and our Earth Engine registration are non-commercial, this project
must not be used commercially as it stands.

## Run it locally

Requires Python 3.11+, the Google Cloud CLI, and an Earth Engine-registered
Google Cloud project.

```bash
python -m venv .venv
.venv\Scripts\Activate.ps1          # Windows; on macOS/Linux: source .venv/bin/activate
pip install -r requirements-dev.txt
gcloud auth application-default login

uvicorn app.main:app --port 8080
# http://localhost:8080/docs lists the endpoints
```

To view the page against your local API, run `firebase emulators:start --only hosting`
and open `http://localhost:5000/?api=http://localhost:8080`.

## Tests

Known-answer tests check points whose correct answer is already known, such as
"Kanheri Caves is inside Sanjay Gandhi National Park". Run them after every data
change and every deploy.

```bash
python -m pytest                                        # against the local code
KAT_API_URL=https://<service-url> python -m pytest      # against a deployed API
```

## Rebuild the protected-area layer

```bash
python scripts/build_protected_areas.py maharashtra     # OpenStreetMap -> GeoJSON
python scripts/upload_protected_areas.py maharashtra    # GeoJSON -> Earth Engine asset
```

Review the printed list of kept and ignored features before committing the output.

## Deploy

```bash
gcloud run deploy siting-api --source . --project aibuilder2026 --region asia-south1
firebase deploy --only hosting
```

## Layout

```
app/          FastAPI service and the agents; app/screening/ is deterministic code (no model calls)
onboarding/   (planned) Cloud Run Job that builds region packs
geo_mcp/      (planned) MCP server over the geo tools
regions/      region packs: everything region-specific, e.g. regions/maharashtra/
scripts/      one-off data builders
tests/        known-answer tests
web/          front end (Firebase Hosting); becoming a React + Vite app
docs/         architecture, decisions, agents, pack build, screens, build plan, concepts, domain notes
```
