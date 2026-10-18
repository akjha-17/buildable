# Region onboarding — design

> How a new region becomes a **region pack** the siting app can use, and how the
> Maharashtra pack itself gets built. Read with project.md §4 (architecture) and §7
> (contracts).
> **Status:** designed 2026-09-22; first stages built 11 Oct (§8); **every stage built 17 Oct**, both agents,
> checkpoint B and publish included, and a new region definable from a place name (architecture §7). **Updated 2026-10-01:** parcels
> replace hand-picked candidates (stage 8, code), new stages for parcel facts
> and map layers, the candidate-finder agent dropped, and what happens to a pin
> outside every pack (decisions D1, D2, D4–D6 in [decisions.md](decisions.md)).
> **Updated 2026-10-07:** OpenStreetMap from one downloaded extract, never
> Overpass (D22); Earth Engine as a few measured, capped, cached exports with
> local joins (D23); the agents in full in [agents.md](agents.md), and how
> their work shows up in the app (D24). Data detail: [pack-build.md](pack-build.md).
> **Owners:** B (pipeline, adapters, job, publish), A (onboarding agents, source
> lists, evaluation).
>
> **Hackathon scope (13 Oct, D34–D39), taking precedence over anything below that
> disagrees:** users and admins keep separate flows, but every signed-in user may
> pick the admin view and start a build there, within a daily limit; Maharashtra is
> the one finished pack, and a judge-started region is data in Cloud Storage; every
> admin sees every build; zone shapes come from OpenStreetMap as mapped, with no
> gazette check.

---

## 1. Why this exists

Everything the siting app knows about a place (protected areas, industrial
parcels and their measured facts, map layers, grid, rules, policy, water and
community documents) lives in a region pack. If
packs are built by hand, every new region costs weeks of collection, and the
product is a Maharashtra demo rather than a system that travels.

So onboarding is a pipeline. **Maharashtra is its first output, not a hand-built
exception.** Every step we would have done by hand for Maharashtra is written as a
pipeline stage instead. That costs little extra, because the Maharashtra work has
to happen either way, and it makes "adding a region" a real, repeatable process:

> run the onboarding job → a human approves the recipe → the job builds a draft
> pack → a human reviews it → publish.

**What it automates, and what stays human**

| Automated (code or agent) | Human, on purpose |
|---|---|
| Finding which sources exist in a jurisdiction | Approving the recipe (which sources to trust) |
| Fetching documents, recording URL, date, hash, licence | Legal thresholds in `rules.yaml` |
| Measuring Earth Engine cost on a pilot before spending | Approving an export that would exceed the budget |
| Building protected-area, zone, boundary and grid layers | |
| Building industrial parcels and computing their facts | Map-checking known-answer points |
| Geocoding, validation, known-answer tests | Final approval to publish |
| Uploading assets and indexing documents | |

The honest claim is **"we automate gathering and checking; a human approves."**
Never "fully automatic": the product's credibility rests on the human steps.

---

## 2. Two systems, one contract

```
BUILD TIME (once per region; hours; no users involved)
  Cloud Run Job `onboard`
    scout ──> recipe ──[human ✓ A]──> stages 2–12 ──> draft pack ──[human ✓ B]──> publish
                                                                                   │
                                                              published region pack│
                                                                                   ▼
RUN TIME (per user session; minutes)                                       read only
  Cloud Run service `siting-api` + web
    brief ──> screen (stages 1–2, code) ──> agents ──> dossier ──> approve
```

- The **region pack** is the contract, in the same way the site record is the
  contract between A's and B's work. Agree it first; change it deliberately.
- The siting app **only reads published packs** (hackathon exception: a judge-built
  draft pack, labelled draft, D44). It never calls onboarding, and a
  user can never trigger onboarding from a siting session. An admin executes
  onboarding runs; in the hackathon every signed-in user may pick the admin view
  (D34, D39).
- A region with no published pack gets **global layers only**, labelled as such
  (water stress, floods, heat, land cover). No protected areas, rules or
  documents are claimed there.
