# Decisions log

> Decisions taken after the build plan was written, with the reason for each and
> what it changes. Newest first within each group. When code or another doc
> disagrees with this file, this file wins until someone updates it.
> **Last updated:** 2026-12-02 (D49, section L: Model Armor on the brief chat is live; evals, OCR and VPC Service Controls are not being done for the finals) ·
> 2026-10-15 (D40: forest land is a flag; D41: WDPA eco-sensitive areas are flags; the admin view lists region requests: D5, Q15) ·
> 2026-10-13 · **D34–D39 (13 Oct, section G) are hackathon-scope
> decisions and take precedence over everything earlier where they conflict.**
> D30–D33 (11 Oct) come from building the first
> working part, the region build you can watch. D1–D21 (1 Oct) come from the design review of
> the run-time screens (mockup canvas "Siting screens mockup") and the build/run
> discussion. D22–D29 (7 Oct) make the full build-time pack safe to build and the
> agents, at both build and run time, explicit: see [pack-build.md](pack-build.md)
> and [agents.md](agents.md).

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

- **What.** Onboarding computes the **raw** measured values for every parcel
  (`parcel_facts.json`) and the map's hex layers (`layers/*.json`). Run time
  reads them. *How* changed on 7 Oct (D23): Earth Engine exports region
  surfaces and code joins parcels to them locally. Thresholds (flood rule, mangrove
  buffer, grid distance limit, heat threshold choice) are applied **at run
  time**.
- **Why.** The live demo must never wait on Earth Engine (build plan step 17).
  Applying thresholds at run time keeps the brief and the scenario switches
  meaningful: change the cooling approach or the grid limit and the funnel
  changes, in under a second, with the same answer every time.
- **Exception.** `/screen/point` (live Earth Engine, already built) stays for
  the "quick look" at a pin outside every pack (D5), with the limits in D27. The
  optional "verify live" dossier button is dropped (D27).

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
  screen;
- added 7 Oct: a citation check in code inside the loop (D26), consults when
  evidence is missing (D25), gaps that feed the next build, a labelled live check
  for anything newer than the pack (D28), verdicts that can overturn the code's
  ranking, and four evaluations that test all of this (D29). Full detail in
  [agents.md](agents.md) §4.

Analogy for the pitch: the pack is the library and the survey maps; the
run-time agents are the consultants who read them for your project, and the
critic is the partner who checks their work before you sign.

### D4 · Onboarding is automated, with two human checkpoints, and runs as one Cloud Run Job

- **What.** One job (`onboard`), one stage runner, stages run unattended
  between checkpoint A (approve the recipe) and checkpoint B (review the draft
  pack). Started from the CLI or from the Build screen by an admin; in the
  hackathon, by any signed-in user who picks the admin view (D34, D39).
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
    1. **Request this region** → writes `region_requests/{id}`. The admin view
       lists the requests users have made, and an admin starts onboarding from
       one (D4; settled 15 Oct).
    2. **Quick look (global data only)** → calls
       `/screen/point?scope=global` live for the pin: global protected areas
       (WDPA), water stress today and 2050, flood history, heat. No
       candidates, no rules from a pack, no agents. Labelled "screening grade,
       global layers only". Sign-in is required for this mode, because the
       existing bbox guard (which protects Earth Engine quota) doesn't apply;
       per-user and daily limits and a per-cell cache apply too (D27).
  - **Circle crossing a pack boundary:** only parcels inside the pack are
    candidates; the screen says part of the area isn't covered.
- **Why.** Onboarding takes hours, costs money, fetches untrusted pages and
  needs two approvals. A user's click must not spend that or publish anything
  unreviewed. The request queue is also the honest "built to travel" story for
  the finale (show a Johor request).
- **Stands in the hackathon too (D34).** The user flow is unchanged: a user can
  only request a region. The hackathon changes who may use the admin flow, not
  what the user flow can do.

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

