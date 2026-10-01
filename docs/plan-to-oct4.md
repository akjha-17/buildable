# Plan to the 4 Oct milestone

> The 4 Oct exit check: **a first full run works on the deployed URL**. Brief in,
> funnel, AI review with the critic loop, live screens, a decision recorded.
> This file is the critical path, who does what, and a ready prompt for Claude
> Code per work package. **Written:** 2026-10-01 evening.

Owners as in the build plan: **A** = agents, documents, brief, content.
**B** = data, pack, infrastructure, map. The front end is split, and Claude Code
does most of the scaffolding.

---

## 0. Before starting (15 minutes, both)

1. Read [decisions.md](decisions.md) together and say out loud anything you
   disagree with; change it there first.
2. Already working (initial commit, 22 Sep): `/health` and `/screen/point` on
   Cloud Run, the OpenStreetMap protected-area layer, known-answer tests, the
   static landing page. Everything else in this plan is new.
3. CLAUDE.md, the build plan, onboarding.md, concepts.md and the finals Q&A
   were updated in the same change as this file, so Claude Code reads one
   consistent story.

---

## 1. Work packages

| WP | What | Owner | Needs | Done when |
|---|---|---|---|---|
| 1 | Pack stage 8 · parcels | B | — | `regions/maharashtra/parcels.geojson` exists; count recorded (Q1); 10 parcels spot-checked on satellite; none overlaps a named project |
| 2 | Pack stage 9 · parcel facts (one Earth Engine batch) | B | 1 | Every parcel has raw facts; known-answer tests pass; flood and heat counts recorded (Q2, Q3) |
| 3 | Pack stage 10 · map layers | B | 2 | `layers/water_today.json`, `water_2050.json`, `ruled_out.json` at minimum |
| 4 | Funnel + runs API | B | 1, 2 | `POST /api/runs/{id}/start` writes sites and funnel counts to Firestore; same input → same output (test) |
| 5 | First corpus | A | — | 10–20 approved documents in three Vertex AI Search data stores with metadata; the search tool returns the right passage for most of 10 test questions |
| 6 | Agents | A | 5, facts from 2 (or a stub) | One site runs end to end in `adk web`: three specialists, formatters, adjudicator ⇄ critic; every number traceable to a tool call |
| 7 | Orchestrator + brief | A | 4, 6 | `/api/brief/turn` works; background review writes events and verdicts for 5 sites, ≤ 3 at once |
| 8 | Front end | A + B | 4, 7 | Brief → Pipeline (story view) → Workspace (map + list) → Dossier (basic) → Decide (basic, no memo), all reading Firestore live |
| 9 | Deploy | B | 4, 7, 8 | Cloud Run settings from architecture §12; Hosting rewrite; Firestore rules; sign-in works on the deployed URL |
| 10 | Demo path check | both | 9 | A sample run saved (`is_sample: true`); one Playwright smoke test of the path passes against the deployed URL |

---

## 2. Day by day

| When | A | B |
|---|---|---|
| Thu 1 Oct, night | Pick the 10–20 documents (Q4) and the water-use factors with sources (Q5) | Start the statewide parcels fetch (WP1) so Overpass retries run overnight |
| Fri 2 Oct | WP5 corpus and search tool; water agent in `adk web` (WP6) | WP1 → WP2 → WP3 |
| Sat 3 Oct | WP6 rest (policy, community, adjudicator, critic loop); WP7 | WP4; WP9 skeleton deploy (API + Hosting rewrite + auth) |
| Sat 3 Oct, evening | WP8: Brief and Pipeline screens | WP8: Workspace map and list |
| Sun 4 Oct | WP8 Dossier + Decide basics; first full run | WP9 final deploy; WP10 |

**If behind, cut in this order:** heat layer (show water only) → Decide screen
(record decisions from the dossier) → community agent's Marathi sources → trace
view. Never cut: deterministic rules, 2050 water, the critic, the deployed URL.

**After 4 Oct (already planned in the build plan):** MCP geo server (D13), memo,
"why this rank?", lens, quick look and region requests (D5), scenarios, eval
harness, onboarding as a Cloud Run Job, scout, Johor, "Ask about this run".

---

## 3. Working with Claude Code

- One work package per session. Start each session with the prompt below; it
  points Claude Code at the docs instead of re-explaining.
- Use plan mode first for anything over ~100 lines, read the plan, then let it
  build.
- Deterministic code (funnel, rules, Pareto, demand): ask for tests first.
- Agents: get one agent working in `adk web` before wiring it into the
  orchestrator. Read the trace.
- After each work package: run the tests, commit, update the build plan's status
  line.

### Prompts

**WP1 · parcels**
> Read docs/architecture.md §7.1 and §8.1 and docs/decisions.md D1 and D6.
> Implement onboarding/stages/s08_parcels.py for a region: query OpenStreetMap
> `landuse=industrial` through Overpass tile by tile across the region's bbox
> (from region.yaml), with retries, backoff and a raw-response cache in a local
> folder; merge touching polygons; drop parcels below a floor area set in
> recipe.yaml; drop parcels that overlap any entry in precedents.csv; attach
> district (from OSM admin boundaries) and estate name (from the polygon's name
> tag or a containing named industrial area); write parcels.geojson with a stable
> id per parcel. Use shapely and pyproj; no model calls. Add a test with a small
> fixture. Print the count and the area distribution at the end.