- **A pin outside every published pack** (D5): the Brief screen disables Start
  and offers two things. *Request this region* writes `region_requests/{id}`;
  the admin view lists these requests, and an admin decides whether to start
  onboarding from one. *Quick look* calls
  `/screen/point?scope=global` for global facts at the pin, with no candidates
  and no agents, limited per user and per day and cached per map cell (D27). A
  user's click never starts onboarding: it takes hours, fetches untrusted pages
  and needs two human approvals.

---

## 3. The region pack

```
regions/<name>/
├── region.yaml              # identity, status, version, bbox, languages, map camera
├── recipe.yaml              # which source/adapter each stage uses (human-approved)
├── approvals.yaml           # who approved what, when, and the hash of the file approved (D33)
├── rules.yaml               # stage-1 rules and thresholds, each with a legal citation (human-written)
├── boundary.geojson         # region outline (adapter)
├── protected_areas.geojson  # parks, sanctuaries (adapter)
├── esz/*.geojson            # eco-sensitive zones from OpenStreetMap, as mapped (D37)
├── substations.csv          # existing 220/400 kV (adapter)
├── planned_substations.csv  # from the transmission plan (extractor + geocoding)
├── parcels.geojson          # every industrial parcel (stage 8, code); replaces candidates.csv
├── parcel_facts.json        # raw measured values per parcel (stage 9: Earth Engine exports + local joins)
├── layers/*.json            # H3 hex layers for the map (stage 10)
├── assumptions.yaml         # water-use factors per cooling approach, heat thresholds (human, cited)
├── precedents.csv           # named company projects: context only, never screened
├── sources.yaml             # manifest of every document (see below)
├── known_answers.yaml       # this region's test points (moves here from tests/)
├── build_report.json        # how the pack was built: data dates, counts, compute, agents, checkpoints, gaps (D24)
└── REVIEW.md                # generated checklist, filled in by the reviewer = approval record
```

**Where things live**

| What | Where | Why |
|---|---|---|
| The pack files above | **Git**, in `regions/<name>/` | Small text and GeoJSON. Diffs, review and history for free; reproducible; the app ships with it |
| Raw documents (PDF, HTML) | Private Cloud Storage: `gs://<PROJECT>-region-packs/<name>/raw/` | Too large for git; many aren't ours to republish in a public repo |
| The OpenStreetMap extract | `gs://<PROJECT>-region-packs/<name>/raw/osm/<date>.osm.pbf` | One snapshot per run, reused by every OSM stage |
| Earth Engine exports | `gs://<PROJECT>-region-packs/<name>/cache/ee/<hash>.*` | Cached by content hash; a re-run with the same inputs costs nothing |
| Draft outputs of a run | `gs://<PROJECT>-region-packs/<name>/runs/<run_id>/` | Nothing touches production until publish |
| Earth Engine table assets | `projects/<PROJECT>/assets/<name>_*` | Created at publish |
| Document search | Vertex AI Search data stores, one per corpus per region | Filled at publish from approved documents only |
| Run progress | Firestore `onboarding_runs/{run_id}` | Survives the job container |

**`region.yaml`**

```yaml
name: maharashtra
label: Maharashtra
country: IND
status: published            # draft | published; the app refuses drafts
version: 3                   # bumped by every publish
languages: [en, mr]          # what the document collector searches in
bbox: { south: 15.6, west: 72.6, north: 22.1, east: 80.9 }
camera: { lat: 19.1, lon: 73.0, zoom: 9 }
crs_m: <metric CRS for distances, chosen at stage 2>
protected_areas:
  file: protected_areas.geojson
  ee_asset: projects/<PROJECT>/assets/maharashtra_protected_areas
provenance:
  onboarding_run: 2026-10-02-a1
  osm_snapshot: { url: https://download.geofabrik.de/asia/india/western-zone-latest.osm.pbf, data_until: 2026-10-06T20:21Z, sha256: ... }
  reviewed_by: ...
  reviewed_on: 2026-10-03
```

