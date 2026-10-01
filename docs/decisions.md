# Decisions log

> Decisions taken after the build plan was written, with the reason for each and
> what it changes. Newest first within each group. When code or another doc
> disagrees with this file, this file wins until someone updates it.
> **Last updated:** 2026-10-01 · Source: design review of the run-time screens
> (mockup canvas "Siting screens mockup") and the build/run discussion.

Read [architecture.md](architecture.md) for how these fit together, and
[stack-primer.md](stack-primer.md) if a term is new.

---

## A. Where the work happens (build time vs run time)

### D1 · Parcels live in the region pack; a run is a spatial query

- **What.** `candidates.csv` (25–40 hand-approved sites) is replaced by
  `parcels.geojson`: every industrial-zoned parcel in the region, built at
  onboarding time from OpenStreetMap (`landuse=industrial`) plus
  industrial-estate boundaries. At run time, "find candidates" means: parcels
  inside the brief's circle, with at least the brief's minimum area.
- **Why.** Calling Overpass at run time fails with 504s and timeouts, which would
  break the demo. Querying the whole state once, at build time, with retries and
  a cache, is reliable. Letting the user choose any pin also makes the product
  real: the 25–40 hand list only worked for one pre-chosen area.
- **Changes.** Onboarding stage 8 becomes code (no candidate-finder agent).
  `app/regions.py` loads parcels into a spatial index. Build plan step 2's
  "done when" changes (see D16).

### D2 · Zero Earth Engine calls at run time for a published region

- **What.** Onboarding computes the **raw** measured values for every parcel in
  one batched Earth Engine job (`parcel_facts.json`) and the map's hex layers
  (`layers/*.json`). Run time reads them. Thresholds (flood rule, mangrove
  buffer, grid distance limit, heat threshold choice) are applied **at run
  time**.
- **Why.** The live demo must never wait on Earth Engine (build plan step 17).
  Applying thresholds at run time keeps the brief and the scenario switches
  meaningful: change the cooling approach or the grid limit and the funnel
  changes, in under a second, with the same answer every time.
- **Exception.** `/screen/point` (live Earth Engine, already built) stays: it
  powers the "quick look" for a pin outside any pack (D5) and an optional
  "verify live" button on a dossier.

### D3 · The pack holds facts and reviewed documents; run-time agents do the judgement

This answers "if the pack has everything, aren't the run-time agents cosmetic?"

| Kind of work | Example | Who does it | When | Why then |
|---|---|---|---|---|
| **Facts** | Is the parcel inside a park? Water stress in 2050? Distance to a 220 kV substation? | Code (Earth Engine, geometry) | Build time, every parcel | Same answer every time; slow to compute; shared by every run |
| **Evidence gathering** | Which policies, water-supply terms and community records exist for this region? | Onboarding agents, then a human approves | Build time, once per region | Takes hours, touches untrusted web pages, needs review |
| **Judgement for this brief** | Can *this* site cool *200 MW, hybrid, no potable water* through 2050? What must the developer promise *here*? | Run-time agents + critic | Run time, per brief × site | Depends on the brief; cannot be precomputed |

The pack precomputes the **inputs**, never the **answers**. Every brief changes
the question: IT load and cooling change water demand, "no potable water"
removes the municipal source, the go-live year decides whether a planned
substation counts, and the priorities change the ranking. The number of
brief × site combinations is unbounded, so the judgement has to happen live.

To make that real and visible in code:
- a `water_demand` tool (code) computes demand from the brief, so the water
  agent compares documented supply against *this* demand;
- every search tool filters by the site's district and estate, so two sites get
  different evidence and different findings;
- the critic checks each draft live, and its objections appear in the Pipeline
  screen.

Analogy for the pitch: the pack is the library and the survey maps; the
run-time agents are the consultants who read them for your project, and the
critic is the partner who checks their work before you sign.

### D4 · Onboarding is automated, with two human checkpoints, and runs as one Cloud Run Job

- **What.** One job (`onboard`), one stage runner, stages run unattended
  between checkpoint A (approve the recipe) and checkpoint B (review the draft
  pack). Started from the CLI; an admin page that starts and continues runs is
  a later nice-to-have.
- **Not used:** Cloud Workflows, Composer/Airflow, Vertex AI Pipelines. A Python
  stage runner with Firestore status is enough for one or two regions; name
  Workflows as the scale path if asked.
- **Why not fully automatic.** The product's claim is that every published fact
  was seen by someone accountable, and fetched pages can carry prompt
  injection. Automation gathers and checks; a person approves.

### D5 · A pin outside every published pack never triggers onboarding

- **What.** The Brief screen checks the pin against published pack boundaries.
  - **Inside a pack:** normal run.
  - **Outside:** "No region pack here yet." Start is disabled. Two actions:
    1. **Request this region** → writes `region_requests/{id}`. An admin starts
       onboarding for it (D4).
    2. **Quick look (global data only)** → calls
       `/screen/point?scope=global` live for the pin: global protected areas
       (WDPA), water stress today and 2050, flood history, heat. No
       candidates, no rules from a pack, no agents. Labelled "screening grade,
       global layers only". Sign-in is required for this mode, because the
       existing bbox guard (which protects Earth Engine quota) doesn't apply.
  - **Circle crossing a pack boundary:** only parcels inside the pack are
    candidates; the screen says part of the area isn't covered.
- **Why.** Onboarding takes hours, costs money, fetches untrusted pages and
  needs two approvals. A user's click must not spend that or publish anything
  unreviewed. The request queue is also the honest "built to travel" story for
  the finale (show a Johor request).

### D6 · Onboarding has two agents: scout and document collector

