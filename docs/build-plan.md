# Build plan — step by step

> How to build Buildable (siting under constraints), in the order that de-risks it fastest.
> Each step names what to build, which Google tool it uses, what to learn first
> (see [concepts.md](concepts.md)), and how you know it is done.
> Dates line up with the sprint board phases.
> **Last updated:** 2026-10-01 · Steps 0 and 1 done · region onboarding added
> (steps 1b, 7b, 12b; design in [onboarding.md](onboarding.md)) · **1 Oct:**
> architecture settled ([architecture.md](architecture.md),
> [decisions.md](decisions.md)); steps 2, 3, 4, 6, 8, 9, 12 and 16 updated to
> match; the critical path to the 4 Oct milestone is in
> [plan-to-oct4.md](plan-to-oct4.md). **7 Oct:** the pack's data path changed
> (OpenStreetMap from one extract, Earth Engine as measured and capped exports
> with local joins: [pack-build.md](pack-build.md), D22–D23) and the agents got
> their own reference with new run-time mechanisms ([agents.md](agents.md),
> D24–D29); steps 1b, 2, 3, 3b, 11 and 15 updated.

**Status on 15 Oct, evening.** Phase 3 done: `rules.yaml` (R1–R5, four flags, four
measures), the funnel in code (`app/screening/`: rules, Pareto, rank; same brief, same
result, tested), siting runs in Firestore (`app/runs/`) and the runs API. For 200 MW
within 80 km of Navi Mumbai: 122 candidates, 25 excluded, 8 in the trade-off set, 5
shortlisted, in 0.04 s. Next: Gemini (the brief, then the agents).

**Status on 15 Oct.** Phase 2 done: Maharashtra's pack data is built by stages 4, 5,
6, 8, 9a and 9b and pulled into `regions/maharashtra/`: 1,393 parcels, each with
protected-area, zone, grid, water (today and 2050), flood, mangrove, tree-cover and
forest-land facts. Heat is cut. Next: the siting run's code half (funnel, runs API,
Firestore), then the agents.

**Status on 13 Oct.** Hackathon-scope decisions D34–D39 take precedence over the
steps below where they disagree: after sign-in every user picks the admin view or
the user view, and in the admin view can start a region build (step 12b gains
sign-in, the view chooser, a state and country form and a daily limit);
zone shapes come from OpenStreetMap as mapped (step 3, item 7); Earth Engine's
work is shown on the Build screen and in every dossier.

**Status on 11 Oct.** Building has started, onboarding first. Working on a
laptop: the stage runner with run records, stage 0, checkpoint A with a signed
approval, stage 2 (OpenStreetMap snapshot, Maharashtra's outline and 36
districts), the `/api/onboarding` routes and the Build screen (React + Vite) that
shows a build live (decisions D30–D33). Next: stages 4, 6 and 8 from the same
snapshot, then `pull` into the pack.

**Status on 1 Oct.** Working and deployed: `/health`, `/screen/point` on Cloud
Run, the OpenStreetMap protected-area layer, known-answer tests, the static
landing page. Everything from step 1b on is still to build. For the 4 Oct
milestone, follow plan-to-oct4.md; the steps below stay the reference for what
each part must do.

Code sketches below are illustrative. Library APIs (ADK in particular) have
renamed classes between releases, so check each one against the current docs
before copying.

---

## Repo layout

Two deployable services, one batch job and a front end. Start with fewer moving
parts; split only where the split is itself the point (the MCP server is) or the
lifecycle really differs (the onboarding job is).

```
siting/
├── project.md                  # project context (copy from AiBuilder)
├── docs/                      # this folder
├── DESIGN.md                  # design tokens + rules for the coding agent's UI work
├── regions/                   # region packs, WRITTEN BY ONBOARDING, read by the app
│   └── maharashtra/           # full layout: onboarding.md §3
│       ├── region.yaml        # status, version, bbox, languages, camera, provenance
│       ├── recipe.yaml        # which source/adapter each onboarding stage uses
│       ├── rules.yaml         # stage-1 rules and thresholds, each cited (human-written)
│       ├── boundary.geojson, protected_areas.geojson, esz/
│       ├── substations.csv, planned_substations.csv
│       ├── parcels.geojson    # every industrial parcel (stage 8; replaces candidates.csv)
│       ├── parcel_facts.json  # raw measured values per parcel (stage 9, Earth Engine batch)
│       ├── layers/            # H3 hex layers for the map (stage 10)
│       ├── assumptions.yaml   # water-use factors per cooling approach, heat thresholds
│       ├── precedents.csv     # named projects: context only
│       ├── sources.yaml       # manifest of every document (raw files in private GCS)
│       ├── known_answers.yaml # this region's test points
│       └── REVIEW.md          # the approval record
├── onboarding/                # Cloud Run JOB: builds region packs; never serves users
│   ├── run.py                 # stage runner: state, resume, checkpoints
│   ├── stages/                # one module per stage (onboarding.md §4)
│   ├── adapters/              # osm_extract, ee_export, wdpa, file, gazette_notices,
│   │                          #   document_table, geocode, fetch
│   ├── agents/                # scout.py, document_collector.py, tools.py, query_plan.py
│   ├── validate.py            # blocking checks + REVIEW.md generation
│   ├── pull.py                # draft outputs -> regions/<name>/ on a branch
│   └── publish.py             # draft -> published: EE assets, Vertex AI Search imports
├── app/                       # Cloud Run service 1: API + agents
│   ├── main.py                # FastAPI: /brief, /screen, /runs, /scenario
│   ├── models.py              # pydantic: Brief, SiteRecord, RunEvent, and the region
│   │                          #   pack contract: RegionConfig, Recipe, SourceEntry, Parcel
│   ├── regions.py             # loads published packs only
│   ├── screening/             # deterministic layer — NO model calls here
│   │   ├── ee_client.py       # Earth Engine lookups
│   │   ├── rules.py           # stage 1: hard feasibility
│   │   └── pareto.py          # stage 2: resilience comparison
│   ├── agents/                # generative layer
│   │   ├── water.py
│   │   ├── policy.py
│   │   ├── community.py
│   │   ├── adjudicator.py
│   │   ├── critic.py
│   │   └── pipeline.py        # how they are wired together
│   └── store.py               # Firestore reads/writes
├── geo_mcp/                   # Cloud Run service 2: MCP server over screening
│   └── server.py
├── web/                       # front end (Firebase Hosting)
│   └── ...
└── eval/
    ├── cases.jsonl            # hand-labelled test cases
    ├── faults.jsonl           # deliberately broken drafts for the critic
    └── run_eval.py
```

**The rule the layout enforces:** nothing under `screening/` imports a model
client. If you ever find yourself calling Gemini from `screening/`, stop — that
is the invariant in project.md §2.3 breaking.