**WP2 · parcel facts**
> Read docs/architecture.md §7.1, §8.1 and docs/decisions.md D2, D8, D10, and the
> existing app/screening/ee_client.py. Implement
> onboarding/stages/s09_parcel_facts.py: build one Earth Engine FeatureCollection
> from parcels.geojson and compute raw values per parcel in a single batched job
> (export to Cloud Storage, then download): inside/nearest protected area and
> distance, inside a verified eco-sensitive zone, distance to the nearest
> mangrove pixel, mapped flood count (permanent water masked), Aqueduct bws_raw
> and bau50_ws_x_r, heat days at each threshold in assumptions.yaml (per H3 cell
> at climate resolution, then joined), and distances to existing and planned
> 220/400 kV substations. No thresholds applied. Write parcel_facts.json keyed by
> parcel id. Reuse ee_client's filterBounds-before-map pattern.

**WP3 · layers**
> Read docs/architecture.md §8.1 and docs/screens.md §3. Implement
> onboarding/stages/s10_layers.py writing layers/<name>.json as [{h3, value}] for
> water_today, water_2050, heat_today, heat_2050, floods and ruled_out over the
> region boundary, using h3 v4. Pick the resolution so each file stays under
> ~3 MB and record it in region.yaml.

**WP4 · funnel and runs API**
> Read docs/architecture.md §4.4, §8.2, §9 and docs/decisions.md D7, D8. Implement
> app/regions.py (load published packs, STRtree over parcels, point-in-boundary),
> app/screening/funnel.py (find → rules → measurements → rank and cut; pure
> functions, no I/O), GET /api/regions, /api/regions/{r}/preview,
> /api/regions/{r}/layers/{layer}, and POST /api/runs/{id}/start, which runs the
> funnel and batch-writes runs/{id}/sites and the funnel counts to Firestore.
> Tests first for the funnel: identical output on repeated runs; a dominated site
> records dominated_by; every rule result is recorded for excluded sites.

**WP5 · corpus and search tool**
> Read docs/architecture.md §6.2 and docs/stack-primer.md §4. Write
> scripts/load_corpus.py that takes approved entries from
> regions/maharashtra/sources.yaml, writes the JSONL metadata file
> (id, structData with title, issuer, date, status, language, district, url;
> content uri in Cloud Storage) and imports it into the data store for each
> corpus. Then implement app/agents/tools/search.py with
> search_policy_docs, search_water_docs and search_community_docs, filtering by
> region and the session's site district, returning at most 5 passages with
> doc_id, title, issuer, status, date, language, url and passage text. Add a
> script that runs 10 known questions and prints the top 3 hits.

**WP6 · agents**
> Read docs/architecture.md §5 and §6 and docs/concepts.md §3–4. Implement
> app/agents/ (water, policy, community, adjudicator, critic, pipeline.py) with
> ADK exactly in the shape of §5.1: each specialist is a SequentialAgent of a
> tool-using LlmAgent and a no-tools formatter with output_schema; research is a
> ParallelAgent; review is a LoopAgent(max_iterations=3) whose critic ends the
> loop with an approve() tool that sets escalate. Geo tools are plain Python
> functions over the pack (app/agents/tools/geo.py), including water_demand from
> assumptions.yaml. Model ids come from MODEL_FLASH and MODEL_PRO. Check ADK class
> names against the installed version. Make it runnable in `adk web` for one
> site.

**WP7 · orchestrator and brief**
> Read docs/architecture.md §4, §5.6, §5.7, §9 and docs/decisions.md D11. Implement
> app/runs/orchestrator.py: after the funnel, review shortlisted sites as a
> background task with asyncio and a semaphore of 3, one ADK session per site,
> mapping runner events to RunEvents (kind, level) in Firestore, summing token
> usage into runs/{id}.usage, writing findings and verdict to the site record,
> and updating review_progress and the run status. Add POST
> /api/runs/{id}/sites/{sid}/review for retries. Implement POST /api/brief/turn
> with Gemini structured output on the Brief model, field_sources, clarify
> questions, Geocoding API and the pack check.

**WP8 · front end**
> Read docs/screens.md and docs/architecture.md §10. The visual reference is the
> mockup canvas (screenshots in docs/img if added). Scaffold web/ with Vite +
> React + TypeScript, react-router, the Firebase JS SDK (Google sign-in,
> Firestore onSnapshot hooks for run, sites, events) and an api.ts that sends the
> Firebase ID token to /api. Build Brief, Pipeline (story view only),
> Workspace (Google Maps vector map with deck.gl GoogleMapsOverlay: H3 layer,
> site markers, list with grouping and the funnel filter), a basic Dossier route
> and a basic Decide screen. Plain CSS with tokens: ground #F4F2EC, ink #1A1D1B,
> teal #0E5E52, amber #A35F00, red #9A2617; fonts Newsreader, IBM Plex Sans, IBM
> Plex Mono.

**WP9 · deploy**
> Read docs/architecture.md §11–§12 and docs/runbook.md. Add firebase.json with
> the /api/** rewrite, firestore.rules from §8.3, mount FastAPI routes under
> /api, and update the Dockerfile so one image serves the API. Deploy siting-api
> with --no-cpu-throttling, --min-instances 1, --timeout 900 and the env vars and
> secret from §12. Add every command to docs/runbook.md.