- The candidate-finder agent is dropped: parcels come from code (D1).
- Named company projects still never become candidates. `precedents.csv` is
  filled by the document collector (from news and clearance records) and
  checked at checkpoint B; stage 8 removes any parcel that overlaps one.
- Update finals Q&A: "Region onboarding has two more agents (scout, document
  collector), counted separately."

---

## B. The run

### D7 · Shortlist = top N of the trade-off set, N set in the brief (default 5)

- Pareto dominance does not guarantee a small set, especially when water stress
  is basin-scale and many parcels tie. After Pareto, rank by the brief's
  priority order (near-ties within tolerance stay ties) and send the top N to AI
  review. Sites ranked below N can be sent later with "Review this site too".
- "Shortlist" means *what the AI reviews*, not *what passed the AI*. The AI gives
  a categorical verdict (Advance / Conditional / Do not advance).

### D8 · Every rule is checked; all failures are listed

A site excluded by R3 is still checked against R1–R5, so its dossier lists every
failure and the measured value for each. The first failing rule only decides the
list's grouping.

### D9 · Water demand is computed by code from cited assumptions

`regions/<r>/assumptions.yaml` holds water-use factors per cooling approach and
the heat thresholds, each with a source (mark **UNVERIFIED** until sourced). The
`water_demand` tool returns litres/day for a typical day and a hot day. The
model never estimates demand.

### D10 · Heat days are precomputed at a fixed set of thresholds

One per cooling option in the brief (for example 27, 29.4 and 32 °C), or
degree-days if days saturate (open question #19). The brief chip offers only
those values.

### D11 · AI review runs in the background on the API service

- `POST /runs/{id}/start` runs the deterministic funnel (under a second),
  writes the sites, returns `202`, then reviews the shortlisted sites as a
  background task, at most 3 sites at once, each in its own ADK session.
- Cloud Run settings: CPU always allocated (`--no-cpu-throttling`, shown as
  "instance-based billing" in the console), `--min-instances 1`,
  `--timeout 900`. Without this, CPU is throttled after the 202 and the review
  stalls.
- A stuck site can be re-run with `POST /runs/{id}/sites/{sid}/review`.
- Scale path, not needed now: one Cloud Tasks task per site.

### D12 · Search tools are our own function tools over Vertex AI Search

Not ADK's built-in Vertex AI Search tool. Our wrapper adds metadata filters
(region, corpus, district, status), returns passages with document ids for
citations, and avoids the known limits on mixing built-in tools with other
tools in one agent.

### D13 · Agents start with direct Python tools; MCP comes second

For the 4 Oct milestone, geo tools are plain Python functions over the pack.
Switching the same functions to the MCP geo server (build plan step 9) changes
the tool wiring, not the agents.

---

## C. Screens

### D14 · AI verdict and human decision are separate; the memo exists for Advance and Conditional

The decision is written by the API with who and when; overriding the AI verdict
requires a reason. The story ends on a conditional advance, so gating the memo
on Advance would block the ending. Memo v1 is an HTML page with a print
stylesheet (browser "Save as PDF"); server-side PDF and Google Docs export later.

### D15 · Radar only on Compare, measured factors only

Axes: water today, water 2050, heat 2050, grid distance, grid redundancy, each
relative to the trade-off set. Policy and community are never scored, so they
never appear on a chart. The dossier uses strip plots instead.

### D16 · Workspace filters dim map markers and hide list rows

Funnel filter: All candidates · Pass rules · Trade-off set · Shortlist. Excluded
sites stay visible (dimmed) on the map so the mangrove catch is always findable.
Map layers: Ruled out · Water · Heat · Floods · Grid, with one Today/2050
switch. Seismic zone and cable landing distance are dossier facts, not layers.
No community layer, no combined score colour.

### D17 · Pipeline screen: a story view by default, the trace on demand

Feedback on the mockup: too much at once. Events carry a `level`
(`headline` or `detail`). The default view shows the stage strip and the
headline events (verdicts, critic objections, failures); the per-site agent grid,
full activity list and inspector open on demand. Detailed redesign in the
page-by-page design pass.

### D18 · "Ask about this run" is a stretch feature and a single model call

It answers from the run's own records (brief, site records, events), which fit in
one Gemini context, with citations to record fields. No vector database. It is
not an agent and is not counted as one.

---

## D. Platform

### D19 · Front end: React + Vite + TypeScript on Firebase Hosting

Google Maps JavaScript API (vector map with a Map ID) with deck.gl through
`GoogleMapsOverlay` (interleaved); `H3HexagonLayer` for the layers. Firebase JS
SDK for sign-in and live reads.

### D20 · One origin: Firebase Hosting rewrites `/api/**` to Cloud Run

No CORS setup, one URL for judges. Hosting-to-Cloud-Run rewrites time out at
60 s, which is fine because long work runs in the background (D11).

### D21 · Google sign-in to start a run; the sample run is public and read-only

Firebase Authentication with the Google provider. Firestore rules allow reading a
run if you own it or it is the sample. Browsers never write to Firestore; the API
does, with its service account.

---

## Open questions (still to settle)

| # | Question | Owner | Blocks |
|---|---|---|---|
| Q1 | How many industrial parcels does Maharashtra have after merging and the area floor? (sizes the pack and the layers) | B | Stage 8 |
| Q2 | Flood rule: "any flood" or "two or more"? Count first (open question #12) | B | rules.yaml |
| Q3 | Heat metric: days above threshold or degree-days? Count first (#19) | B | Stage 9 |
| Q4 | Which 10–20 documents go in the first corpus for the 4 Oct run? | A | Agents |
| Q5 | Water-use factors per cooling approach, with sources | A | `water_demand` |
| Q6 | Firestore location already chosen? (keep it; note it in the runbook) | B | Deploy |