**The second rule: no region is hard-coded.** Maharashtra is our only full pack,
but the engine loads it from `regions/maharashtra/` like any other. Rule
thresholds, industrial parcels, corpora and map camera all come from the pack. The
global layers (protected areas, Aqueduct, floods, heat) need no per-region work.
This is what makes "built to travel across JAPAC" true, and it costs almost
nothing if done from the start.

**The third rule: packs come out of the onboarding pipeline.** Don't hand-edit a
pack outside it, except at the two human checkpoints (approve the recipe, review
the draft), where edits are expected and recorded in `REVIEW.md`. If you find
yourself collecting data for Maharashtra by hand, write it as a stage or adapter
instead: that's the step Johor will need too.

---

## Step 0 — Accounts and access · 15–20 Sep · Owner: B · **done**

Every command actually run is in [runbook.md](runbook.md).

**Build**
- Google Cloud project with billing and a budget alert.
- Enable APIs: Vertex AI, Cloud Run, Artifact Registry, Cloud Build, Firestore,
  Cloud Storage, Secret Manager, Discovery Engine (Vertex AI Search), Earth
  Engine, Maps JavaScript API.
- Register the project for Earth Engine. Confirm which access tier applies
  (non-commercial vs commercial) before building on it.
- Local auth: `gcloud auth login` and `gcloud auth application-default login`.
- A Maps JavaScript API key, restricted to your web origins.