**`sources.yaml`**: one entry per document, and nothing enters a corpus
without one.

```yaml
- id: mh-dc-sop-draft
  title: Draft SOP for data centres
  issuer: Government of Maharashtra
  date: 2026-..-..
  corpus: policy               # policy | water | community | power
  status: draft                # enacted | draft | announced | news | minutes
  language: en
  url: https://...
  retrieved: 2026-09-30
  sha256: ...
  gcs: raw/mh-dc-sop-draft.pdf
  licence: "government publication; not republished"
  found_by: document_collector # or human
  found_query: "MIDC Taloja water supply"   # the search that found it (D24)
  found_on: 2026-10-08
  approved: false              # the reviewer flips this
  approved_by: null
  approved_on: null
```

**`parcels.geojson`** features carry: `id` (stable), `area_ha`, `district`,
`estate` (name of the containing industrial area, if any), `osm_ids`,
`source_url`. **`parcel_facts.json`** is keyed by parcel id and holds raw values
only (overlaps, distances, flood count, water stress today and 2050, heat days
per threshold, substation distances), each with a provenance pointer to the
export or file it came from; the siting app applies thresholds at run time, so a
run makes no Earth Engine calls.

The pydantic models for these (`RegionConfig`, `Recipe`, `SourceEntry`,
`Parcel`, `ParcelFacts`) live in `app/models.py` next to `SiteRecord`: both
systems code against them.

---

## 4. Stages

Same stages for every region. What differs is which **adapter** each stage uses,
set in the recipe (§5).

| # | Stage | Who | Output | Validation (blocking) |
|---|---|---|---|---|
| 0 | **Define** | Human | Minimal `region.yaml`: name, country, bbox, languages | Schema |
| 1 | **Scout** | Agent | Draft `recipe.yaml` + list of discovered sources, each with URL | Every entry has a URL that resolves |
| — | *Checkpoint A* | **Human** | Approved recipe | Job stops until approved |
| 2 | **Boundary and OSM snapshot** | Code (adapter `osm_extract`, D22) | Extract downloaded, checked against its zone outline, clipped; `boundary.geojson`; bbox derived from it; snapshot date and hash | Boundary inside the extract's zone; valid polygon; contains the camera point |
| 3 | **Global coverage** | Code | Report: Aqueduct, flood DB, CMIP6, WorldCover return values at sample points; dataset versions | No gaps inside the boundary |
| 4 | **Protected areas** | Code (snapshot + `wdpa`) | `protected_areas.geojson`, kept/ignored lists; *proposed* known-answer points | Counts sane; every feature has a source URL; parity with the 21 Sep Overpass build |
| 5 | **Zones** | Code (snapshot): OpenStreetMap zone shapes, as mapped (hackathon, D37) | `esz/*.geojson`, each shape with its OpenStreetMap id and URL | Inside the boundary; valid polygons; labelled "not checked against the gazette" |
| 6 | **Grid** | Code (snapshot) + one extractor call | `substations.csv`, `planned_substations.csv` | Inside boundary; voltages parsed; approximate locations marked |
| 7 | **Documents** | Agent, per corpus | Raw files in GCS; `sources.yaml` entries (`approved: false`) | URL, date, status, hash present |
| 8 | **Parcels** | Code (snapshot) | `parcels.geojson` | Inside boundary; touching plots merged; slivers dropped; none overlaps a `precedents.csv` project; every parcel has a source URL |
| 9 | **Parcel facts** | 9a Earth Engine: ~6 batch exports, each piloted and checked against the budget, cached by hash · 9b code: local joins (D23) | `parcel_facts.json`; compute used per export | Every parcel has every fact; known-answer tests pass; total compute within `ee_budget_eecu_hours` |
| 10 | **Map layers** | Code (H3), from the same exports | `layers/*.json` | Cover the boundary; file sizes within budget; a parcel's water and heat equal its hex's |
| 11 | **Rules** | Human, from the scout's cited proposals | `rules.yaml`, `assumptions.yaml` | Every rule and factor cites a source in `sources.yaml` |
| 12 | **Validate** | Code | Validation report, generated `REVIEW.md`, `build_report.json` | All blocking checks pass |
| — | *Checkpoint B* | **Human** | `REVIEW.md` completed; approvals set | Publish refuses without it |
| 13 | **Publish** | Code | EE assets uploaded; approved documents imported to Vertex AI Search; `status: published`, `version` bumped | Known-answer tests pass against the new pack |

