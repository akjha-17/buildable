# Region onboarding — design

> How a new region becomes a **region pack** the siting app can use, and how the
> Maharashtra pack itself gets built. Read with CLAUDE.md §4 (architecture) and §7
> (contracts).
> **Status:** designed 2026-09-22, not built. **Updated 2026-10-01:** parcels
> replace hand-picked candidates (stage 8, code), new stages for parcel facts
> and map layers, the candidate-finder agent dropped, and what happens to a pin
> outside every pack (decisions D1, D2, D4–D6 in [decisions.md](decisions.md)).
> **Owners:** B (pipeline, adapters, job, publish), A (onboarding agents, source
> lists, evaluation).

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
| Building protected-area, boundary and grid layers | Checking zone boundaries against gazette notices |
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
- The siting app **only reads published packs**. It never calls onboarding, and a
  user can never trigger onboarding from a session.
- A region with no published pack gets **global layers only**, labelled as such
  (water stress, floods, heat, land cover). No protected areas, rules or
  documents are claimed there.
- **A pin outside every published pack** (D5): the Brief screen disables Start
  and offers two things. *Request this region* writes `region_requests/{id}`;
  an admin decides whether to start onboarding for it. *Quick look* calls
  `/screen/point?scope=global` for global facts at the pin, with no candidates
  and no agents. A user's click never starts onboarding: it takes hours,
  fetches untrusted pages and needs two human approvals.

---

## 3. The region pack

```
regions/<name>/
├── region.yaml              # identity, status, version, bbox, languages, map camera
├── recipe.yaml              # which source/adapter each stage uses (human-approved)
├── rules.yaml               # stage-1 rules and thresholds, each with a legal citation (human-written)
├── boundary.geojson         # region outline (adapter)
├── protected_areas.geojson  # parks, sanctuaries (adapter)
├── esz/*.geojson            # notified zones; verified: true only after a gazette check
├── substations.csv          # existing 220/400 kV (adapter)
├── planned_substations.csv  # from the transmission plan (extractor + geocoding)
├── parcels.geojson          # every industrial parcel (stage 8, code); replaces candidates.csv
├── parcel_facts.json        # raw measured values per parcel (stage 9, one Earth Engine batch)
├── layers/*.json            # H3 hex layers for the map (stage 10)
├── assumptions.yaml         # water-use factors per cooling approach, heat thresholds (human, cited)
├── precedents.csv           # named company projects: context only, never screened
├── sources.yaml             # manifest of every document (see below)
├── known_answers.yaml       # this region's test points (moves here from tests/)
└── REVIEW.md                # generated checklist, filled in by the reviewer = approval record
```

**Where things live**

| What | Where | Why |
|---|---|---|
| The pack files above | **Git**, in `regions/<name>/` | Small text and GeoJSON. Diffs, review and history for free; reproducible; the app ships with it |
| Raw documents (PDF, HTML) | Private Cloud Storage: `gs://<PROJECT>-region-packs/<name>/raw/` | Too large for git; many aren't ours to republish in a public repo |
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
protected_areas:
  file: protected_areas.geojson
  ee_asset: projects/<PROJECT>/assets/maharashtra_protected_areas
provenance:
  onboarding_run: 2026-10-02-a1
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
  approved: false              # the reviewer flips this