**Changed 18 Oct (team's request).** The trade-off set is the top N of the Pareto front
by the brief's priorities, and the AI reviews every site in it, so it is the shortlist.
Unbeaten sites ranked below N are dropped at measurements as ranked lower
(`resilience.outranked`), with their rank kept; the funnel counts them as `outranked`. The
review budget's default and maximum come from `SITING_REVIEW_BUDGET` and
`SITING_REVIEW_BUDGET_MAX`.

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
tools in one agent. Web search follows the same idea (7 Oct): `web_search` and
`news_since_pack` are our own function tools over Gemini's Grounding with Google
Search, so code can resolve and store the real links. (ADK 1.16 and later can
also mix its built-in Google Search tool with other tools through
`bypass_multi_tools_limit=True`; we don't need it.)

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

**Changed 18 Oct (team's request).** The spider graph also appears in every dossier,
under the main highlights, and on Decide. Axes are the measured factors in the record:
water today, water 2050, mapped floods, grid distance and substations within 10 km.
Heat stays off the chart (D45), and policy and community still never appear on one.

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
`GoogleMapsOverlay` (overlaid: deck.gl draws in its own canvas over the map (interleaved mode blanked the map in testing, 17 Oct)); `H3HexagonLayer` for the layers. Firebase JS
SDK for sign-in and live reads.

### D20 · One origin: Firebase Hosting rewrites `/api/**` to Cloud Run

No CORS setup, one URL for judges. Hosting-to-Cloud-Run rewrites time out at
60 s, which is fine because long work runs in the background (D11).

### D21 · Google sign-in to start a run; the sample run is public and read-only

> **Changed 17 Oct by D47 (hackathon):** starting a run needs no sign-in (anonymous); region builds need Google sign-in.

Firebase Authentication with the Google provider. Firestore rules allow reading a
run if you own it or it is the sample. Browsers never write to Firestore; the API
does, with its service account. For the hackathon the same sign-in leads to a
page where the user picks the admin view or the user view (D39).

---

## E. Building the pack safely, and agents that earn their place (7 Oct)

Prompted by four worries: OpenStreetMap timing out on a whole state, Earth
Engine running out on a noncommercial account, build-time agents being a black
box, and run-time agents looking cosmetic.

### D22 · OpenStreetMap comes from one downloaded extract, never Overpass, in every stage

- **What.** The `osm_extract` adapter downloads Geofabrik's daily extract for the
  zone (Maharashtra: `western-zone-latest.osm.pbf`, ~210 MB; fallback the
  all-India file), checks the region lies inside it, clips it to the boundary and
  filters it with `osmium`. Boundary, districts, protected areas, substations and
  parcels all come from this one snapshot. Its date and hash go into the pack.
- **Why.** A statewide Overpass query times out, and tiling it is slow, cuts
  polygons at tile edges and mixes data from different moments. A file has one
  date, one hash, no rate limit, and gives the same answer every time.
- **Changes.** Stages 2, 4, 6 and 8 read the snapshot; `osm_overpass` leaves the
  recipe. A parity test keeps the 88 protected areas built from Overpass on
  21 Sep. Detail: [pack-build.md](pack-build.md) §2.

### D23 · Earth Engine exports region surfaces, measured and capped; code joins the parcels

- **What.** Stage 9 splits into **9a**: about six batch exports per region at each
  dataset's own resolution (water basins, flood counts, heat, WDPA, power plants;
  10 m land cover only over parcel footprints), and **9b**: code joins every
  parcel to those files locally. Each export runs first on a pilot district;
  its measured compute, scaled to the region, must fit the recipe's
  `ee_budget_eecu_hours` (Maharashtra: ~40, 4% of the Contributor tier's
  1,000 a month) or the stage stops for a person to approve. Exports are cached by
  content hash, so a re-run costs almost nothing.
- **Why.** Earth Engine's cost is pixels read (area × resolution × time steps),
  not parcels. Computing per parcel scales with the parcel count and invites
  interactive calls that hit the 5-minute and concurrency limits. Wall time is no
  guide to cost (Google's own example: a 4-minute export used 34.47 EECU-hours),
  so we measure.
- **Changes.** Stage 10 layers read the same exports, so map and dossier agree.
  The protected-area asset upload (open question #3) is no longer on the critical
  path. Detail: [pack-build.md](pack-build.md) §3.

### D24 · Build-time agents are documented in full and their work is visible in the app

- **What.** [agents.md](agents.md) §3 describes the scout and the document
  collector: job, tools, outputs, guards, budgets, evaluation. Stage 12 writes
  `build_report.json` (data dates, counts, compute used, agent statistics,
  checkpoints, coverage gaps). The app shows it in a "How this region was built"
  drawer from the region badge, as the first step of the Pipeline, and as a
  provenance chain on every citation (found by, with which search, approved by,
  when).
- **Why.** Build-time agents did half the work behind every dossier. If users
  can't see it, it reads as a black box; shown, it is the strongest evidence that
  the system is built to travel and that every fact was checked by a person.
- **Changes.** New pack file `build_report.json`; new route
  `GET /regions/{r}/build`; `sources.yaml` gains `found_query`, `found_on`,
  `approved_by`, `approved_on`. Code decides the collector's query plan
  (corpus × district × language); the agent works one cell at a time.

### D25 · The adjudicator can consult a specialist when evidence is missing

- **What.** On a critic objection of type `missing_evidence`, the adjudicator can
  ask the water, policy or community specialist a targeted question (ADK
  `AgentTool` over fresh copies of the same agents): at most 2 per round, 4 per
  site, each shown on the Pipeline.
- **Why.** Without it, the loop can only rephrase or drop a point. With it, the
  path through the agents depends on what the critic found, still inside limits
  set by code.
- **When.** After the basic loop works end to end; the loop doesn't depend on it.
  The agent count stays five.

### D26 · A citation check in code runs inside the review loop, before the critic

- **What.** A code step (`citation_check`, an ADK custom agent with no model)
  checks that every cited passage was actually retrieved, quotes match, numbers
  match tool output, documented water sources have links, promises point to real
  concerns, and gaps reach the open questions. The critic can't approve while a
  code failure is open.
- **Why.** Presence is a code question; support is a judgement. Splitting them
  makes the critic's objections sharper, catches invented citations every time,
  and lets the Pipeline label which objections are code and which are the critic.

### D27 · Earth Engine at run time: the quick look only, limited and cached

- **What.** Inside a published pack, no Earth Engine call at all. The dossier's
  "verify live" button is dropped (it compared a point with a parcel-polygon fact
  and spent quota for no new information). The quick look outside every pack keeps
  live Earth Engine, with sign-in, a per-user daily limit (20), a project-wide
  daily cap, and a 30-day cache per H3 cell in Firestore `quicklook_cache`.
- **Why.** Quota is per Cloud project, so the build and the app share one pool.

### D28 · A live check for anything newer than the pack, labelled unreviewed

- **What.** The policy and community agents can call `news_since_pack`: a
  grounded web search for items dated after the pack was built, links resolved and
  hashed by code. Results carry `reviewed: false`, sit in their own dossier box,
  can raise conflicts and open questions, and can never be a verdict's only
  support. On by default; `runs/{id}.options.live_check` turns it off; 2 calls per
  agent per site.
- **Why.** A reviewed pack is days or weeks old, and the world moves: the
  Maharashtra data-centre SOP could be notified after the pack (open question
  #9). Catching that live, and labelling it honestly, is work no pack can do.
- **Changes.** `policy` and `concerns` entries in the site record gain
  `reviewed: true|false`. Check Google's display requirements for grounded
  results before showing them (**UNVERIFIED** for our use).

### D29 · Four evaluations prove the agents matter

Brief sensitivity (same site, three brief variants: the findings move the
expected way, and the same brief twice gives the same verdict), critic on/off with
seeded faults (split by code check and critic), a single all-tools agent against
the specialists, and the pipeline with search switched off. Plus the onboarding
metrics. Results go in `eval/results.md`, the deck and the finals Q&A, whichever
way they come out. Detail: [agents.md](agents.md) §5.

---

## F. The first working part: a region build you can watch (11 Oct)

Building started with the onboarding job, because nothing at run time can work
until a pack exists, and with its screen, because how a build is shown had never
been decided.

### D30 · One run record for every long piece of work; a store hides where it lives

- **What.** A region build and, later, a siting run report progress in the same
  shape: one run document, one document per stage, and an append-only list of
  events (`app/models.py`: `OnboardingRun`, `StageRecord`, `RunEvent`). Code
  writes them through a `RunStore` (`app/store.py`). Today's store keeps them as
  files under `.runs/`, laid out like the Firestore paths in architecture §8.2; a
  Firestore store with the same methods replaces it when the job moves to Cloud
  Run.
- **Why.** No Firestore database exists yet, and its location can't be changed
  once chosen, so that choice shouldn't block seeing the system work. One shape
  also means one set of screen parts (stage list, activity, inspector) serves the
  Build screen now and the Pipeline screen later.
- **Changes.** `.runs/` and `.build/` are local and ignored by git and by Cloud
  Build. The job touches the run document every 5 s as a heartbeat; a build that
  is "running" but silent for 30 s is shown as stopped.

### D31 · The region build has its own screen, Build, which reads through the API

- **What.** A fifth screen at `/build`, the admin view, for whoever runs
  onboarding and never for siting users (in the hackathon any signed-in user may
  pick the admin view: D34, D39): the plan as a list of stages (kind CODE / AI / YOU, status,
  result), the activity feed (headlines by default, everything on demand, D17),
  and an inspector for one stage (what it does, facts, files written, hashes).
  Checkpoint A is signed on this screen. It asks the API once a second for events
  after the last one it has (polling); it does not read Firestore directly.
  Detail: [screens.md](screens.md) §6.
- **Why.** Architecture §8.2 already says browsers read only `runs/**`; reading
  builds through the API keeps the security rules that simple. One person
  watching a job that runs for minutes doesn't need pushed updates; the Pipeline
  screen, with many viewers and agent events every second, still uses
  `onSnapshot`. When a build finishes, the same record is what stage 12 freezes
  into `build_report.json` (D24), so the drawer and this screen show the same
  thing.
- **Changes.** New routes under `/api/onboarding` (architecture §9). Starting,
  continuing and approving from the screen work only when `SITING_LOCAL_ADMIN=1`
  (a developer's machine): the API then starts the job as its own process, the
  way Cloud Run will run it as its own container. On the deployed service those
  three routes answer 403 today; for the hackathon they open to signed-in users
  in the admin view, within a daily limit (D34).

### D32 · The extract is read with pyosmium, and Maharashtra needs the all-India file (amends D22)

- **What.** The adapter uses pyosmium (`pip install osmium`), the Python binding
  of the library behind the `osmium` command, instead of the command itself. The
  big file is only ever streamed past filters; each stage first copies what it
  needs into a small file (stage 2: `admin.osm.pbf`, 10 MB) and assembles
  polygons from that. The recipe names `india-latest.osm.pbf` (1.7 GB).
- **Why.** *Measured 11 Oct:* the western-zone extract contains Maharashtra's
  data but lacks 1 of the 1,007 border lines of its boundary relation
  (way 1217684881), so the outline can't be closed. The zone-outline check D22
  planned would not have caught this; the stage now names the missing lines. The
  all-India file gives a complete outline: 308,170 km² against the official
  307,713, and exactly 36 districts. pyosmium runs unchanged on Windows and in
  the Linux image (no Docker needed to develop, no `apt-get`). Copying to a small
  file first keeps memory flat whatever the extract's size: stage 2 takes about
  2 minutes on a laptop.
- **Changes.** Recipe `osm.url`; pack-build.md §2; closes Q7 and project.md open
  question #30. D22's principle is unchanged: one file, one date, one hash, no
  Overpass.

### D33 · A checkpoint approval is a name, a time and the hash of the file approved

- **What.** `python -m onboarding.approve <region> recipe --by "Name"` (or the
  Build screen) writes `regions/<name>/approvals.yaml`: who, when, and the
  SHA-256 of `recipe.yaml` as approved. Checkpoint A passes only while that hash
  matches the file. The screen sends the hash it displayed, so nobody approves a
  recipe that changed after they read it.
- **Why.** "A person approved the recipe" has to mean *this* recipe. An edit
  after approval, including a new section added when a stage is built, needs a
  new approval. The record is also what `build_report.json` will show as
  "approved by, when".
- **Changes.** New pack file `approvals.yaml`. A build stopped at a checkpoint
  exits with code 0 (a normal stop: Cloud Run would retry a non-zero exit) and
  continues with `--resume`.

---

## G. Hackathon and demo scope (13 Oct)

> **These six decisions hold for the hackathon demo only.** The team took them
> on 13 Oct, and **they take precedence over every earlier decision and every
> other document where they conflict**. Revisit all six after the hackathon: the
> design they stand in for (roles assigned by access control; zone shapes
> checked against the gazette) is the one meant for a real product.

### D34 · Hackathon: the user flow and the admin flow stay distinct, and every signed-in user may use both

- **What.** The two flows are separate, as designed (D5 stands). A **user** runs
  siting briefs and can only *request* a region's data pack. An **admin**
  executes onboarding runs. In the hackathon every signed-in user may use
  either flow, by choosing a view (D39), so a judge can experience both. In the
  admin view they enter a state and a country and start an onboarding run; the
  API executes the Cloud Run Job `onboard`. To protect Earth Engine credits,
  each user may start 1 or 2 builds a day; the number lives in config.
- **Why.** Judging needs one live URL, and we can't assign roles to judges we
  don't know yet. Letting each signed-in user pick a view is the only way a
  judge can see the admin flow at all.
- **What does not change.** A siting run never starts onboarding. The user
  view's "Request this region" still only writes a request (`region_requests`);
  it never starts a build.
- **Requests reach the admin view.** The admin view lists the region requests
  users have made, and a build can be started from one (D5; Q15, settled 15 Oct).
- **In production.** Role-based access control decides who is an admin; nobody
  chooses.
- **Assumption, and its limit.** We expect only judges to use the URL. That is
  an expectation, not a control: the repo is public and names the Firebase
  project, so the address can be worked out. The limits are what protect the
  credits (Q10).
- **Not built yet.** Today starting works only on a developer's machine, for a
  region that already has a folder in the repo.
- **Settled 17 Oct:** Q10, Q11 and Q12, by D42 (limits) and D43 (a judge's build
  runs end to end; the judge signs checkpoints A and B).

### D35 · Hackathon: Maharashtra is the one finished pack; a judge-started region is data, not code

- **What.** Maharashtra's pack stays in git, reviewed and published, so the
  deployed URL can run a siting brief at once. A region started from the admin
  view is created from the state and country entered: code geocodes the place,
  finds its OpenStreetMap boundary and fills in `region.yaml` (country, bounding
  box, map camera). That file, the recipe, the approvals and every pack file the
  build writes live in Cloud Storage, not in git.
- **Why.** A file in git reaches the cloud only through a deploy, so a region
  created by a click can't be a file in the code. Neither the person nor a model
  types coordinates (project.md §2, rule 3).
- **Changes.** The runner reads a pack through a pack store with two versions, a
  local folder and a bucket: the same pattern as the run store (D30).
- **Not built yet.** Today the runner reads `regions/<name>/` from disk.
- **Settled 17 Oct:** Q13, by D44 (a siting run may use a judge-built pack,
  labelled draft).

### D36 · Hackathon: every admin sees every region build

- **What.** Region builds are not scoped to the person who started them. Anyone
  in the admin view sees every build, running or finished. Siting runs stay
  private to their owner, apart from the public sample run (D21).
- **Why.** A build produces a shared pack, not a personal result. And only one
  build of a region runs at a time, so a second person has to be able to see
  the first person's build.
- **Changes.** The run document records who started it (`started_by`), which the
  per-user daily limit counts. On the deployed site the Build screen and the
  `/api/onboarding` routes need Google sign-in; they still read through the API,
  not Firestore (D31).
- **Not built yet.** Today reading needs no sign-in, and the run document does
  not record who started it.

### D37 · Hackathon: OpenStreetMap is trusted as mapped; no gazette check

- **What.** Every OpenStreetMap layer is used as extracted, eco-sensitive zones
  included. Nobody traces zone boundaries from gazette notices or checks a
  shape against its notice, and there is no `verified` flag: rule R2 uses the
  shapes from the snapshot. Stage 5 becomes a code stage that reads the
  snapshot. Wherever a zone decides something, the app and the README say "from
  OpenStreetMap, not checked against the gazette" (project.md §2, rule 6).
- **Why.** A person checking each shape against its notice doesn't fit the time
  left.
- **Known cost.** Several zone shapes are tagged "Proposed" and may follow a
  draft, and the Flamingo Sanctuary zone shape does not contain the Airoli test
  point the demo story used.
- **Changes.** Closes project.md open questions #16 and #17 as "not for the
  hackathon". The `gazette_notices` adapter is not built. The document collector
  may still collect zone notices as policy documents for the policy agent to
  cite; they are no longer used to check shapes.

### D38 · Hackathon: Earth Engine's work is shown, and the Google stack stays as it is

- **What.** Earth Engine keeps its place: it computes every measured surface at
  build time (D23) and answers the quick look at run time (D27). The demo makes
  that visible in three places. The Build screen's Earth Engine stage shows one
  row per export: dataset, compute used against the budget, whether it came
  from cache. Every measured fact in a dossier names its Earth Engine dataset
  and version (D24). The quick look is a live call a judge can make.
- **Not done.** Uploading our own OpenStreetMap shapes into Earth Engine to test
  containment there: code does it locally, which is faster, free and gives the
  same answer every time. Earth Engine map tiles for the map: layers stay
  precomputed pack files drawn by deck.gl, one rendering path. No Google product
  is added to the stack for show.
- **Why.** It is a Google hackathon and the breadth of real integration is part
  of what is judged, but each product has to do work the product needs.

### D39 · Hackathon: after sign-in, every user picks the admin view or the user view

> **Changed 17 Oct by D47:** the chooser is the landing page, before any sign-in; only the admin view asks for Google sign-in.

- **What.** Signing in sends every user to one page with two radio options,
  **Admin view** and **User view**. Admin view leads to the Build screen and
  onboarding runs; User view leads to the siting app (Brief, Pipeline,
  Workspace, Decide). The page carries a note: it exists only for the hackathon,
  and in production role-based access control would send each user to the right
  view. The choice is a toggle, not a role: the same person can use both.
- **Why.** See D34. We can't assign roles to judges we don't know yet, and a
  judge should be able to experience both the user flow and the admin flow.
- **What it does not do.** It changes which screens a person sees, never what a
  flow can do. In the user view a user can still only request a region.
- **Not built yet.**

---

## H. Rules from the built data (15 Oct)

### D40 · Recorded forest land is a flag for the policy agent, never a hard rule

- **What.** Public WDPA now holds India's recorded forest land: about 46,000
  Reserve and Protected Forest polygons touching Maharashtra. Stage 9a records
  each parcel's overlap with it (`forest_land`: share and the areas' names). At
  run time an overlap raises a flag, and the policy agent explains what it
  requires: forest clearance under the forest conservation law, and Forest
  Rights Act consent where it applies. No overlap excludes a site.
- **Why.** Forest land is not a protected area under rule R1, and building on it
  is possible with clearance, which is exactly the kind of obligation the policy
  agent exists to explain. The shapes are also coarse: they include
  long-established estate plots (94% of a 22 ha parcel at Airoli lies in a 1927
  Reserve Forest), so excluding on them would remove real industrial land.
- **Changes.** project.md §3's flags for question 1 gain recorded forest land,
  next to tree cover. Closes open question #38.

### D41 · WDPA's eco-sensitive areas are the flags §3 planned, with their shapes

- **What.** Area-wide eco-sensitive areas notified under the Environment
  (Protection) Act (Dahanu 1991, Mahabaleshwar-Panchgani 2001, Matheran 2003)
  and the draft Western Ghats area are now in public WDPA. A parcel inside one
  gets a flag; the policy agent says what the notification requires. None
  excludes a site. These are different from the zones around a protected area,
  which rule R2 excludes.
- **Labels.** The Western Ghats area is labelled a draft, whatever WDPA's status
  says, and its flag says the notification's village list decides: WDPA draws
  the draft's whole extent, which is coarser than the villages it lists.
- **Why.** project.md §3 already made these flags, not rules; what was missing was
  their shapes. On 15 Oct they touch 32 parcels: Western Ghats 30, Dahanu 2.
  Closes open question #39.

---

## I. Judge builds and limits (17 Oct; hackathon and demo scope only)

> Like section G, these hold for the hackathon demo only, take precedence over
> anything older where they conflict, and are to be revisited afterwards.

### D42 · Hackathon: daily limits on the deployed app

- **What.** Per user per day: **2 region builds** and **5 siting runs**. Across
  everyone: **6 region builds a day**, and **2 builds running at once**. The
  numbers live in config, so they can change without a code change.
- **Why.** A siting run costs about $3.20 in Gemini (measured 16 Oct) and a
  region build spends Earth Engine credit; a per-user limit alone multiplies by
  the number of users, so a project-wide cap sits on top.
- **Changes.** Settles D34's "1 or 2 builds a day" as 2, and closes Q10.

### D43 · Hackathon: a judge's region build runs end to end, both build-time agents included

- **What.** A judge in the admin view enters a state and a country. Code writes
  the region file and the recipe from the place name. The build then runs **every
  stage, both build-time agents included**: the scout (stage 1) and the document
  collector (stage 7), as well as boundary, protected areas, grid, parcels, Earth
  Engine facts and the hex map layers.
- **Checkpoints.** The judge reads and signs **checkpoint A** (the recipe). At
  **checkpoint B** the judge approves the documents the collector found (title,
  issuer, link, why it was kept); only then does publish load them into search.
  The rule stands: a document enters search only through an approval.
- **Labels.** The pack stays **draft**, labelled "approved by this judge, not
  reviewed by the team".
- **Changes.** Closes Q11 and Q12.

### D44 · Hackathon: a siting run may use a judge-built pack, labelled draft

- **What.** Siting runs are not limited to Maharashtra's published pack: a run
  may use a judge-built pack, and everything that comes from it is labelled
  draft.
- **Changes.** Amends the project.md §7 rule "the siting app refuses a pack whose
  status isn't published" for judge-built packs in the hackathon. Closes Q13.

---

## J. Heat, after counting (17 Oct)

### D45 · Heat is shown, never compared

- **What.** Heat appears on the map (its own layer, today and 2050) and in every
  dossier, but it is **not a stage-2 measure** and never rules a site out: the
  trade-off comparison stays water, grid and floods. Decided by the team on 17 Oct
  after counting.
- **Why it came up.** Above 29.4 °C, days saturate: by 2050, 872 of 1,392 parcels
  have 330 or more such days a year (ssp585), so the count hardly tells sites apart.
- **Changes.** Closes Q3 (and project.md open question #19). project.md §3's
  "2050 heat measure" in stage 2 no longer applies; `assumptions.yaml` records
  `heat_compared: false`.

### D46 · 2050 heat uses ssp245, shown at 32 °C; water demand keeps the 29.4 °C switch-over

Chosen on 17 Oct at the team's request ("choose wisely"), after the
counts:

- **Scenario: ssp245.** Earth Engine's copy of NASA's downscaled CMIP6 data has the
  historical runs, ssp245 and ssp585, and **no ssp370**, the scenario that matches
  Aqueduct's business as usual (checked 17 Oct). For 2041-2060 the IPCC's AR6
  gives global warming of 2.0 °C (ssp245), 2.1 °C (ssp370) and 2.4 °C (ssp585), so
  ssp245 is the nearer match for 2050. ssp585 stays in the pack data as the
  alternative. Overturns the 19 Sep "heat uses ssp370".
- **Shown at 32 °C by default.** Days a year with a daily maximum above 32 °C:
  median 188 across the parcels today, 214 by 2050 (ssp245). Above 29.4 °C the
  count says "most days" almost everywhere, which reads as noise. The brief can
  still choose 27 or 29.4 °C (D10's three thresholds); degree-days are kept too.
- **Water demand keeps 29.4 °C.** That threshold is what the Thane facility was
  reported to switch to water cooling at, so the water tool counts days above it
  as hot days (`cooling_switch_over_c` in `assumptions.yaml`, unverified). That
  count is high on purpose: it is how often a hybrid plant would cool with water.
- **Models.** Six: ACCESS-CM2, EC-Earth3, GFDL-ESM4, MIROC6, MPI-ESM1-2-HR,
  MRI-ESM2-0; the median across them is shown, with the range. IITM-ESM was the
  first choice but has no daily maximum temperature in Earth Engine.

### D47 · Hackathon: the user flow needs no sign-in; region builds need Google sign-in

- **What.** Siting runs, region requests and the quick look work with **no login**:
  Firebase anonymous sign-in, invisible to the visitor, gives each visitor an id, so
  a run stays private to whoever made it and the per-person limits still count.
  **Region builds (the admin view) need Google sign-in.** A cap of **40 siting runs a
  day across everyone** sits on top of the per-person limit, because an anonymous id
  is easy to renew.
- **Why.** At the AI Builder Cup FAQ session (17 Oct) the Google speaker advised not
  to put a demo behind sign-in: judges should reach the app's essence without
  gateways.
- **Changes.** D21 (Google sign-in to start a run) and D39 (a view chooser after
  sign-in): the chooser becomes the landing page, "Site a data centre" (no sign-in)
  or "Build a region" (Google sign-in). D34's two distinct flows stand. Firebase's
  Anonymous provider is enabled in the console.

---

## K. Motion (17 Oct)

### D48 · The Equilibrium scene on the landing page, and in a popup on Pipeline

- **What.** An interactive isometric scene: a data-centre hall in a garden and
  forest that greys out while the data centre runs under load and turns green again
  when the load eases. It stands for the app's purpose: an equilibrium between AI
  infrastructure and the nature around it, and between hyperscale companies and the
  communities they build for (and sometimes extract from). It runs in full on the
  landing page, and as a small looping hall on Pipeline while the agents work, never
  tied to the run's results (replaced on 18 Oct by a popup of the full scene: see below). Besides it, what moves is the camera flight, the 2050
  columns, the funnel counts ticking down and the auditor's correction; the analysis
  screens otherwise stay calm. Decided by the team on 17 Oct.
- **Changed 17 Oct (team's request, product design).** The scene is hand-built and sits
  seamlessly in the page, with its "Show the parts"; a redraw that looked like a figure
  in a box ("Fig 1") was reverted. Its controls sit under **"See what happens"**, styled
  like a 2026 website.
- **Changed 18 Oct (team's request, product design).**
  - The IT-load slider moves in equal steps from zero load to full and back on its
    own: one heartbeat on its thumb, then one step, a little slower than before. The
    caption and the scene change in equal steps with it. Touching any control stops the
    cycle and the heartbeat, and the user's values hold: the cycle is there to show that
    the controls can be used.
  - No note under recycled water, and no words in the scene about the region pack,
    Maharashtra or the pipeline. "Illustration, not data" sits in the controls' header
    row.
  - The animation is not limited to the hero: no oval; a large sun and moon cross the
    whole page in a clockwise arc, and the diorama's shadows and lighting follow them.
    At night the whole page turns the night colour and the text stays readable; a street
    light over each heading lights it in orange. Birds and butterflies cross the page by
    day.
  - The landing page tells a short story in sections that alternate sides, each picture
    zooming in as its section arrives and out as it leaves: the hero (words left, the
    scene right); the data centre, with the five questions; the balance (equal
    participation in the AI transformation, most of all for the Global South in JAPAC,
    in balance with nature and the communities where data centres are built); siting;
    region data packs.
  - The hero's buttons are "Siting" and "Region data packs", which scroll to those
    sections. Siting ends with "Sample siting run" and "Site a new data centre"; region
    data packs with "Sample region data pack build" (Maharashtra's) and "Build a region
    data pack", both in the admin view behind Google sign-in.
- **Changed 18 Oct (team's request).** On Pipeline the small hall becomes a "Try it out
  while you wait" button: it opens the landing page's scene in full, with the same
  behaviour (the slider stepping on its own, every control), in a centred popup closed
  with X and fresh each time. Its sky and night stay inside the popup.
- **Why.** The team wants "really cool animations … (perhaps maybe interactive)" so
  the app looks striking, and a scene that carries the product's purpose.
- **Changes.** project.md §6: the motion budget (one signature moment plus the
  flight). The scene's rules (labelled
  "Illustration, not data", no numbers, never wired to a run) are in the team's frontend
  plan.

---

**Changed 18 Oct (team's request): D43 and D44, packs built from the admin view.** Once
checkpoint B is signed and stage 13 publishes it, such a pack is `published` like any other and
siting uses it with no draft label; the brief picks the published pack that holds the place.

---

## L. Security for AI (22 Nov, for the finals)

### D49 · A dedicated security layer for the AI: Model Armor, VPC Service Controls, security evals, OCR standardised with Pydantic

- **What.** For the finals (top 50, presented in Singapore), the reviewer asked for
  dedicated security for the AI: LLM security, guardrails, evals, and OCR
  standardisation using Pydantic with an accuracy metric; for security, VPC Service
  Controls and Model Armor. The team decided on 22 Nov:
  - All of it is built before the finals presentation, one phase at a time.
    (**Overturned 2 Dec**, below.)
  - **VPC Service Controls:** a perimeter in dry-run mode first (violations are logged,
    nothing is blocked), then enforced once the log is clean, with a command to undo it.
  - **Model Armor, when it flags something:** a live input (a brief chat message, an
    item from the live check) is blocked and logged. A document found during a region
    build is kept as a draft, marked flagged, and a person decides at checkpoint B.
- **Changed 2 Dec (team).** For the finals, only S1 of the plan below is done: Model Armor
  on the brief chat. S3 (security evals), S4 (OCR with Pydantic) and S5 (VPC Service
  Controls) are not being done. Everything deployed has a fallback.
- **Built and live, 2 Dec: S1.** Model Armor screens each brief message before the model
  reads it and each reply before it is shown; a flagged one is withheld and the brief
  stays as it was (`app/security/model_armor.py`, `app/api/brief.py`). A check that fails
  or takes over 4 s lets the text through, logged, with the code's own checks still in
  place. Steps and fallbacks: runbook §4c. Measured: 37 ordinary messages, none flagged;
  a short planted "SYSTEM NOTICE" instruction was **not** flagged, so it is one layer, not
  a guarantee. **S2 (Model Armor inside the agents, the live check and region-build
  documents) is not built.**
- **Why.** The reviewer's request. Until 22 Nov the AI's guardrails were code checks and
  human checkpoints that nothing measured; there was no Model Armor, no perimeter, no
  OCR, and none of the evaluations (D29) was built.
- **Changes.** architecture.md §11 ("No VPC, no private networking") and §16 (VPC listed
  as not used); the 17 Oct "OCR of scanned PDFs: not needed at this point" (project.md,
  architecture.md §5).
- **Found 22 Nov, corrected 2 Dec.**
  - **Gemini endpoint (tested 2 Dec):** `gemini-3.8-flash` and `gemini-3.1-pro-preview`
    answer on `global` and return 404 on `asia-south1` and `asia-southeast1`. Vertex AI's
    own Model Armor setting must be routed to a location that has both the model and Model
    Armor; its page does not list `global`, nor say whether it works (**UNVERIFIED**). The
    22 Nov entry said it "needs a regional endpoint", which was stronger than the page.
  - **VPC Service Controls:** the project sits under an organization; creating a perimeter
    is untested. Google's Cloud Run page says full protection needs internal-only ingress
    and all egress through a VPC, and that ingress `all` disables enforcement.
    `siting-api` runs with ingress `all`, because Firebase Hosting calls it publicly. The
    22 Nov reading ("the browser never calls Firestore directly", so a perimeter is
    harmless) was not enough to conclude that. Grounding with Google Search and the
    `global` endpoint inside a perimeter: **UNVERIFIED**. Earth Engine's plan limits and
    Geocoding's support: read only in summary, **UNVERIFIED**.
  - **Dry-run mode** logs violations and denies nothing; it can exist with no enforced
    perimeter (Google's dry-run page).
  - **Model Armor** in `asia-south1` offers prompt injection and jailbreak, responsible AI
    and sensitive data as a limited-support region; the page says turning off data
    residency enforcement in a template gives more filters (not tried). ADK 2.12 ships a
    `ModelArmorPlugin` that screens prompts, responses and tool output.
- **Plan (proposed 22 Nov; what became of it on 2 Dec is above):**
  S1 Model Armor on the brief chat · S2 Model Armor inside the agents, on the tools that
  return outside text · S3 security evals (attack success rate by layer, false positives
  on approved documents) · S4 OCR standardised with Pydantic, with accuracy measured ·
  S5 VPC Service Controls, dry-run then enforced · S6 the finals story (a "Security for
  AI" slide and the finals Q&A).

## Open questions (still to settle)

| # | Question | Owner | Blocks |
|---|---|---|---|
| Q1 | How many industrial parcels does Maharashtra have after merging and the area floor? (sizes the pack and the layers) | B | Stage 8 |
| Q2 | Flood rule: "any flood" or "two or more"? Count first (open question #12) | B | rules.yaml |
| Q3 | ~~Heat metric: days above threshold or degree-days? Count first (#19)~~ **Answered 17 Oct (D45, D46):** heat is shown, never compared; 2050 uses ssp245, shown at 32 °C by default | B | closed |
| Q4 | Which 10–20 documents go in the first corpus for the 4 Oct run? | A | Agents |
| Q5 | Water-use factors per cooling approach, with sources | A | `water_demand` |
| Q6 | ~~Firestore location already chosen?~~ **Answered 15 Oct:** `(default)` created in `asia-south1`, native mode (runbook §3) | B | closed |
| Q7 | ~~Does Geofabrik's western zone cover all of Maharashtra?~~ **Answered 11 Oct (D32):** no. Its boundary relation is 1 border line short, so the recipe uses the all-India file | B | closed |
| Q8 | Measured compute per export on the pilot district (fills the budget table in pack-build.md §3.4) | B | Stage 9a |
| Q9 | Do grounded search links arrive as redirects, and what must be shown on screen when live results are displayed? | A | D28, collector |
| Q10 | ~~Hackathon: is the per-user daily limit on region builds 1 or 2? And is there a project-wide daily cap and a limit on builds running at once?~~ **Answered 17 Oct (D42):** 2 builds and 5 siting runs per user per day; 6 builds a day across everyone, 2 running at once | B | closed |
| Q11 | ~~Hackathon: who signs checkpoints A and B on a judge-started build?~~ **Answered 17 Oct (D43):** the judge signs A (the recipe) and B (the documents found); the pack stays draft, "approved by this judge, not reviewed by the team" | AB | closed |
| Q12 | ~~Hackathon: how far does a judge-started build get in a demo?~~ **Answered 17 Oct (D43):** end to end, both build-time agents included | AB | closed |
| Q13 | ~~Hackathon: may a siting run use a judge-built pack, or only Maharashtra's?~~ **Answered 17 Oct (D44):** yes, labelled draft | AB | closed |
| Q14 | ~~Hackathon: is every signed-in user an admin, or is there an allowlist?~~ **Answered 13 Oct (D34, D39):** no allowlist and no roles in the demo; every signed-in user picks the admin view or the user view. Production uses role-based access control | AB | closed |
| Q15 | ~~Does the admin view list the region requests users have made, so an admin can start a build from one?~~ **Answered 15 Oct:** yes (D5, D34) | AB | closed |