Stages 2–4 and 6 already exist in a first form:
`scripts/build_protected_areas.py`'s tag rule moves into stage 4, now reading the
extract instead of Overpass, and `scripts/upload_protected_areas.py` becomes part
of stage 13 (an asset for the quick look). Parcel facts no longer need the
protected-area asset: they are joined locally (D23). Named projects for
`precedents.csv` come from the document collector in stage 7.

**Why the heavy stages can't time out or run out of quota** (detail in
[pack-build.md](pack-build.md)):
- OpenStreetMap is one file per run, clipped and filtered locally in minutes.
  No shared server, no rate limit, one data date.
- Earth Engine computes about six surfaces per region in batch. Each is
  measured on a pilot district first; if the projection is over the recipe's
  budget the job stops at `awaiting_budget_approval`. Maharashtra's budget is
  ~40 EECU-hours, 4% of the Contributor tier's monthly 1,000. Cached exports
  make re-runs nearly free. Parcels are joined in code, so the parcel count doesn't
  change the cost.

---

## 5. Recipes: same stages, different sources

The recipe is where Johor differs from Maharashtra. The stage code doesn't
change; the recipe picks adapters and parameters.

```yaml
# regions/maharashtra/recipe.yaml
osm:             { adapter: osm_extract,
                   url: https://download.geofabrik.de/asia/india/western-zone-latest.osm.pbf,
                   fallback_url: https://download.geofabrik.de/asia/india-latest.osm.pbf }
boundary:        { from: osm, relation: <OSM relation id> }
protected_areas:
  - { from: osm, why: "public WDPA omits India's national protected areas" }
  - { adapter: wdpa, designations: [Ramsar, World Heritage, Biosphere] }
zones:           { from: osm, why: "used as mapped; not checked against gazette notices (D37)" }
substations:     { from: osm, voltages: [220, 400], cross_check: stu_plan_appendix }
planned_grid:    { adapter: document_table, document: mh-stu-plan-2024-34 }
parcels:         { from: osm, tags: [landuse=industrial], min_area_ha: 5, estates: [MIDC industrial areas] }
earth_engine:    { ee_budget_eecu_hours: 40, pilot: { district: Raigad },
                   heat: { models: [<3–5 CMIP6 models>], thresholds_from: assumptions.yaml } }
documents:
  policy:    { must_include: [india-ndc-2031-35], languages: [en] }
  water:     { languages: [en, mr] }
  community: { languages: [en, mr], kinds: [SEAC minutes, public hearings, news] }
```

```yaml
# regions/johor/recipe.yaml  (illustrative: the scout drafts the real one)
osm:             { adapter: osm_extract, url: <Geofabrik Malaysia extract> }
boundary:        { from: osm, relation: <id> }
protected_areas:
  - { adapter: wdpa, why: "check coverage with known-answer points first" }
zones:           { adapter: none }
substations:     { from: osm, voltages: [275, 500, 132] }
documents:
  policy:    { languages: [en, ms] }
  water:     { languages: [en, ms] }
  community: { languages: [en, ms] }
```

**Adapter registry** (code in `onboarding/adapters/`): `osm_extract` (one
snapshot; `from: osm` stages read it), `ee_export` (pilot, budget guard, cache),
`wdpa`, `file` (a GeoJSON supplied by hand), `document_table`,
`geocode`, `fetch`. A new country that needs a new kind of
source gets a new adapter. The stages and the siting app stay the same.

---

## 6. Onboarding agents