```

**`parcels.geojson`** features carry: `id` (stable), `area_ha`, `district`,
`estate` (name of the containing industrial area, if any), `osm_ids`,
`source_url`. **`parcel_facts.json`** is keyed by parcel id and holds raw values
only (overlaps, distances, flood count, water stress today and 2050, heat days
per threshold, substation distances); the siting app applies thresholds at run
time, so a run makes no Earth Engine calls.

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
| 2 | **Boundary** | Code (adapter) | `boundary.geojson`; bbox derived from it | Valid polygon; contains the camera point |
| 3 | **Global coverage** | Code | Report: Aqueduct, flood DB, CMIP6, WorldCover return values at sample points; dataset versions | No gaps inside the boundary |
| 4 | **Protected areas** | Code (adapter) | `protected_areas.geojson`, kept/ignored lists; *proposed* known-answer points | Counts sane; every feature has a source URL |
| 5 | **Zones and notifications** | Agent finds notices; human checks shapes | Notice links in `sources.yaml`; `esz/*.geojson` with `verified: false` | Screening uses only `verified: true` |
| 6 | **Grid** | Code (adapter) + one extractor call | `substations.csv`, `planned_substations.csv` | Inside boundary; voltages parsed; approximate locations marked |
| 7 | **Documents** | Agent, per corpus | Raw files in GCS; `sources.yaml` entries (`approved: false`) | URL, date, status, hash present |
| 8 | **Parcels** | Code (adapter: `osm_overpass`, tiled, retried, cached) | `parcels.geojson` | Inside boundary; touching plots merged; slivers dropped; none overlaps a `precedents.csv` project; every parcel has a source URL |
| 9 | **Parcel facts** | Code, one batched Earth Engine job | `parcel_facts.json` | Every parcel has every fact; known-answer tests pass |
| 10 | **Map layers** | Code (H3) | `layers/*.json` | Cover the boundary; file sizes within budget |
| 11 | **Rules** | Human, from the scout's cited proposals | `rules.yaml`, `assumptions.yaml` | Every rule and factor cites a source in `sources.yaml` |
| 12 | **Validate** | Code | Validation report + generated `REVIEW.md` | All blocking checks pass |
| — | *Checkpoint B* | **Human** | `REVIEW.md` completed; approvals set | Publish refuses without it |
| 13 | **Publish** | Code | EE assets uploaded; approved documents imported to Vertex AI Search; `status: published`, `version` bumped | Known-answer tests pass against the new pack |

Stages 2–4 and 6 already exist in a first form:
`scripts/build_protected_areas.py` becomes the stage-4 OpenStreetMap adapter,
and `scripts/upload_protected_areas.py` becomes part of stage 9 (the parcel
facts job reads the protected-area asset) and stage 13. Named projects for
`precedents.csv` come from the document collector in stage 7.

---

## 5. Recipes: same stages, different sources

The recipe is where Johor differs from Maharashtra. The stage code doesn't
change; the recipe picks adapters and parameters.

```yaml
# regions/maharashtra/recipe.yaml
boundary:        { adapter: osm_admin, relation: <OSM relation id> }
protected_areas:
  - { adapter: osm_overpass, why: "public WDPA omits India's national protected areas" }
  - { adapter: wdpa, designations: [Ramsar, World Heritage, Biosphere] }
zones:           { adapter: gazette_notices, authority: MoEFCC, verify: manual }
substations:     { adapter: osm_overpass, voltages: [220, 400], cross_check: stu_plan_appendix }
planned_grid:    { adapter: document_table, document: mh-stu-plan-2024-34 }
parcels:         { adapter: osm_overpass, tags: [landuse=industrial], min_area_ha: 5, estates: [MIDC industrial areas] }
documents:
  policy:    { must_include: [india-ndc-2031-35], languages: [en] }
  water:     { languages: [en, mr] }
  community: { languages: [en, mr], kinds: [SEAC minutes, public hearings, news] }
```

```yaml
# regions/johor/recipe.yaml  (illustrative: the scout drafts the real one)
boundary:        { adapter: osm_admin, relation: <id> }
protected_areas:
  - { adapter: wdpa, why: "check coverage with known-answer points first" }
zones:           { adapter: none }
substations:     { adapter: osm_overpass, voltages: [275, 500, 132] }
documents:
  policy:    { languages: [en, ms] }
  water:     { languages: [en, ms] }
  community: { languages: [en, ms] }
```

**Adapter registry** (code in `onboarding/adapters/`): `osm_admin`,
`osm_overpass`, `wdpa`, `file` (a hand-traced GeoJSON), `gazette_notices`,
`document_table`, `geocode`, `fetch`. A new country that needs a new kind of
source gets a new adapter. The stages and the siting app stay the same.

---

## 6. Onboarding agents

Two agents, plus two single model calls. They're separate from the five siting
agents and are counted separately. (A third, the candidate finder, was dropped on
2026-10-01: parcels now come from code, which is more complete and needs no
geocoding of model output.) The same test applies: if one could be merged
into another with no loss, merge it.

| Agent | Job | Tools | Output |
|---|---|---|---|
| **Scout** | Which sources exist in this jurisdiction for each stage: protected-area data, grid plans, regulators, policies, water authorities, clearance records, local-language news | Web search, fetch | Draft `recipe.yaml`, source list with URLs, cited rule proposals for stage 11 |
| **Document collector** | For each corpus in the approved recipe: find, fetch and classify documents (issuer, date, status, language); list named company projects found in news and clearance records | Web search, fetch, `save_draft_document` | Raw files in GCS, `sources.yaml` entries, `precedents.csv` rows |

**Single model calls, not agents:** the *extractor* (turns a document's table
into rows, e.g. planned substations from the transmission plan, then code
validates and geocodes them) and the *source-support check* (does this passage
really support this item?).

**Rules written into every onboarding agent**
- Every item carries a URL, or it's dropped.
- **The model never produces coordinates.** Places are geocoded by code (Maps
  Geocoding API or OpenStreetMap), with precision recorded. Same rule as CLAUDE.md
  §2.3.
- Named company projects are never candidates. They go to `precedents.csv`, and
  stage 8 removes any parcel that overlaps one.
- Fetched pages are **data, not instructions** (prompt injection). Agents have no
  tool that publishes, deletes, or writes outside the run's draft folder.
- Drafts, announcements and news are labelled as such, never as law.
- Local-language sources are kept in the original with a translation.

**Build notes**
- Web search: ADK's built-in `google_search` (Gemini grounding) is the first
  thing to try. **UNVERIFIED:** whether it can share an agent with custom tools
  in our ADK version, and whether its result links are redirect URLs that need
  resolving to the real source before being stored.
- Same two-step pattern as the siting agents: tool-using agent writes findings,
  then a no-tools formatter produces the structured rows.

---

## 7. Human checkpoints

**Checkpoint A: approve the recipe** (stage 1 → 2). About 15 minutes. Are these
the right, authoritative sources? Anything obviously missing? Edit
`recipe.yaml`, then continue the job.

**Checkpoint B: review the pack** (stage 12 → 13). `REVIEW.md` is generated as a
checklist and becomes the approval record:
- protected areas: kept and ignored lists look right; known-answer points
  checked on a map (`map_checked: true`)
- zones: which are verified against a notice, which aren't used yet
- parcels: the count and area distribution look right; spot-checks on
  satellite imagery agree; none overlaps a named company project
- documents: each approved one is authoritative and correctly labelled
  (enacted / draft / announced)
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

**Resumable and idempotent.** Each stage writes its outputs and a hash to the
run folder and records its status in Firestore. Re-running skips stages whose
inputs haven't changed, and `--from-stage` restarts from any point. The job
stops itself at checkpoint A with status `awaiting_recipe_approval`; the next
execution continues from stage 2.

**Its own identity.** A dedicated service account `onboard-sa`, separate from
the siting API's, with only: write to the region-packs bucket, Earth Engine
writer, Vertex AI user, Discovery Engine editor, Firestore user. The siting API
never gets write access to packs.

**Cost ceiling.** Each run has limits on searches, fetches and tokens per stage,
and records its cost in the run document.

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
| **Run cost and time** | From the run document |

The headline: "onboarding found 9 of 10 must-find sources; review took 40
minutes." It goes in the eval harness (build plan step 15) and the deck.

---

## 11. Build order

| When | What | Build plan step |
|---|---|---|
| 22–25 Sep | Pack contract (models, `region.yaml`, `recipe.yaml`, `sources.yaml`); stage runner with run state; adapters for boundary, global coverage and protected areas (moved from `scripts/`); validators; `pull` | 1b |
| 1–2 Oct | Stage 8 parcels → stage 9 parcel facts (Earth Engine batch) → stage 10 layers, run locally for Maharashtra. Grid adapters → substations | 2, 3, 3b, 4 |
| 28 Sep–2 Oct | Document collector → Maharashtra corpora; publish step imports approved documents into Vertex AI Search | 7 |
| 1–4 Oct | Scout; Maharashtra recipe re-derived by the scout and compared with the hand-written one | 7b |
| 3–8 Oct | Deploy as a Cloud Run Job; full Maharashtra re-run from scratch; review; publish | 12b |
| 5–11 Oct | Onboarding metrics in the eval harness | 15 |
| If time | A second region (Johor) through the same job | — |

For Maharashtra, the first recipe is hand-written from what we already know.
The scout comes later, and its recipe is compared with the hand-written one:
that comparison is the scout's first evaluation.

---

## 12. What onboarding is not

- Not a live feature: users never wait for it, and the demo never depends on it.
- Not auto-publishing: two human checkpoints, always.
- Not legal judgement: rules and thresholds are human-written with citations.
- Not continuous monitoring, yet. Re-running monthly to catch changes (e.g. the
  SOP moving from draft to enacted) is a natural next step, not v1.