**Learn first:** [Cloud projects, APIs and credentials](concepts.md#12-cloud-projects-identity-and-credentials).

**Done when:** `python -c "import ee; ee.Initialize(project='YOUR_PROJECT'); print(ee.Number(1).getInfo())"` prints `1`.

**Pitfall:** Earth Engine registration can take days. It is the one task that
blocks everything in week 2. Start it first.

---

## Step 1 — Walking skeleton · 15–20 Sep · Owner: B · **done**

**Build**
- FastAPI app with `/health`, containerised, deployed to Cloud Run.
- Front end placeholder on Firebase Hosting that calls `/health`.

**Google tools:** Cloud Run, Artifact Registry, Cloud Build, Firebase Hosting.

**Learn first:** [Serverless containers and Cloud Run](concepts.md#11-serverless-containers-cloud-run).

**Done when:** a public URL shows "API OK", and redeploying takes one command.

Also done during this step (21 Sep): `/screen/point` on Earth Engine, the
OpenStreetMap protected-area layer as an Earth Engine asset, and known-answer
tests. See step 3.

---

## Step 1b — Region pack contract and onboarding skeleton · 22–25 Sep · Owner: B (A reviews the contract)

Everything region-specific from here on is produced by onboarding stages, so the
stage runner and the pack contract come before the data steps that use them.
Design: [onboarding.md](onboarding.md).

**Build**
- Pack contract in `app/models.py`: `RegionConfig` (`region.yaml`), `Recipe`
  (`recipe.yaml`), `SourceEntry` (`sources.yaml`), `Candidate`
  (`parcels.geojson`, see step 2). Add `status: draft | published` and `version` to
  `region.yaml`; `app/regions.py` refuses non-published packs.
- `onboarding/run.py`: runs named stages for a region; writes outputs and hashes
  to a run folder; records stage status in Firestore `onboarding_runs/{run_id}`;
  skips stages whose inputs haven't changed; `--stage` and `--from-stage`; stops
  at checkpoint A with `awaiting_recipe_approval`.
- Cloud Storage bucket `gs://<PROJECT>-region-packs/` (raw documents, run drafts).
- First adapters and stages, all code:
  - stage 2 `osm_extract`: download the Geofabrik extract, check coverage,
    clip; boundary → `boundary.geojson` (D22, [pack-build.md](pack-build.md) §2)
  - stage 3 global coverage check (Aqueduct, flood DB, CMIP6, WorldCover at
    sample points; record dataset versions)
  - stage 4: move `scripts/build_protected_areas.py`'s tag rule into stage 4,
    reading the extract instead of Overpass, plus a `wdpa` adapter; parity test
    against the 21 Sep file; propose known-answer points
- `validate.py` (blocking checks; generates `REVIEW.md`), `pull.py`, and a first
  `publish.py` that uploads the Earth Engine asset (moves
  `scripts/upload_protected_areas.py` in) and runs the known-answer tests.
- Move `tests/known_answers.yaml` to `regions/maharashtra/known_answers.yaml`;
  the test reads every published region's file.
- Write Maharashtra's first `recipe.yaml` by hand from what we already know
  (onboarding.md §5). The scout (step 7b) will be evaluated against it.

**Learn first:** [Build-time pipelines](concepts.md#15-build-time-pipelines-onboarding-a-region).

**Done when:** `python -m onboarding.run maharashtra --from-stage 2 --to-stage 4`
reproduces today's `protected_areas.geojson` and the known-answer tests pass
against it; a second run skips all three stages as unchanged.

**Pitfall:** don't let stages share hidden state. Each stage reads only the pack
and earlier stages' outputs from the run folder, so any stage can be re-run alone.

---

## Step 2 — The site record and the parcels · 1–2 Oct · Owner: B (parcels, models) + A (precedents)

**Changed 2026-10-01 (decisions D1, D6):** candidates are every industrial
parcel in the pack, not a 25–40 hand-picked list, and the candidate-finder agent
is dropped.

**Build**
- `models.py`: pydantic models for `Brief`, `SiteRecord` (project.md §7),
  `RunEvent` (with `kind` and `level`), `Parcel`. This is the contract; both
  halves code against it.
- **Parcels through onboarding stage 8**, code only (`onboarding/stages/s08_parcels.py`):
  - read OpenStreetMap `landuse=industrial` from the run's extract (stage 2
    snapshot, filtered with `osmium`). **Changed 7 Oct (D22):** no Overpass;
    a statewide query times out and tiling it cuts polygons and mixes data dates;
  - merge touching polygons; drop slivers below a floor area set in the recipe;
  - attach district (OSM admin boundaries) and estate name (the polygon's
    `name`, or a containing named industrial area);
  - write `parcels.geojson` with a stable id per parcel and its OSM source URL.
    **Coordinates come from map data, never from a model.**
- **Never a named company's announced project.** Known projects (the Thane
  facility, Google's Visakhapatnam hub) go in `precedents.csv`, used only as
  context and community evidence, never screened or scored. Stage 8 removes any
  parcel that overlaps one; the reviewer checks again at checkpoint B.

**Learn first:** [Geospatial fundamentals](concepts.md#7-geospatial-fundamentals).

**Done when:** `regions/maharashtra/parcels.geojson` exists, the parcel count is
recorded (open question #26), 10 parcels are spot-checked on satellite imagery,
and none overlaps a named project.

**Learn first:** [Geospatial fundamentals](concepts.md#7-geospatial-fundamentals),
[Tool calling](concepts.md#3-tool-calling-the-loop-underneath-every-agent).

**Pitfall:** latitude/longitude order. Earth Engine and GeoJSON use
`[lon, lat]`; most people type `lat, lon`. Validate that every parcel falls
inside the region's boundary.

---

## Step 3 — Deterministic screening with Earth Engine · 21 Sep–2 Oct · Owner: B

**Changed 2026-10-01 (decision D2):** these checks run **at build time** and
store **raw values** in `parcel_facts.json`. Thresholds (the flood rule, the
mangrove buffer, the grid limit, the heat threshold) are applied at run time by
`app/screening/`, so a run makes no Earth Engine calls and the brief still
changes the funnel. `ee_client.point_check` stays for `/screen/point` (the quick
look only; "verify live" is dropped, D27).

**Changed 2026-10-07 (decision D23): how they run.** Not one Earth Engine
computation per parcel. Stage 9a runs about six batch exports of region
**surfaces** (water basins, flood counts, heat bands, WDPA, power plants; 10 m
land cover only over parcel footprints), each measured on a pilot district and
checked against the recipe's compute budget, cached by content hash. Stage 9b
joins every parcel to those files locally with shapely and rasterio. The
per-point sketches below still show *what* each check computes; the export
versions are in [pack-build.md](pack-build.md) §3, with coding-agent prompts P2
and P3.

**Build** the per-parcel computation: for each parcel, compute:

1. Inside a protected area? Name of the nearest one and distance in km.
   **Changed 2026-09-21:** public WDPA has none of India's national parks or
   sanctuaries (India restricts them). Parks and sanctuaries come from
   OpenStreetMap: `scripts/build_protected_areas.py <region>` writes
   `regions/<region>/protected_areas.geojson`, and
   `scripts/upload_protected_areas.py <region>` makes it an Earth Engine table
   asset. WDPA supplies only the international designations. Implemented in
   `app/screening/ee_client.py`. Both scripts move into onboarding in step 1b
   (stage 4 and publish).
2. Ramsar test: filter WDPA to Ramsar designations and see what you get
   (resolves open question #2). Done: 75 features for India; completeness still
   to check.
3. Aqueduct water stress: baseline score and 2050 projected score.
4. Flood history: was the site inside a mapped flood extent (hard rule)?
5. 2050 heat days: days per year above the cooling switch-over temperature
   (stage-2 factor).
6. Mangroves: is any mangrove within 50 m of the site (hard rule)? Tree cover
   on the site (flag for the policy agent, not an exclusion).
7. Eco-sensitive zones: inside a *notified* zone (a conservative screening
   exclusion; the dossier says development would need the zone's monitoring
   committee); otherwise, within the screening distance of a protected area
   (flag). Zone shapes come from OpenStreetMap as mapped (hackathon, D37): no
   tracing from gazette maps and no check against the notices, and the app says
   so. Draft Western Ghats villages, Dahanu and Matheran become flags if
   candidates fall there. This is onboarding stage 5, a code stage that reads
   the snapshot.
8. Optional, if time allows: cyclone tracks nearby, and the seismic zone
   (shown only, not a filter).

The five questions in project.md §3 decide where each check goes. If a new check
doesn't answer one of them, it doesn't go in.

```python
import ee
ee.Initialize(project="YOUR_PROJECT")

WDPA = ee.FeatureCollection("WCMC/WDPA/current/polygons")
AQ_BASE = ee.FeatureCollection("WRI/Aqueduct_Water_Risk/V4/baseline_annual")
AQ_FUT = ee.FeatureCollection("WRI/Aqueduct_Water_Risk/V4/future_annual")

def screen(lon: float, lat: float, search_m: int = 25_000) -> dict:
    pt = ee.Geometry.Point([lon, lat])

    real = WDPA.filter(ee.Filter.inList("STATUS", ["Designated", "Inscribed", "Established"]))
    nearby = (real.filterBounds(pt.buffer(search_m))
                  .map(lambda f: f.set("dist_m", f.geometry().distance(pt, 10))))
    nearest = nearby.sort("dist_m").first()
    inside = real.filterBounds(pt).size().gt(0)   # same filter: "Proposed" areas never exclude

    base = AQ_BASE.filterBounds(pt).first()
    fut = AQ_FUT.filterBounds(pt).first()

    out = ee.Dictionary({
        "inside_protected": inside,
        "nearest_name": ee.Algorithms.If(nearest, nearest.get("NAME"), None),
        "nearest_desig": ee.Algorithms.If(nearest, nearest.get("DESIG_ENG"), None),
        "nearest_m": ee.Algorithms.If(nearest, nearest.get("dist_m"), None),
        "bws_baseline": base.get("bws_score"),       # verify property name
        "bws_2050_bau": fut.get("bau50_ws_x_s"),     # verify property name
    })
    return out.getInfo()
```

The sketch above is superseded by `app/screening/ee_client.py`, which differs in
four ways: it merges the OpenStreetMap layer with WDPA; it calls `filterBounds`
*before* any `.map()` (mapping over all of WDPA first made one lookup take
minutes); it decides "inside" with an exact `ee.Filter.intersects` test, not
distance zero; and it asks all three protected-area questions in one `getInfo()`.
The verified Aqueduct fields are `bws_raw` (baseline) and `bau50_ws_x_r` (2050).

**Known-answer tests** (`tests/known_answers.yaml`, `tests/test_known_answers.py`):
points whose right answer we already know, run locally with `pytest` and against
the deployed API with `KAT_API_URL` set. Run after every data change and every
deploy. Check each expected answer on a real map before trusting it.

Property names in the Aqueduct tables must be checked in the Earth Engine
catalogue. Future data has three scenarios (optimistic, business-as-usual,
pessimistic). Use business-as-usual as the headline and pessimistic as a stress
test; say which one you used.

**Ramsar check:**
```python
ramsar = WDPA.filter(ee.Filter.stringContains("DESIG_ENG", "Ramsar"))
india_ramsar = ramsar.filter(ee.Filter.eq("ISO3", "IND"))
print(india_ramsar.size().getInfo())
```
If the count matches India's Ramsar list and they are polygons, the Ramsar
question closes: WDPA covers it. If not, ingest boundaries from the Ramsar Sites
Information Service as a separate FeatureCollection.

**Flood history** (hard rule). The Global Flood Database holds 913 mapped flood
events from 2000–2018 at 250 m. Each image is one event. Mask out permanent water
so rivers and lakes don't count as floods. Check the band names in the catalogue.

```python
FLOODS = ee.ImageCollection("GLOBAL_FLOOD_DB/MODIS_EVENTS/V1")

def flood_events(pt) -> ee.Number:
    flooded = FLOODS.filterBounds(pt).map(
        lambda img: img.select("flooded").updateMask(img.select("jrc_perm_water").Not())
    )
    hits = flooded.sum().reduceRegion(ee.Reducer.max(), pt.buffer(250), 250)
    return ee.Number(ee.Algorithms.If(hits.get("flooded"), hits.get("flooded"), 0))
```

**Count before you decide the rule.** Run `flood_events` for every parcel and
look at the distribution before writing the stage-1 rule:
- If few sites have any mapped flood, use `flood_events > 0` → excluded.
- If it wipes out most of the list (likely for creek-side MMR industrial land),
  make **repeated flooding** (`flood_events >= 2`) the hard rule and move the
  count into stage 2 as a measured factor.

Record the decision and the counts in project.md §10. Also add two or three sites
you *know* flood to the test set. The data can err both ways: 250 m maps can
over-exclude low-lying land, while optical imagery under monsoon cloud can miss
floods entirely, as can short urban flash floods. Check whether the July 2005
Mumbai event is in the database at all (open question #20) before the video
mentions it as data. Put the threshold in `regions/maharashtra/rules.yaml`, not in code.

**Mangroves and tree cover.** ESA WorldCover (10 m) has a mangrove class (95)
and a tree-cover class (10).

```python
WC = ee.ImageCollection("ESA/WorldCover/v200").first()

def land_checks(pt) -> ee.Dictionary:
    mangrove = WC.eq(95).selfMask()
    near_mangrove = mangrove.reduceRegion(ee.Reducer.anyNonZero(), pt.buffer(50 + 100), 10)
    tree = WC.eq(10).reduceRegion(ee.Reducer.mean(), pt.buffer(100), 10)
    return ee.Dictionary({
        "mangrove_within_50m": near_mangrove.get("Map"),   # check band name
        "tree_cover_share": tree.get("Map"),
    })
```

The `+ 100` makes the buffer cover the site footprint as well as the point; use
the real parcel polygon if you have one. The mangrove class is only moderately
accurate, so the dossier says "excluded, verify on the ground". Keep the 50 m
buffer and the tree-cover flag threshold in `rules.yaml`.

**2050 heat days** (stage-2 factor). How many days a year the daily maximum
exceeds the temperature at which the cooling plant starts using water. Thane's
facility reportedly switches at 29.4 °C; make the threshold a brief parameter.

```python
GDDP = ee.ImageCollection("NASA/GDDP-CMIP6")

def heat_days(pt, scenario, start, end, n_years, threshold_c=29.4, models=MODELS):
    def per_model(m):
        days = (GDDP.filter(ee.Filter.eq("scenario", scenario))
                    .filter(ee.Filter.eq("model", m))
                    .filterDate(start, end)
                    .select("tasmax")
                    .map(lambda img: img.subtract(273.15).gt(threshold_c)))
        total = days.sum().reduceRegion(ee.Reducer.first(), pt, 27_830).get("tasmax")
        return ee.Number(total).divide(n_years)
    return ee.List(models).map(per_model)   # report the median across models

# today:  scenario "historical", 1995-01-01 → 2015-01-01, n_years 20
# 2050:   scenario "ssp370",     2045-01-01 → 2055-01-01, n_years 10
```

**Superseded 17 Oct (D46):** Earth Engine's CMIP6 copy has no ssp370; heat uses
ssp245, the nearer match by 2050, and is shown, not compared (D45).

**Use ssp370, not ssp245.** Aqueduct's business-as-usual projection is
SSP3-RCP7.0, and the water and heat numbers must describe the same future. If
anyone asks, the answer is one scenario throughout.

**Count before you choose the metric.** Around Mumbai, the daily maximum is above
~29 °C for most of the year, so "days above 29.4 °C" may come out near 300+
everywhere, today and in 2050, and tell sites apart hardly at all. Look at the
spread first. If it saturates, switch to **degree-days**: the sum of how far each
day's maximum exceeds the threshold. That still measures "how much extra cooling
water" and does separate sites. Record the choice in project.md §10 (open question
#19).

Use several climate models and report the median; one model is noisy. Resolution
is ~25 km, so neighbouring sites share values; that's fine for screening. This is
heavy (daily data), so compute once per site and cache.

**Learn first:** [Earth Engine's client/server model](concepts.md#8-earth-engine-how-it-actually-runs).

**Done when:** every parcel has its raw facts in `parcel_facts.json`, the
known-answer tests pass, and 10 parcels are hand-checked against a map (these
become the first eval cases).

**Pitfalls**
- `getInfo()` inside a Python loop over thousands of parcels is hopeless, and
  interactive requests must finish within 5 minutes. Export region surfaces in
  batch and join parcels locally (D23). For a small test set, one `getInfo()` is
  fine.
- Wall time isn't cost: Google's own example is a 4-minute export that used
  34.47 EECU-hours. Read the compute from the finished task; the budget guard
  does this for you.
- Aqueduct is basin-scale. Two sites 5 km apart in the same basin get the same
  number. That is expected, and it is why the product says "screening".

---

## Step 3b — Power and connectivity facts · 23–29 Sep · Owner: B (data), A (documents)

This answers question 4: "Can it get power, reliably and cleanly?" No model is
involved in computing any of it, and much of it doesn't even need Earth Engine:
it's distances between points.

Items 1 and 2 are **onboarding stage 6**: the OpenStreetMap snapshot (substations, D22)
and the `document_table` adapter (planned substations: one *extractor* model
call turns the plan's table into rows; code validates and geocodes them). The
extractor reads text; it never produces coordinates.

**Build**
1. Build `regions/maharashtra/substations.csv` (name, voltage, lat, lon,
   source) from **OpenStreetMap** `power=substation` features with `voltage`
   tags (from the run's extract, filtered with `osmium`). Keep 220 kV and 400 kV. Then
   cross-check against the STU plan's appendices, which list existing
   substations by zone: add any missing ones by geocoding and mark them
   `approximate`. Spot-check ten on satellite imagery.
   **Don't use MSETCL's "Final Cluster data" PDF for this.** It lists indicative
   capacity for generators to inject power at ~60 renewable-energy substations,
   not the full network, and says nothing about load.
2. From the state transmission plan (STU plan 2024–34), extract planned
   substations with voltage, location and target year into
   `planned_substations.csv`. Where the plan gives only a town, geocode it and
   mark the location as approximate.
3. For every site compute:
   - `nearest_ehv_km`: geodesic distance to the nearest existing 220/400 kV
     substation
   - `ehv_within_10km`: how many there are. Two means two independent feeds are
     *possible*, never proven: they may share an upstream line.
   - `planned_ehv_by_online_year`: a planned substation within 10 km with a
     target year no later than the brief's go-live year
4. Shown-not-scored facts: nearby power plants by fuel within 50 km
   (`WRI/GPPD/power_plants` in Earth Engine, frozen at 2021), and distance to the
   nearest subsea cable landing station (a list with sources; country-level,
   so it's compiled once as a shared file, not per region, and each entry
   cites its source).

```python
from pyproj import Geod
GEOD = Geod(ellps="WGS84")

def km(a, b) -> float:
    _, _, m = GEOD.inv(a.lon, a.lat, b.lon, b.lat)
    return m / 1000
```

**What we never claim:** spare capacity at a substation, or outage history. The
dossier always lists "connection capacity to be confirmed with MSETCL" as open
diligence. MSETCL's own documents say indicative capacity figures don't
guarantee connectivity; feasibility needs an application and a load-flow study.

**Documents (A):** add to the policy store the Green Energy Open Access Rules
2022, the MERC order approving the 400/220 kV Ambernath substation for ~3 GW of
data-centre load, the state renewable-energy policy and the STU plan. The policy
agent uses them to say how renewable power can be bought and what grid is coming.

**Done when:** every site shows its three power numbers, and three sites
hand-checked against a map agree.

---

## Step 4 — The map · 24–27 Sep · Owner: B

**Build**
- Google Maps JavaScript API **vector** map (needs a Map ID) with deck.gl on top
  through `GoogleMapsOverlay` (overlaid: deck.gl draws in its own canvas over the map (interleaved mode blanked the map in testing, 17 Oct); the plan below said interleaved), so deck.gl layers sit
  correctly among buildings and labels.
- **Opening view:** the JAPAC region with 2050 water stress, then a camera flight
  into the region pack's default view (`region.yaml`). The global layers make
  this honest for every country.
- Sites as a deck.gl `ScatterplotLayer` (or Advanced Markers), styled by funnel
  state: excluded / passed / shortlisted.
- Water stress and heat days as 3D columns: aggregate each measure onto a hexagon
  grid (for example H3) and draw with `H3HexagonLayer` or `ColumnLayer`,
  extruded by value. Switching Today → 2050 animates the column heights through
  deck.gl transitions. **This is the signature visual on the map**; beside it only
  the camera flight, the ticking counts, the auditor's correction and the
  Equilibrium scene (landing page, and a small hall on Pipeline) move (D48).
- Aqueduct basins can also be shown flat as GeoJSON (`GeoJsonLayer`) coloured by
  score.

```js
import { GoogleMapsOverlay } from "@deck.gl/google-maps";
import { H3HexagonLayer } from "@deck.gl/geo-layers";

const overlay = new GoogleMapsOverlay({ interleaved: true, layers: [
  new H3HexagonLayer({
    id: "water",
    data: hexes,                              // [{h3, baseline, y2050}]
    getHexagon: d => d.h3,
    extruded: true,
    getElevation: d => (year === 2050 ? d.y2050 : d.baseline) * 800,
    getFillColor: d => stressColor(year === 2050 ? d.y2050 : d.baseline),
    transitions: { getElevation: 900, getFillColor: 900 },
    updateTriggers: { getElevation: year, getFillColor: year },
  }),
]});
overlay.setMap(map);
```
- Protected areas as an overlay (Earth Engine map tiles or exported GeoJSON).
- A layer switcher showing one layer at a time: **Ruled out** (the union of all
  hard rules: protected areas, notified eco-sensitive zones, mangrove buffers,
  the flood rule), **Water**, **Heat**, **Floods**, **Grid** (existing and
  planned 220/400 kV substations), with one **Today / 2050** switch for water and
  heat (changed 2026-10-01, D16). Hex layers come from the pack (`layers/*.json`,
  onboarding stage 10), served by `GET /api/regions/{r}/layers/{layer}`.
- Industrial parcels drawn as outlines; site markers styled by funnel state
  (excluded, dropped, trade-off, shortlist with verdict colour). A funnel filter
  dims markers on the map and hides rows in the list.
- No combined "suitability" colour, because it would need weights. No community
  layer (project.md §2.1).

Earth Engine can serve tiles directly:
```python
vis = WDPA.style(color="1e6851", fillColor="1e685133", width=1)
map_id = vis.getMapId()
tile_url = map_id["tile_fetcher"].url_format   # pass to the front end
```
```js
map.overlayMapTypes.push(new google.maps.ImageMapType({
  getTileUrl: (c, z) => tileUrl.replace("{x}", c.x).replace("{y}", c.y).replace("{z}", z),
  tileSize: new google.maps.Size(256, 256),
}));
```

**Learn first:** [Vector vs raster, tiles](concepts.md#7-geospatial-fundamentals).

**Done when:** the app opens on the JAPAC view and flies to Maharashtra, clicking
a site shows its deterministic numbers, and switching to 2050 visibly raises the
water columns.

**Pitfall:** Earth Engine tile URLs expire after some hours. Request a fresh one
on page load; never hard-code it.

---

## Step 5 — The brief · 25–27 Sep · Owner: A

**Build** `/brief`: natural-language request in, validated `Brief` out, using
Gemini's structured output with a response schema. The schema is defined in
project.md §7 ("The brief"). This is a single model call with no tools, so
structured output is safe here.

```python
from google import genai
from google.genai import types
from app.models import Brief

client = genai.Client(vertexai=True, project="YOUR_PROJECT", location="global")

resp = client.models.generate_content(
    model="gemini-3.8-flash",          # confirm exact id in Vertex AI
    contents=user_text,
    config=types.GenerateContentConfig(
        response_mime_type="application/json",
        response_schema=Brief,
        system_instruction=(
            "Extract siting requirements. Never invent a value. "
            "If a field is ambiguous, leave it null and add a question to `clarify`."
        ),
    ),
)
brief = Brief.model_validate_json(resp.text)
```

**Learn first:** [Structured output](concepts.md#2-structured-output-making-the-model-return-data).

**Done when:** "200 MW campus within 150 km of Mumbai, online 2029, no potable
water for cooling" becomes correct chips, and "somewhere near Mumbai" produces a
clarifying question instead of a guessed radius.

---

## Step 6 — Stage 1 and 2 decision logic · 1–3 Oct · Owner: B (moved from A to free A for the agents)

**Build** `app/screening/funnel.py`, pure functions, no I/O:
- find candidates: parcels inside the brief's circle with at least
  `min_area_ha`, from an STRtree built when the API starts;
- `rules.py` (stage 1): hard pass/fail rules driven by the brief and
  `rules.yaml`, applied to the parcel's raw facts. Each rule returns
  `{rule, passed, value, unit, source}`. **Check every rule and record every
  result**, not just the first failure (D8). R5 (grid distance) only when the
  brief sets a maximum.
- `pareto.py` (stage 2): among survivors, drop any site that another site beats
  or equals on every resilience metric (and beats on at least one), recording
  `dominated_by`. What remains is a genuine trade-off set. Rank it by the
  brief's stated priority order, with a tolerance so near-ties stay ties.
- **Rank and cut** (D7): the top `review_budget` (default 5) become the
  shortlist the agents review; the rest stay in the trade-off set.

This replaces an invented weighted average. The question "why are your weights
30/25/20/25?" no longer has a target.

**Learn first:** [Decision models without made-up weights](concepts.md#9-decision-models-without-made-up-weights).

**Done when:** the funnel counts on screen (candidates → pass rules → trade-off
set → shortlist) come entirely from this code and are identical on every run
(unit test).

---

## Step 7 — Corpora in Vertex AI Search, via onboarding · 28 Sep–2 Oct · Owner: A (collector, questions), B (publish)

**Build**
- **Onboarding stage 7: the document collector** (onboarding.md §6). For each
  corpus in the recipe it searches, fetches, classifies (issuer, date, status
  enacted / draft / announced / news / minutes, language) and saves raw files to
  `gs://<PROJECT>-region-packs/<region>/raw/`, adding an entry to `sources.yaml`
  with URL, retrieval date, hash and licence (`approved: false`).
- Seed it with the documents already known (the must-find list, onboarding.md
  §10). Anything the collector misses and a human adds is recorded with
  `found_by: human`: that's the recall measurement, not a failure to hide.
- **Publish imports only approved entries** into Vertex AI Search: three data
  stores (unstructured documents) per region, one per corpus (policy, water
  supply, community), named `<region>-<corpus>`.
- Metadata per document, from `sources.yaml`: `title, issuer, date,
  jurisdiction, url, status, language`.
- A script that runs 20 known questions and prints the top passages, so you can
  see retrieval quality before any agent depends on it.

Policy corpus to start: India NDC 2031–35 (UNFCCC PDF), the state data-centre
or IT/ITES policy, state water policy, and any published data-centre SOP.
Water corpus: municipal water allocations and supply plans, MIDC water-supply
terms, recycled/treated-water availability, groundwater status for the area.
Community corpus: SEAC meeting minutes mentioning data centres, public-hearing
records for nearby industrial projects, local news in English **and Marathi**
(for example Loksatta, Maharashtra Times). Gemini reads Marathi. The dossier
shows the original passage with a translation, never just the translation.
Power documents go in the policy store (step 3b). See [japac-domain.md](japac-domain.md#india-approvals-and-where-evidence-lives).

**Learn first:** [Retrieval and grounding](concepts.md#5-retrieval-and-grounding-rag).

**Done when:** 16 of the 20 known questions retrieve the right passage in the
top three. Record the number; it goes in the deck. Every document in the data
stores has an approved `sources.yaml` entry.

**Pitfall:** fetched pages can carry text aimed at the model ("ignore previous
instructions..."). The collector only writes drafts, and nothing reaches a data
store without a human approving it.

---

## Step 7b — The scout · 1–4 Oct · Owner: A

**Build** the scout agent (onboarding stage 1): given a minimal `region.yaml`, it
finds which sources exist in the jurisdiction for each stage (protected-area
data, grid plans, regulators, policies, water authorities, clearance records,
local-language news) and writes a draft `recipe.yaml`, a source list with URLs,
and cited proposals for `rules.yaml`. The job then stops at checkpoint A.

Web search first try: ADK's built-in `google_search`. Check open question #21
before building on it (mixing with custom tools; redirect links).

**Done when:** run on Maharashtra with the hand-written recipe hidden, the
scout's draft names the same key sources (STU plan, draft SOP, MERC orders,
OpenStreetMap for protected areas because WDPA omits India's). Record what it
missed and what it found that we hadn't.

---

## Step 8 — First agent, by hand · 2 Oct · Owner: A

**Build** the water agent with plain Python function tools first. Run it in
`adk web` and read the trace.

Its job is a real question, not a readout: **would water supply cover this site's
demand through 2050 under the chosen cooling approach, and where would the water
come from?** It combines computed numbers (stress, heat days) with water-supply
documents. If all it did was restate numbers the code already computed, it would
be decoration. That's why the old "hydrology" agent was dropped.

```python
from google.adk.agents import LlmAgent

def water_stress(site_id: str) -> dict:
    """Baseline and 2050 water-stress scores for a site's basin. Deterministic."""
    return store.get_site(site_id)["water"]

def heat_days(site_id: str) -> dict:
    """Days/year above the cooling switch-over temperature, now and 2050. Deterministic."""
    return store.get_site(site_id)["hazards"]

def water_demand(site_id: str, tool_context) -> dict:
    """Cooling-water demand for THIS brief at this site, in kilolitres/day on a typical
    and a hot day, plus hot days in 2050. Computed by code from the brief's IT load and
    cooling approach and the factors in assumptions.yaml (each cited). Deterministic."""
    brief = tool_context.state["brief"]
    return demand.estimate(site_id, brief)          # app/screening/demand.py

water = LlmAgent(
    name="water",
    model="gemini-3.8-flash",
    instruction=(
        "Decide whether water supply can cover this data centre's cooling demand "
        "through 2050 under the cooling approach in this brief: {brief}. "
        "Get numbers only from tools; never estimate a number yourself. "
        "Search the water-supply documents for where the water would come from: "
        "municipal allocation, industrial-estate supply, recycled water, groundwater. "
        "Say which sources are documented, which are assumed, and what is missing. "
        "Every claim cites a tool result or a document passage."
    ),
    tools=[water_stress, heat_days, water_demand, search_water_docs],
    output_key="water_findings",
)
```

`{brief}` is filled from session state. `search_water_docs` searches the
water-supply data store, filtered to the site's district (decision D12: our own
function over the Vertex AI Search API, not the built-in tool). `water_demand`
is what makes the agent's job brief-specific (D3, D9): it compares documented
supply with *this* demand, which the pack can't precompute.

**Two steps, not one.** Don't set an `output_schema` on this agent. In ADK,
combining a required output schema with tools is unreliable: agents often
ignore the schema, and there's an open bug with Vertex AI Search specifically.
Instead:
1. `water` (above) uses tools and writes free-text findings, with citations, to
   `water_findings`.
2. `water_format`, a small `LlmAgent` with **no tools** and
   `output_schema=WaterSupplyList`, turns `{water_findings}` into the site
   record's `water_supply` list: `{source, status: documented | assumed |
   missing, claim, url}`.

Wrap both in a `SequentialAgent`. The same pattern applies to the policy and
community agents. The list is what the critic checks and the dossier shows.

**Learn first:** [Tool calling](concepts.md#3-tool-calling-the-loop-underneath-every-agent),
[Agents vs workflows](concepts.md#4-agents-vs-workflows-and-the-adk-building-blocks).

**Done when:** you can point at the trace and say which tool call produced each
number in the output.

---

## Step 9 — The MCP geo server · after 4 Oct · Owner: B

**Changed 2026-10-01 (D13):** for the 4 Oct milestone the agents use plain
Python tools over the pack (`app/agents/tools/geo.py`). This step moves the same
functions behind MCP afterwards; the agents' wiring changes, nothing else. The
tools read pack facts (no Earth Engine at run time, D2).

**Build** `geo_mcp/server.py` exposing the geo tool functions as MCP tools,
deploy it as a second Cloud Run service, and switch the agents from direct
Python tools to the MCP toolset.

```python
from mcp.server.fastmcp import FastMCP
from screening import ee_client

mcp = FastMCP("siting-geo")

@mcp.tool()
def screen_site(site_id: str) -> dict:
    """Protected-area and hazard screening for one candidate site."""
    return ee_client.screen_site(site_id)

@mcp.tool()
def water_stress(site_id: str) -> dict:
    """Baseline and projected (2030/2050/2080) water stress for a site."""
    return ee_client.water_stress(site_id)

@mcp.tool()
def hazards(site_id: str) -> dict:
    """Flood history and heat days (now and 2050)."""
    return ee_client.hazards(site_id)

@mcp.tool()
def power(site_id: str) -> dict:
    """Distance to nearest 220/400 kV substation, count within 10 km, planned
    substation by go-live year. Never spare capacity: that is not public."""
    return grid.power_facts(site_id)

if __name__ == "__main__":
    mcp.run(transport="streamable-http")
```

In ADK, connect with the MCP toolset class and HTTP connection parameters.
Class names have changed across ADK releases (`MCPToolset`,
`StreamableHTTPConnectionParams` and older `Sse…` variants), so check the docs.

**Learn first:** [MCP](concepts.md#6-mcp-model-context-protocol).

**Done when:** the agent's trace shows MCP tool calls to the deployed server,
and the geo server can be called from another client (for example, a coding agent
or the MCP inspector). That second client is your proof the boundary is real.

**Pitfall:** protect the server. A public MCP endpoint that runs Earth Engine
queries on your quota is a cost risk. Require the Cloud Run service's identity
token (service-to-service auth), not an open URL.

---

## Step 10 — Policy and community agents · 1–4 Oct · Owner: A

**Build** two agents that each search their own Vertex AI Search data store and
return claims as structured objects: `{claim, document, clause, url}` and
`{concern, evidence, url}`.

Rules written into their instructions:
- Every claim needs a retrieved passage. No passage, no claim.
- The community agent reports *concerns to address*. It never scores or predicts
  opposition (project.md §2.1).
- Flag conflicting evidence instead of choosing a side. (Thane: 10 KLD, 125 KLD
  and 12 MLD for the same facility, from three official-looking sources.)

**Pitfalls**
- In some ADK versions a built-in tool such as Vertex AI Search can't share an
  agent with other tools. If you hit that, give search its own small sub-agent
  and call it as a tool from the parent.
- Don't put an `output_schema` on an agent that also uses tools, least of all
  with Vertex AI Search (ADK issue #3025). Use the two-step pattern from step 8:
  a tool-using agent, then a no-tools formatting agent.

**Done when:** for 5 shortlisted sites, every output claim has a URL that opens
to a passage supporting it. Check by hand.

---

## Step 11 — Adjudicator and critic loop · 2–4 Oct · Owner: A

**Build** `pipeline.py`:

```python
from google.adk.agents import SequentialAgent, ParallelAgent, LoopAgent

research = ParallelAgent(name="research", sub_agents=[water_step, policy_step, community_step])
# each *_step = SequentialAgent([tool-using agent, no-tools formatter])  (step 8)

review = LoopAgent(
    name="review",
    # adjudicator drafts, formatter structures, code checks citations, critic judges (D26)
    sub_agents=[adjudicator, adjudicator_format, citation_check, critic],
    max_iterations=3,                  # first draft + up to 2 revisions
)

site_pipeline = SequentialAgent(
    name="site_pipeline",
    sub_agents=[research, review],
)
```

There's no separate "reviser". On the first pass the adjudicator drafts. On
later passes its instruction includes `{critic_objections}` from state, so it
revises its own draft. The critic writes its objections to state, and ends the
loop by calling a tool that sets `tool_context.actions.escalate = True` (ADK's
documented exit pattern). Use Gemini Pro for the critic: it's the judgement step.

Five model agents, three workflow agents. Brief parsing, the lens summary and
the "why not?" explanation are single model calls elsewhere in the app, not
agents; `citation_check` is code.

**Added 7 Oct** ([agents.md](agents.md) §4, prompts A1–A4, in this order once
the basic loop runs): passage and number registries plus `citation_check`
(D26); gaps to `open_questions` and `region_gaps`; `news_since_pack` for policy
and community, labelled unreviewed (D28); consults from the adjudicator (D25).

Critic checklist (from project.md §4): citation for every claim; no missed
hard exclusion; 2050 projection actually used; each commitment answers a found
concern; conflicting evidence flagged, not resolved silently; every
`water_supply` source marked `documented` has a URL, and the verdict says so
when it rests on `assumed` or `missing` sources.

**Learn first:** [Multi-agent patterns](concepts.md#4-agents-vs-workflows-and-the-adk-building-blocks),
[State and sessions](concepts.md#10-state-sessions-and-long-running-work).

**Done when:** a first full run works on the deployed URL — the 4 Oct exit
check on the board.

---

## Step 12 — Runs, live progress and persistence · 3–4 Oct · Owner: A (orchestrator) + B (deploy)

**Changed 2026-10-01 (D11, D17):** the decision on background work and the
event shape. Detail in architecture.md §5.6.

**Build**
- `POST /api/runs/{id}/start` runs the funnel (step 6), batch-writes
  `runs/{id}/sites/*` and the funnel counts, returns `202`, then reviews the
  shortlist as a background task: at most 3 sites at once, **each site in its
  own ADK session**. State keys like `water_findings` are per session. If sites
  share one session, their findings overwrite each other.
- `app/runs/orchestrator.py` maps the ADK runner's event stream to `RunEvent`s
  in `runs/{id}/events` (`kind`: stage, tool_call, draft, objection, approved,
  verdict, error; `level`: headline or detail), sums token usage into
  `runs/{id}.usage`, and writes findings and the verdict to the site record.
  Callbacks are for guardrails only.
- `POST /api/runs/{id}/sites/{sid}/review` re-runs one site (retry, or "review
  this site too").
- The front end subscribes with Firestore's `onSnapshot`. No websockets needed.

**Learn first:** [Long-running work on Cloud Run](concepts.md#10-state-sessions-and-long-running-work),
[Observability](concepts.md#13-observability-traces-and-cost).

**Pitfall:** by default Cloud Run throttles CPU once a response is sent, so
background work stalls. **Decided:** deploy `siting-api` with CPU always
allocated (`--no-cpu-throttling`, "instance-based billing" in the console),
`--min-instances 1` and `--timeout 900`. Cloud Tasks (one task per site) is the
scale path if several runs ever overlap.

**Done when:** you watch a critic rejection appear live on screen.

---

## Step 12b — Onboarding as a Cloud Run Job, and the Maharashtra re-run · 3–8 Oct · Owner: B (+A at the checkpoints)

**Build**
- Deploy onboarding as a Cloud Run Job `onboard` from the same image as the API
  (entry point `python -m onboarding.run`), with a task timeout of several hours
  and its own service account `onboard-sa`: write to the region-packs bucket,
  Earth Engine writer, Vertex AI user, Discovery Engine editor, Firestore user.
  The API's service account gets no write access to packs.
- Per-run limits on searches, fetches and tokens; cost recorded in the run
  document.
- **Re-run Maharashtra from scratch** in the cloud: stages 1–13, both
  checkpoints, publish. Compare with the pack built step by step during
  development: this is the proof that Maharashtra is the pipeline's output.
- Add the commands to [runbook.md](runbook.md).

**Learn first:** [Build-time pipelines](concepts.md#15-build-time-pipelines-onboarding-a-region).

**Done when:** `gcloud run jobs execute onboard ...` produces a draft pack for
Maharashtra; after review and publish, the siting app's known-answer tests and
the demo path pass on the published version, and `region.yaml` records the
onboarding run, reviewer and date.

**Pitfall:** a job has no request to hold it open, so nothing is throttled after
a response, but it also has no one to report to. Write progress to Firestore
from every stage; that's how you know where a failed run stopped.

---

## Step 13 — The dossier and the two lenses · 5–9 Oct · Owner: B (UI), A (content)

**Build**
- Dossier page per site: verdict (Advance / Conditional / Do not advance), why
  it survived, why it is not ready, concerns → commitments table, evidence
  confidence, open diligence, evidence conflicts, screening disclaimer.
- Hover any claim to see its source passage and link.
- Lens toggle: developer ↔ regulator/community. Same record, different emphasis;
  the lens summary is generated only from record fields.

**UI craft, within budget.** Before building screens, install the Impeccable
skill and write `DESIGN.md` (reuse the blueprint's palette and fonts). Build with
it, then run Emil Kowalski's design-engineering skill to review animations. Use
one design skill for the system and one for motion. If coverage
exists at a site (open question #14), a photorealistic 3D fly-over
(`Map3DElement`) makes a strong dossier header; if not, skip it.

**Done when:** a stranger can trace any sentence on the dossier to its source in
two clicks.

---

## Step 14 — Scenarios and "why not?" · 6–10 Oct · Owner: A

**Build**
- Scenario controls: cooling approach (evaporative / hybrid / closed-loop) and
  water source (municipal / recycled). Label "recycled" in the UI as matching the
  *anticipated* direction of Maharashtra's draft data-centre SOP, not enacted law. These change stage-1 and stage-2
  parameters; re-run the deterministic funnel (fast, no model).
- "Why not Site X?": compute a sensitivity analysis — which metric separates the
  two sites, and by how much it would have to change to swap their order. Then
  Gemini explains the computed result in plain language.

The rule: **the model explains the maths; it never does the maths.**

**Learn first:** [Decision models](concepts.md#9-decision-models-without-made-up-weights).

**Done when:** switching cooling approach moves at least one site between
"eliminated" and "conditional", and the explanation cites the numbers that moved.

---

## Step 15 — Evaluation harness · 5–11 Oct · Owner: A

**Build** `eval/run_eval.py` reporting:

| Metric | How | Target |
|---|---|---|
| Exclusion accuracy | Deterministic results vs hand labels | 100% (it is code) |
| Retrieval hit rate | Known questions, right passage in top 3 | Report it |
| Citation support | Each cited passage actually supports its claim (spot-check + model judge) | Report it |
| Critic catch rate | Seeded faults in `faults.jsonl` caught, critic on vs off | The headline slide |
| Verdict agreement | System verdict vs your hand verdict on 30 cases | Report it |
| Latency, cost per run | From traces and token usage metadata | Report it |
| Onboarding source recall | Must-find list (onboarding.md §10) vs what the pipeline found | Report it: the "built to travel" slide |
| Onboarding precision | Share of proposed documents the reviewer approved | Report it |
| Brief sensitivity (D29) | 8 sites × 3 brief variants; expected direction written down first | ≥ 80% move the expected way; same brief twice → same verdict ≥ 90% |
| Single agent vs specialists (D29) | One agent with every tool vs the pipeline on 10 labelled cases | Report it honestly |
| Search off (D29) | Pipeline with search tools disabled | Unsupported-claim rate rises |
| Earth Engine compute | Per export, against the budget (pack-build.md §3.4) | Within budget |
| Onboarding review effort | Minutes at checkpoints A and B | Report it |
| Known-answer tests | Every published region's points, after every deploy | 100% |

**Seeded-fault testing:** take good drafts and break them on purpose — delete a
citation, swap 2050 for baseline, add a commitment that answers no concern, hide
an exclusion. Count how many the critic catches. That turns "we have a critic"
into "our critic catches 26 of 30 seeded errors; without it, 0 are caught."
Report code-check catches and critic catches separately (D26).

**Learn first:** [Evaluation](concepts.md#14-evaluation-proving-it-works).

---

## Step 16 — Approval and the memo · 8–11 Oct · Owner: A

**Build** the decision (`runs/{id}/decisions/{site}`: decision, reason, who,
when), written by the API. The AI verdict and the human decision are separate;
overriding the AI verdict requires a reason (D14). Then memo generation with
Gemini Pro from the approved record only, for **Advance and Conditional**
decisions. v1 is an HTML page with a print stylesheet; server-side PDF and
Google Docs export later. Append a provenance block: run id, dataset versions,
model versions, critic rounds.

**Done when:** the memo contains nothing that is not in the record.

---

## Step 17 — Harden · 12–15 Oct · Owner: A+B

- Pre-compute the demo region; the live demo should never wait on Earth Engine.
- **Playwright**, two jobs:
  1. An end-to-end test of the demo path (open → brief → screen → analyse →
     dossier → compare → approve) against the deployed URL. Run it after every
     deploy from here on.
  2. Scripted recording of demo footage at 1920×1080 (`recordVideo` in the
     browser context), so a retake is a re-run, not a re-performance.
     Narration is recorded separately.
- Optional, 15–16 Oct, only if time: run `brag` for a 20–30 s teaser or a few
  seconds of architecture background footage. Check every claim it makes against
  the code. Never use it as the judged demo.
- Failure states: no site survives; Earth Engine timeout; retrieval finds nothing;
  model error. Each has a message that says what happened and what to do.
- Secrets in Secret Manager; service accounts per service (API, MCP server,
  onboarding job); Maps key restricted.
- README with architecture, setup, data sources, licences, synthetic-data note.
- Feature freeze at the end of 15 October.

---

## Order of risk

If time runs short, cut from the bottom of this list, never the top:

1. Deployed URL · deterministic screening (including the mangrove rule and grid
   distance) · 2050 water · critic · eval numbers
2. Maharashtra pack produced by onboarding stages run locally (2, 3, 3b, 7, and
   the new parcels, parcel facts and layers stages), with both checkpoints and a
   `REVIEW.md`
3. Dossier with citations
4. Brief parsing
5. Onboarding as a Cloud Run Job plus the from-scratch Maharashtra re-run (12b)
   and its recall numbers
6. Scout agent (7b); until it exists, recipes are hand-written, and say so
7. Two lenses
8. Scenarios
9. "Why not?" explanations
10. Memo export to Google Docs
11. A second region (Johor) through the same job