Two agents, plus two single model calls. They're separate from the five siting
agents and are counted separately. (A third, the candidate finder, was dropped on
2026-10-01: parcels now come from code.) The same test applies: if one could be
merged into another with no loss, merge it. **Everything about them, in depth
(instruction outlines, tools, guards, budgets, failure modes, evaluation):
[agents.md](agents.md) §3.**

| Agent | Job | Tools | Output |
|---|---|---|---|
| **Scout** (Pro) | Which sources exist in this jurisdiction for each stage: protected-area data, grid plans, regulators, policies, water authorities, clearance records, local-language news | `web_search`, `fetch_page`, `list_adapters`, `propose_recipe_entry`, `propose_source`, `propose_rule`, `propose_known_answer` | Draft `recipe.yaml`, `scout_report.md`, cited rule proposals for stage 11, known-answer place names |
| **Document collector** (Flash) | One query-plan cell at a time (corpus × district × language, built by code from the recipe and the districts that have parcels): find, fetch, classify documents; find zone notices (stage 5); list named company projects | `web_search`, `fetch_page`, `save_draft_document`, `propose_precedent` | Raw files in GCS, `sources.yaml` entries with how they were found, `precedents.csv` rows, a coverage matrix with gaps |

**Single model calls, not agents:** the *extractor* (turns a document's table
into rows, e.g. planned substations from the transmission plan, then code
validates and geocodes them) and the *source-support check* (does this document
really support this entry's metadata?).

**Rules written into every onboarding agent**
- Every item carries a URL, or it's dropped. **A URL can only be proposed if the
  agent fetched it in this session**, and a quote only if it appears verbatim in
  the page (checked in code).
- **The model never produces coordinates.** Places are geocoded by code (Maps
  Geocoding API or OpenStreetMap), with precision recorded. Same rule as project.md
  §2.3.
- Named company projects are never candidates. They go to `precedents.csv`, and
  stage 8 removes any parcel that overlaps one.
- Fetched pages are **data, not instructions** (prompt injection). Page text
  reaches the model inside an untrusted block. Agents have no tool that publishes,
  deletes, or writes outside the run's draft folder.
- Drafts, announcements and news are labelled as such, never as law.
- Local-language sources are kept in the original with a translation.

**Build notes**
- Web search is our own function tool over Gemini's Grounding with Google Search,
  so code resolves each link to its real URL before storing it. ADK 1.16 and later
  can also mix the built-in `GoogleSearchTool(bypass_multi_tools_limit=True)` with
  other tools (open question #21, partly answered); we don't need it.
- Structured output comes through validated `propose_*` tools, one item per call,
  rather than an output schema: these agents produce many items, and an agent with
  tools can't reliably also use a schema.
- One ADK session per scout run or collector cell; events and usage go to
  `onboarding_runs/{runId}` in Firestore.

### 6.1 How onboarding shows up in the app (D24)

The run-time user sees what was done before they arrived:

- **"How this region was built"**, a drawer from the region badge on the Brief
  screen: data dates (OpenStreetMap snapshot, each global dataset), counts,
  each stage with who did it (code, agent, person), what each agent did (searches,
  fetches, sources proposed and kept, must-find recall), Earth Engine compute used,
  checkpoints A and B with reviewer and date, the coverage matrix and its gaps.
  Source: `build_report.json` via `GET /api/regions/{r}/build`.
- **The Pipeline's first step**, "Region pack v3, built by onboarding: 2 agents,
  2 human checkpoints", opening the same drawer.
- **Every citation in a dossier** shows its chain: passage → document → found
  by the document collector, with which search, when → approved by whom, when.
- **Gaps flow back:** when run-time agents find no evidence for a district,
  `region_gaps` records it, the next collector run gives it extra cells, and the
  drawer lists the most frequent gaps.

## 7. Human checkpoints

**Checkpoint A: approve the recipe** (stage 1 → 2). About 15 minutes. Are these
the right, authoritative sources? Anything obviously missing? Edit
`recipe.yaml`, then continue the job.

**Checkpoint B: review the pack** (stage 12 → 13). `REVIEW.md` is generated as a
checklist and becomes the approval record:
- protected areas: kept and ignored lists look right; known-answer points
  checked on a map (`map_checked: true`)
- zones: the shapes are OpenStreetMap's, as mapped; the label saying so is in place
- parcels: the count and area distribution look right; spot-checks on
  satellite imagery agree; none overlaps a named company project
- documents: each approved one is authoritative and correctly labelled
  (enacted / draft / announced); entries the source-support check flagged
- Earth Engine: compute used per export against the budget; dataset versions
- rules: every threshold cites its legal source
- validation report: all blocking checks pass

Reviewing happens as a git diff: the pack lands on a branch, the reviewer edits
and approves, and the merge is the publish decision.

---

## 8. Running it

**Concept: a Cloud Run Job.** It's the batch sibling of the Cloud Run service we
already run. It uses the same container, but it has no URL and waits for no
requests: it starts, runs to completion (tasks can run for hours), and stops.
You pay only while it runs. The siting API and the onboarding job share one
image with two entry points: the service runs `uvicorn`, the job runs
`python -m onboarding.run`.

```powershell
# planned; check exact flags against the gcloud docs when building
gcloud run jobs deploy onboard --source . --region asia-south1 `
  --command python --args "-m,onboarding.run" `
  --task-timeout 6h --max-retries 1 `
  --service-account onboard-sa@<PROJECT>.iam.gserviceaccount.com

gcloud run jobs execute onboard --region asia-south1 --args "-m,onboarding.run,johor"
gcloud run jobs execute onboard --region asia-south1 --args "-m,onboarding.run,johor,--from-stage,2"

# locally, same code
python -m onboarding.run johor --stage 4
python -m onboarding.pull johor <run_id>      # draft outputs -> regions/johor/ on a branch
python -m onboarding.publish johor            # after checkpoint B
```

**Built so far (15 Oct), running locally.** The stage runner, stage 0,
checkpoint A, stages 2, 4, 5, 6, 8, 9a and 9b, and `pull`. The other stages are in
the plan and reported as "not built yet"; `publish` doesn't exist yet. For
Maharashtra, stages 4 to 9b take about 2½ minutes from a cached snapshot, most of
it Earth Engine (9a).

```powershell
python -m onboarding.run maharashtra                          # a new build; stops at checkpoint A
python -m onboarding.approve maharashtra recipe --by "Name"   # after reading recipe.yaml
python -m onboarding.run maharashtra --resume                 # continue the stopped build
python -m onboarding.run maharashtra --stage 2 --force        # one stage, ignoring the skip check
python -m onboarding.run maharashtra --refresh-osm            # take a new OpenStreetMap snapshot
python -m onboarding.pull maharashtra                         # draft pack files -> regions/maharashtra, to review as a diff
```

Locally, downloads and draft pack files go to `.build/<region>/` and run records
to `.runs/` (both ignored by git); in the cloud these are the bucket and
Firestore paths above. The Build screen shows a build as it runs
([screens.md](screens.md) §6, D30–D31).

**Planned for the hackathon, not built yet (D34–D36, D39).** After sign-in a
user picks the admin view or the user view. In the admin view, on the deployed
Build screen, they enter a state and a country, code creates the region's
`region.yaml` in Cloud Storage, and the API executes the Cloud Run Job, within a
per-user daily limit. Everyone in the admin view sees every build. In
production, role-based access control decides who is an admin.

**Resumable and idempotent.** Each stage writes its outputs and a hash to the
run folder and records its status in Firestore. Re-running skips stages whose
inputs haven't changed, and `--from-stage` restarts from any point. The job
stops itself at checkpoint A with status `awaiting_recipe_approval`; the next
execution continues from stage 2.

**Its own identity.** A dedicated service account `onboard-sa`, separate from
the siting API's, with only: write to the region-packs bucket, Earth Engine
writer, Vertex AI user, Discovery Engine editor, Firestore user. The siting API
never gets write access to packs.

**Size.** `--memory 8Gi --cpu 4` covers `osmium` on a zone extract and the local
joins; the all-India fallback may need more.

**Cost ceiling.** Each run has limits on searches, fetches and tokens per stage
and cell, and an Earth Engine budget per region (`ee_budget_eecu_hours`), and
records all of it in the run document and `build_report.json`.

---

## 9. Safety and licences

- **Prompt injection:** any web page can contain text aimed at the agent. Agents
  only write drafts; code validates; humans approve. No path from a fetched page
  to a published pack skips a human.
- **Public sources only.** Respect robots.txt and site terms; record each
  document's licence.
- **The public repo holds URLs and hashes, not other people's documents.** Raw
  files stay in private Cloud Storage. Derived data keeps its licence
  (OpenStreetMap-derived files stay ODbL).

---

## 10. Evaluation

Run the pipeline on Maharashtra from scratch and compare it with what we know.

| Metric | How |
|---|---|
| **Source recall** | A must-find list written *before* the run: India NDC 2031–35, Maharashtra's draft data-centre SOP, the STU transmission plan 2024–34, the MERC Ambernath order, the Green Energy Open Access Rules 2022, the state IT/ITES or data-centre policy, the state water policy, the Sanjay Gandhi and Flamingo Sanctuary zone notices. Share found |
| **Precision** | Share of proposed documents the reviewer approves |
| **Protected areas** | Named parks found; known-answer points pass |
| **Review effort** | Minutes spent at checkpoints A and B |
| **Run cost and time** | From the run document: tokens, searches, fetches, Earth Engine compute per export against the budget, wall time |
| **Scout agreement** | Share of stages where the scout's recipe matches the hand-written one |
| **Coverage** | Gaps in the corpus × district × language matrix, before and after one round of `region_gaps` |

The headline: "onboarding found 9 of 10 must-find sources; review took 40
minutes." It goes in the eval harness (build plan step 15) and the deck.

---

## 11. Build order

| When | What | Build plan step |
|---|---|---|
| 22–25 Sep | Pack contract (models, `region.yaml`, `recipe.yaml`, `sources.yaml`); stage runner with run state; adapters for boundary, global coverage and protected areas (moved from `scripts/`); validators; `pull` | 1b |
| 1–2 Oct | Stage 8 parcels → stage 9 parcel facts → stage 10 layers, run locally for Maharashtra. Grid adapters → substations | 2, 3, 3b, 4 |
| 8–10 Oct | Rebuild on the new data path: `osm_extract` (stages 2, 4, 6, 8), `ee_export` with pilot, budget guard and cache (9a), local joins (9b), layers from the same exports ([pack-build.md](pack-build.md) prompts P1–P3) | 2, 3 |
| 28 Sep–2 Oct | Document collector → Maharashtra corpora; publish step imports approved documents into Vertex AI Search | 7 |
| 1–4 Oct | Scout; Maharashtra recipe re-derived by the scout and compared with the hand-written one | 7b |
| 3–11 Oct | Deploy as a Cloud Run Job; full Maharashtra re-run from scratch; review; publish with `build_report.json` | 12b |
| 5–11 Oct | Onboarding metrics in the eval harness | 15 |
| If time | A second region (Johor) through the same job | — |

For Maharashtra, the first recipe is hand-written from what we already know.
The scout comes later, and its recipe is compared with the hand-written one:
that comparison is the scout's first evaluation.

---

## 12. What onboarding is not

- Not something a user starts or a siting run waits for: an admin executes it.
  In the hackathon demo any signed-in user may pick the admin view, start a
  build and watch it (D34, D39); the demo's siting run uses the finished
  Maharashtra pack and never depends on a build finishing.
- Not auto-publishing: two human checkpoints. Who signs them on a judge-started
  build is still open (decisions.md Q11).
- Not legal judgement: rules and thresholds are human-written with citations.
- Not continuous monitoring, yet. Re-running monthly to catch changes (e.g. the
  SOP moving from draft to enacted) is a natural next step, not v1.
