# Buildable (siting under constraints) — project context

> Working context file for humans and coding agents. Keep it current; it is the
> single source of truth for what we are building and why.
> **Last updated:** 2026-12-02 · **Finals (D49):** Model Armor screens the brief chat, live
> since 2 Dec. Security evals, OCR with Pydantic and VPC Service Controls are not being done
> for the finals.
> **Status:** the back end is built. **Region builds:**
> every stage of the plan has code, both build-time agents included (the scout and
> the document collector), checkpoints A and B, publish; a new region can be defined
> from a state and a country (D35) and built in a Cloud Run Job. **Maharashtra's pack:**
> 1,392 parcels with facts (heat from CMIP6 included), five hexagon map layers over
> 8,828 cells, 52 approved documents; **published as version 1** (17 Oct). **Siting runs:**
> the brief, the funnel, the five run-time agents with the critic, your decision, the
> memo, "why this rank?", the lens summary, region requests, the quick look, daily
> limits (D42), the public sample run. The JAPAC opening-view layer is built.
> **Deployed:** the API (`siting-api`, https://siting-api-448879139123.asia-south1.run.app)
> and the onboarding Cloud Run Job (`onboard`), each with its own service account. A
> judge-style build of Johor ran end to end on this machine. **The screens are built and
> deployed (17 Oct)** on Firebase Hosting, https://aibuilder2026.web.app: the landing page with
> the Equilibrium scene (D48), Brief, Pipeline, Workspace with the dossier, Decide, and the
> admin view behind Google sign-in (D47). **Not done, after the front end (17 Oct):** consults (D25), the four
> evaluations (D29), the MCP geo server, "Ask about this run" (D18). OCR of scanned PDFs: not
> needed at this point (17 Oct; planned 22 Nov, dropped for the finals 2 Dec, D49). Architecture:
> `architecture.md`; decisions D1–D49 in `decisions.md`; the pack's data
> path in `pack-build.md`; every agent in `agents.md`
>
> **Hackathon scope (13 Oct, D34–D39).** Six decisions hold for the demo only and
> **take precedence over anything older in these docs**: the user flow and the admin
> flow stay distinct, and every visitor may use both: the user view needs no sign-in, the
> admin view Google sign-in (D47), so a judge can try both; an admin starts region builds within a daily limit;
> Maharashtra is the one finished pack; every admin sees every build; OpenStreetMap
> is trusted as mapped, with no gazette check; Earth Engine's work is shown. See §10
> and `decisions.md` §G.

---

## 1. What this is

An AI system that decides **where a hyperscale data centre should go** in one
Indian state, given that the site must:

- avoid ecologically irreplaceable ground (protected areas — including Ramsar
  wetlands where WDPA covers them, pending open question #2 — eco-sensitive
  zones and mangroves),
- survive ~30 years of worsening water stress,
- satisfy state industrial and water policy,
- be consistent with India's national climate commitments (NDC),
- and be acceptable to the people who live there.

It returns an **ordered shortlist of sites, each with a categorical verdict**
(advance / conditional / do not advance), cited evidence and a
package of commitments the developer would have to make to earn consent.

It has two parts: the **siting app** that users see, and a **region onboarding
pipeline** that builds the data for each region (a *region pack*) before anyone
uses it. Maharashtra is the pipeline's first output, not a hand-built exception.

**One-line pitch:** a first-screen siting tool that tells an infrastructure team
which sites survive environmental, regulatory and community reality — and what
they must commit to at the site that wins.

**Positioning (from the 2026-09-18 reviews):** AI site-selection tools already
exist, mostly US-focused and score-based. Never claim the category is new. Our
claim is the *decision workflow*: deterministic facts, cited policy and community
evidence, concerns linked to commitments, and stated uncertainty, for Indian
policy and data. The output is a **site decision dossier**, not a score.

### The user and the decision

- **Primary user:** a site-selection / infrastructure-strategy lead at a data
  centre developer or hyperscaler, choosing where to spend hundreds of millions.
- **The moment:** they have a region and a budget, and need a defensible
  shortlist they can take to an investment committee.
- **Second lens (same engine):** a state industrial-development or environment
  officer asking whether a proposal fits state policy and the national NDC, and
  what they should demand in return.

### Why it matters (use these numbers)

US evidence. Always say "in the US" when using these:

- ~$156B: at least 48 US data-centre projects blocked or stalled by local
  opposition in 2025 (Data Center Watch and Carbon Direct, reported by
  [PPC Land](https://ppc.land/local-opposition-blocked-or-delayed-156bn-of-data-centre-projects-in-2025/)
  and [Yahoo Finance](https://finance.yahoo.com/sectors/technology/articles/data-reveals-least-48-data-203000832.html)).
- $130B+ more halted in Q1 2026
  ([Startup Fortune](https://startupfortune.com/opposition-groups-halted-130-billion-in-data-center-projects-in-q1-2026/)).
- 300+ data-centre bills across 30 US states in the first six weeks of 2026, and
  ~2 in 3 planned US data centres in areas recently in drought. **UNSOURCED in
  these docs:** find the primary source or drop both.
- Water permitting now rivals grid interconnection on the critical path.

India and JAPAC evidence (details and sources in `japac-domain.md`):

- More than half of India's data centres are in water-stressed regions; 75% sit
  in five states (Maharashtra, Tamil Nadu, Karnataka, Telangana, Uttar Pradesh).
  Water use ~150 billion litres in 2025, rising to ~358 billion by 2030 (WRI India).
- Thane (Balkum): one data centre's water demand appears as ~10 KLD, 125 KLD and
  12 MLD in three sources; residents organised over it; Maharashtra is now
  drafting a data-centre SOP in response.
- Johor has halted approvals for the highest-water-use data centres and enforces
  WUE 1.8 and reclaimed water; Australia is legislating national standards on
  data-centre water and siting (early 2027).

- Google itself is building a ~1 GW AI hub near Visakhapatnam ($15B over
  2026–2030; ground broken April 2026). Deck context only.
- Maharashtra's regulator approved a 400/220 kV substation at Ambernath to serve
  ~3 GW of planned data-centre load in the Mumbai region.

> **TODO:** confirm MMR's share of Indian capacity with a source. Owner: A.

---

## 2. Framing rules (do not drift from these)

These exist because they are the difference between a defensible product and an
indefensible one. Treat them as invariants.

1. **Community work is concern mapping, never protest avoidance.** We never rank
   or recommend a site on the basis that opposition there is weak. We surface
   what people are concerned about and what the developer must commit to.
   Language in code, UI, prompts and docs: *concerns to address*, not *protests
   to avoid*. Community concerns are **never drawn as a map layer**. A
   region-wide concern map would be a protest map. They live in each site's
   dossier.
2. **Both lenses see the same analysis.** Developer view and regulator/community
   view render the same underlying evidence. Disagreements are shown, not hidden.
3. **The model never does geometry.** Spatial predicates (overlap, buffer
   distance, containment) are deterministic code. An LLM never decides whether a
   site is inside a protected area.
4. **Every claim is traceable.** Any policy or community assertion in output
   carries a citation to a retrieved passage or source link, or it does not ship.
5. **Screening, not certification.** Basin-scale water data cannot clear a single
   parcel. Output is a shortlist to investigate, never a substitute for a
   hydrological or environmental study. Say this in the product, not just in docs.
6. **Synthetic or partial data is labelled as such**, on screen and in the README.

---

## 3. Scope

### In scope (v1)

- **Main region: Maharashtra**, the Mumbai Metropolitan Region and its hinterland
  (decided 2026-09-18, see §10). This is the one region built in full depth.
- **Built as region packs from day one.** Everything region-specific lives in
  `regions/<name>/`: boundary, industrial parcels with precomputed facts, map
  layers, codified rules, and policy, water and community documents. The engine never hard-codes Maharashtra. Other regions
  are decided later (§9); none is committed.
- **Region packs are built by the onboarding pipeline** (design:
  `onboarding.md`), a separate Cloud Run Job. Same stages for every region;
  a per-region *recipe* picks the sources. Agents find and fetch sources; code
  builds layers and validates; a human approves the recipe and the final pack.
  Maharashtra's pack is produced this way.
- **JAPAC opening view.** The app opens on 2050 water stress across the whole
  region, then flies to Maharashtra. It's honest, because the global layers cover
  every JAPAC country, and it signals a regional product rather than a local one.
- One facility type: hyperscale data centre.
- **Candidates are industrial parcels, not a hand-picked list** (changed
  2026-10-01, D1). The pack holds every industrial-zoned parcel in the region
  (OpenStreetMap `landuse=industrial` plus industrial-estate boundaries, built at
  onboarding). A run's candidates are the parcels inside the brief's circle with
  enough area. Never a named company's announced project: known projects
  (Thane, Google's Visakhapatnam hub) appear only as context or precedent, never
  analysed or scored, and parcels overlapping them are removed.
- **The agents review a shortlist of N** (default 5, set in the brief): the top
  of the stage-2 trade-off set by the brief's priorities (D7).
- Five or six hard exclusions (stage 1; see the table below) and a small set of
  measured factors (stage 2). **No weighted score** — see "Decision model" in §4.
- 2–4 policy documents: India NDC 2031–35, the state data-centre or IT/ITES policy,
  the state water policy, and any published data-centre SOP.
- Two scenario controls:
  1. **Cooling approach**: evaporative / hybrid / closed-loop.
  2. **Water source**: municipal / recycled. Recycled matches the announced
     direction of Maharashtra's draft data-centre SOP. Label it as anticipated,
     not enacted.
- **Everything we check is organised as five plain questions** (below). The
  product, the dossier and the pitch all use these five, in this order.
- Map layers, one at a time: Ruled out (union of hard rules, mangrove buffers
  included) · Water · Heat · Floods · Grid (existing and planned 220/400 kV
  substations), with one Today/2050 switch for water and heat. Layers are
  precomputed H3 hexes in the pack. No combined "suitability" colour, since that
  would need weights.

### The five questions every site must answer

| Question | Hard rule (stage 1: excludes) | Measured (stage 2: compares) | For the agents (stage 3) |
|---|---|---|---|
| 1. **Is it allowed here?** | Inside a protected area (designated, not proposed); inside a *notified* eco-sensitive zone (a conservative screening choice, see below); within 50 m of mangroves | — | Flags: recorded forest land (WDPA Reserve or Protected Forest, decided 15 Oct) and tree cover (forest clearance, Forest Rights Act consent); near a protected area without a notified zone; draft Western Ghats ESA villages; Dahanu or Matheran eco-sensitive areas. Policy prohibitions (stage 1 only once codified in `rules.yaml`) |
| 2. **Will it stay safe?** | Flooding past the threshold (see below) | Flood count, if not a hard rule; cyclone exposure (optional) | — |
| 3. **Will there be water, now and in 2050?** | — | Water stress today and 2050. Heat (days above 32 °C, today and 2050) is shown, never compared (D45) | Water agent: documented supply vs demand, with hot days counted above the 29.4 °C cooling switch-over |
| 4. **Can it get power, reliably and cleanly?** | Grid farther than the brief's maximum (only if the brief sets one) | Distance to nearest 220/400 kV substation; substations within 10 km ("two independent feeds possible", never "proven": they may share an upstream line); planned substation nearby by the go-live year | Policy agent: how renewable power can be bought; backup-power commitments |
| 5. **What would it mean for the community around it?** | — | — | Community agent: sourced concerns → commitments |

**Shown, never scored:** seismic zone, distance to the nearest subsea cable
landing station, nearby power plants by fuel. They inform the reader; they don't
decide anything.

**Deliberately not added,** to keep this clear: air quality; airport and defence
zones (listed as open diligence instead); a separate power agent; more scenario
controls.

**Flood rule:** decided after the data is counted (build plan step 3). If "any
mapped flood" would eliminate most candidates, only repeated flooding (≥ 2
events) is a hard rule, and the flood count moves to stage 2.

**Mangroves:** a 2018 Bombay High Court ruling treats all mangroves as forest,
with a 50 m no-construction buffer. For larger mangroves the buffer is coastal
regulation zone CRZ-IA. Satellite mangrove mapping is only moderately accurate,
so a hit means "excluded, verify on the ground".

**Eco-sensitive zones:** since the Supreme Court's 2023 modification, zones are
specific to each protected area, not a uniform 1 km.
- **Notified zones regulate activity; they don't ban construction.** Mining and
  some polluting industries are prohibited, while construction is regulated.
  Excluding sites inside a notified zone is therefore **our conservative
  screening choice, not the law**. The dossier says exactly that: "excluded at
  screening; development here would need approval from the zone's monitoring
  committee".
- **Zone shapes come from OpenStreetMap as mapped (hackathon, D37).** Official
  boundaries exist only as maps and coordinate annexures in gazette notices, and
  nobody traces them or checks our shapes against them. Wherever a zone decides
  something, the app says "from OpenStreetMap, not checked against the gazette"
  (rule 6). Known limits: several shapes are tagged "Proposed" and may follow a
  draft, and the Flamingo Sanctuary zone shape does not contain the Airoli test
  point.
- **Elsewhere, flag rather than exclude:** sites within a screening distance of a
  protected area with no notified zone (set in `rules.yaml`; older national
  guidance used 10 km).
- **Other area notifications become flags, not new scenario controls:** the
  draft Western Ghats Ecologically Sensitive Area (still a draft; villages
  disputed), and the older Dahanu and Matheran eco-sensitive areas (verify),
  where candidates fall inside them. Their shapes come from public WDPA (D41).

### Explicitly out of scope (say so on a slide)

- Full-depth analysis of any region other than Maharashtra; other facility types.
- Onboarding a region live from a siting run, or publishing a pack without a
  human review. Onboarding is build-time work, executed by an admin. A pin
  outside every published pack gets "Request this region" and a global-data
  quick look, never a live onboarding (D5).
- Assigning roles to users. In the hackathon each signed-in user picks the admin
  view or the user view; production would use role-based access control (D39).
- Checking eco-sensitive zone shapes against gazette notices (D37).
- Spare grid capacity and outage history. Neither is public; every dossier lists
  "connection capacity to be confirmed with MSETCL" as open diligence.
- Land price, land title and acquisition feasibility.
- Geotechnical risk, landslides and sea-level rise.
- Any claim of regulatory or legal sufficiency.

---

## 4. Architecture

### Two layers, kept strictly separate

**Deterministic layer** — same answer every run, auditable, cheap:
- exclusion masking and buffer distances
- water-stress lookups (present and projected)
- hazard metrics (flood history, 2050 heat days)
- stage 1 rules, stage 2 Pareto comparison, sensitivity maths
- all spatial arithmetic












**Generative layer** — judgement, language, synthesis:
- interpreting policy text and resolving conflicts between state rules and NDC targets
- synthesising community concerns from unstructured sources
- weighing trade-offs that have no common unit
- drafting the commitment package and the siting memo
- explaining the recommendation

### Build time and run time (settled 2026-10-01)

The full picture, with diagrams, is in `architecture.md`; the reasons are in
`decisions.md`. In one paragraph: **the pack holds facts and reviewed
documents; run-time agents do the judgement** (D3). Earth Engine computes every
parcel's raw facts once, at build time, so a run makes no Earth Engine calls and
thresholds are applied at run time (D2). The agents answer brief-specific
questions that can't be precomputed: does documented supply cover *this* demand,
which obligations apply *here*, which concerns near *this* site and what must be
promised.

### Flow

```
brief                                            [1 model call + geocoding]
   -> find candidates: parcels in the circle     [code, pack]
   -> stage 1: hard rules on precomputed facts   [code, no LLM, no Earth Engine]
   -> stage 2: measured comparison, Pareto, rank, top N   [code]
   -> per shortlisted site, in its own session, ≤ 3 sites at once, in the background:
      water agent | policy agent | community agent   [parallel]
   -> review loop: adjudicator -> citation check (code) -> critic   [max 2 revisions]
   -> human decision                            [required]
   -> siting memo (verdicts + commitments + citations)
```

### Agents and why each exists

The siting pipeline has five model agents, arranged by three ADK workflow agents
that are fixed code. The order of work is decided in code; only the judgement
steps use a model. (Onboarding has its own two agents, counted separately; see
"Region onboarding" below.)

```
site_pipeline      SequentialAgent (code)
├── research       ParallelAgent (code)
│   ├── water        LlmAgent
│   ├── policy       LlmAgent
│   └── community    LlmAgent
└── review         LoopAgent (code, max 3 iterations)
    ├── adjudicator     LlmAgent (revises using the objections; may consult a specialist, D25)
    ├── citation_check  code step, no model (D26)
    └── critic          LlmAgent, Gemini Pro (ends the loop when satisfied)
```

The test for every agent: if it could be deleted and its instructions merged
into another with no loss, merge it. Each one below passes because it has
different sources, different rules and its own evaluation. It is *not* because
of "different modalities": policy and community both read text.

| Agent | Job | Works on |
|---|---|---|
| Water | Does water supply cover demand through 2050 under the chosen cooling approach? Where would the water actually come from? With closed-loop cooling, notes the extra electricity and the water used by nearby thermal plants | Stress and heat numbers via MCP tools, plus water-supply documents: city allocations, industrial-estate supply, recycled water, groundwater status |
| Policy | Which rules bind this site; conflicts between state policy and NDC; enacted vs draft; how renewable power can be bought; what the forest and eco-sensitive-zone flags require | Policy store with citations, including power documents: regulator orders, open-access rules, the state transmission plan |
| Community | Concerns per site, each sourced; conflicting evidence flagged | SEAC minutes, nearby hearings, municipal records, news, in English and Marathi (original passage plus translation) |
| Adjudicator | Verdict (advance / conditional / do not advance) and commitment package; revises on critic objections | Outputs of the three above |
| Critic | Reject unsupported claims and force revision | The adjudicator's draft + evidence |

**Not agents:** brief parsing, the lens summary, the "why not?" explanation, and
the small formatting step after each specialist and after the adjudicator (it
turns findings into the record's structured lists, with no tools) are single
model calls. `citation_check` is code. Don't count them as agents anywhere.
Every agent in depth, with instruction outlines, guards, budgets and evaluation:
`agents.md`.

**Why the run-time agents aren't cosmetic** (D3, D25–D29): their inputs depend
on the brief (`water_demand`, district-filtered search, the go-live year); their
verdict can overturn the code's ranking, and both are shown; code checks every
citation and number before the critic judges meaning; the adjudicator can ask a
specialist a follow-up when evidence is missing; "no evidence found" becomes an
open question and a `region_gaps` record the next onboarding run searches; a
labelled live check catches anything newer than the pack; four evaluations test
all of it (brief sensitivity, critic on/off, single agent vs specialists, search
off).

**Dropped:** a separate "hydrology" agent (it only restated numbers code had
computed) and a separate "reviser" (the adjudicator revises instead).

**Critic checks:** every claim traceable to a cited passage; no hard exclusion
missed; the 2050 projection actually used, not just today's stress; each proposed
commitment answers a concern the community agent actually found; conflicting
evidence flagged rather than silently resolved; every `water_supply` source
marked `documented` has a URL, and the verdict doesn't rely on `assumed` or
`missing` sources without saying so; nothing rests only on unreviewed live
items. (Whether a cited passage exists, quotes match and numbers match tool
output is checked first, in code.)

### Region onboarding (build time)

A separate system that produces region packs. Full design: `onboarding.md`.

```
Cloud Run Job `onboard`   (no URL; runs to completion; own service account)
  0 define (human) → 1 scout (agent) → [human ✓ recipe]
  → 2 boundary → 3 global coverage → 4 protected areas → 5 zones → 6 grid   (code adapters)
  → 7 documents (agent) → 8 parcels (code) → 9 parcel facts (9a Earth Engine exports, 9b local joins)
  → 10 map layers (code, H3) → 11 rules (human) → 12 validate (code)
  → [human ✓ pack] → 13 publish (code)
```

- **Same stages everywhere; the recipe differs.** `regions/<name>/recipe.yaml`
  picks an adapter per stage (e.g. protected areas from OpenStreetMap in India,
  WDPA elsewhere). A new kind of source means a new adapter, not a new pipeline.
- **Onboarding agents:** *scout* (which sources exist in this jurisdiction →
  draft recipe) and *document collector* (works through a query plan built by
  code, corpus × district × language: find, fetch, classify documents; also
  lists named projects for `precedents.csv`). The candidate finder was dropped
  on 2026-10-01: parcels come from code (D1, D6). Single calls, not agents: the
  table *extractor* and the *source-support check*. In depth: `agents.md` §3.
- **Data at state scale without timeouts or quota trouble** (D22, D23,
  `pack-build.md`): OpenStreetMap comes from one downloaded Geofabrik
  extract, clipped and filtered with `osmium`; no Overpass in any stage. Earth
  Engine computes about six region surfaces in batch, each measured on a pilot
  district and capped by `ee_budget_eecu_hours` in the recipe (Maharashtra ~40,
  4% of the Contributor tier's monthly 1,000), cached by content hash; code joins
  parcels to them locally.
- **Build-time work is visible at run time** (D24): `build_report.json` feeds a
  "How this region was built" drawer, the Pipeline's first step, and a
  provenance chain on every citation (found by, with which search, approved by,
  when).
- **Same invariants as siting:** the model never produces coordinates (code
  geocodes); every item has a URL; named company projects are never candidates;
  fetched pages are data, never instructions; drafts are labelled as drafts.
- **Nothing publishes without a human:** checkpoint A approves the recipe,
  checkpoint B reviews the draft pack (`REVIEW.md` is the approval record).
- **The siting app only reads published packs** (hackathon exception: judge-built
  draft packs, labelled draft, D44) and never triggers onboarding:
  a user can only request a region, and an admin executes onboarding runs (D5).
  The admin view lists the region requests users have made, and an admin can
  start a build from one. Regions without a pack get global layers only,
  labelled as such.
- **Hackathon: every signed-in user may use both flows.** We can't assign roles
  to judges we don't know, so after sign-in each user picks the admin view or
  the user view (D39). In the admin view they start a region build from a state
  and country, limited per user per day, and see every build (D34, D36).
  Maharashtra is the one finished pack; a judge-started region is data in Cloud
  Storage (D35). In production, role-based access control decides.

### Product flow (what the user sees)

Brief first, map at the centre, agents shown as visible work. Not map-first
exploration, not chat-first, not a bare form. Four run-time screens (revised 2026-10-01;
mockup canvas: (kept privately by the team) per-screen data
contract: `screens.md`). The opening JAPAC view and a public sample run still
come first, so judges see a working product. A fifth screen, Build, is the admin
view for region builds (D31). In the demo a post-login page lets every user pick
the admin view or the user view (D39).

| # | Screen | Question it answers | What runs |
|---|---|---|---|
| 1 | Brief | What do you need? | Gemini Flash, structured output → chips tagged from you / you answered / default / fixed; the chat asks for anything required that's missing; map with pin, circle and live candidate count |
| 2 | Pipeline | What's happening? | A CI-style pipeline graph (AI review opened into the parallel specialists and the adjudicator ⇄ auditor loop), each node filtering the activity log; the funnel; the full trace, always shown; live by polling |
| 3 | Workspace | What survives, and why? | Funnel filter (all · pass rules · trade-off set · shortlist), map layers, grouped list with reasons and compare checkboxes; the dossier as a resizable column (summary lens, spider graph, collapsible sections) |
| 4 | Decide | Which one, on what terms? | Compare up to 3, with a spider graph of measured factors and a comparison table; "why this rank?" (sensitivity in code, explained by Gemini); your decision, separate from the AI verdict; memo for Advance and Conditional |

Chat exists only as scoped questions about the run, answered from its records
("Ask about this run", a stretch feature, D18).

### Decision model

1. **Hard feasibility** (code): pass/fail rules; a failure eliminates the site and
   records the rule and value. Only rules written in `rules.yaml` live here. A
   policy prohibition becomes a stage-1 rule once someone codifies it there;
   until then it's the policy agent's job in stage 3.
2. **Resilience** (code): compare survivors on measured quantities; drop only
   Pareto-dominated sites; order the rest by the brief's stated priorities.
3. **Readiness** (agents + critic + human): verdict **Advance / Conditional / Do
   not advance** with reasons, evidence confidence and open diligence. No score.

The model explains the maths; it never does the maths.

---

## 5. Data

| Source | Use | Notes |
|---|---|---|
| `WCMC/WDPA/current/polygons` (Earth Engine) | Protected-area exclusions: **international designations only** (Ramsar, World Heritage, Biosphere) | 200k+ areas worldwide, monthly updates. **VERIFIED 2026-09-21:** India restricts ~900 national protected areas from the public WDPA release, and Earth Engine carries the public one. For India it holds 54 Ramsar + 8 World Heritage + 1 Biosphere polygons (and 27 points), no national parks or sanctuaries. Won't fix itself. Status filter must include `Inscribed` (World Heritage) as well as `Designated` and `Established`. **Changed, VERIFIED 2026-10-15:** public WDPA now also holds India's recorded forest land, about 46,000 Reserve and Protected Forest polygons touching Maharashtra, plus eco-sensitive areas (draft Western Ghats, Dahanu, Matheran, Mahabaleshwar-Panchgani, Sawantwadi-Dodamarg) and Biodiversity Heritage Sites. It has no Ramsar polygon in Maharashtra any more and still no national parks or sanctuaries. Rule R1 therefore uses only the recipe's `wdpa_designations` (in Maharashtra: the Western Ghats World Heritage site); forest land and the other designations are recorded per parcel as raw facts (open questions #38, #39) |
| `WCMC/WDPA/current/points` (Earth Engine) | Flag only: "protected area nearby, boundary unknown" | A point can't decide "inside" |
| OpenStreetMap national parks and sanctuaries | **Protected-area exclusions for India** | Extracted by `scripts/build_protected_areas.py` into `regions/<region>/protected_areas.geojson` (88 features for Maharashtra, data as of 2026-09-21), each with OSM ID, URL and retrieval date. Deterministic tag rule decides what counts (national park, IUCN class 1/2/4, or named sanctuary/national park/tiger reserve); zoos, catchments, corridors, reserved forests and unnamed shapes are ignored. Volunteer-mapped: screening grade, "verify with the forest department" on every hit. Uploaded to Earth Engine as a table asset (`scripts/upload_protected_areas.py`); until the asset exists the API sends the GeoJSON with each request (~20 s per lookup). Licence ODbL: credit "© OpenStreetMap contributors"; the extracted file stays ODbL. Use the main Overpass server: the kumi mirror returned older data. **From 7 Oct** onboarding stage 4 rebuilds it from the OpenStreetMap extract with the same tag rule (D22); Overpass only for small checks. **Built 15 Oct:** 74 parks and sanctuaries within 25 km of the outline, 58 inside it. Parity with 21 Sep: every area in range kept; the 20 "gone" were parks in neighbouring states that the old rectangle query swept in |
| OpenStreetMap eco-sensitive zones | **Eco-sensitive zone exclusion (rule R2), used as mapped** (hackathon, D37) | 9 shapes for Maharashtra today in `regions/maharashtra/esz/osm_esz_unverified.geojson`, from the 21 Sep script; stage 5 will rebuild them from the snapshot. Several are tagged "(Proposed)" although the zone is final (e.g. Sanjay Gandhi, final Dec 2016), so they may follow the draft. Not checked against the gazette notices, and the app says so. Screening against them is not built yet |
| `WRI/Aqueduct_Water_Risk/V4/baseline_annual` | Water stress today | Basin scale — screening only. **VERIFIED 2026-10-15:** "No Data" polygons (value −9999) overlap real basins in places, Airoli included; stage 9b skips them and reads the real basin underneath. The 2050 dataset uses coarser basins (70 over Maharashtra against 181), so each is joined by location, not by basin id |
| `WRI/Aqueduct_Water_Risk/V4/future_annual` | Projected stress 2030/2050/2080 | **Centrepiece.** Use 2050. **VERIFIED columns:** `bau50_ws_x_r` (raw ratio), `_s` score, `_c` category, `_l` label; `bau`/`opt`/`pes` = scenario, `30`/`50`/`80` = year, `ws` = water stress. Baseline uses `bws_raw` / `bws_label`. Category labels are formatted differently between the two datasets, so compare raw values, never label strings |
| Ramsar wetlands | Wetland exclusions | In WDPA for India: 75 features (54 polygons + 21 points), including Thane Creek, Nandur Madhameshwar and Lonar in Maharashtra. **UNVERIFIED:** completeness against India's full Ramsar list. Point-only sites need RSIS boundaries to decide "inside" |
| `GLOBAL_FLOOD_DB/MODIS_EVENTS/V1` (Earth Engine) | Flood history: hard-rule threshold decided after counting (§3) | 913 mapped flood events, 2000–2018, 250 m, from optical satellite imagery. Can over-exclude creek-side land, but monsoon cloud can also hide floods, and it misses short urban flash floods. Test against known flood-prone sites. **Check whether the July 2005 Mumbai event is in it** before saying so anywhere |
| JRC Global Surface Water (Earth Engine) | Separates permanent water from flood water | Used with the flood database, not on its own |
| `NASA/GDDP-CMIP6` (Earth Engine) | Heat today and 2050: shown, never compared (D45) | Daily max temperature, ~25 km. **Built 17 Oct (stage 9a, D46):** six models (ACCESS-CM2, EC-Earth3, GFDL-ESM4, MIROC6, MPI-ESM1-2-HR, MRI-ESM2-0; IITM-ESM has no daily maximum in Earth Engine), modelled 1995-2014 and 2045-2055, days and degree-days above 27, 29.4 and 32 °C. **VERIFIED 2026-10-17:** Earth Engine's copy has ssp245 and ssp585 but **no ssp370**; 2050 uses ssp245, the nearer match to Aqueduct's SSP3-RCP7.0 by 2050 (IPCC AR6: 2.0, 2.1 and 2.4 °C of warming for ssp245, ssp370, ssp585), ssp585 kept as the alternative. Days above 29.4 °C saturate (872 of 1,392 parcels at 330+ by 2050), so 32 °C is shown by default |
| Cyclone tracks (e.g. IBTrACS) | Cyclone exposure | **UNVERIFIED** in Earth Engine; may need loading. Optional |
| India seismic zone map (BIS IS 1893) | Seismic zone shown per site | **UNVERIFIED** source for boundaries. A displayed fact only |
| `ESA/WorldCover/v200` (Earth Engine) | Mangroves (class 95): hard rule with 50 m buffer. Tree cover (class 10): forest flag | 10 m, 2021. Mangrove class only moderately accurate: "excluded, verify on the ground". The Maharashtra Mangrove Cell's mapping may be more authoritative (**UNVERIFIED**, open question #18) |
| Eco-sensitive zone notifications (gazette) | **Not used for shapes** (hackathon, D37). May be collected as policy documents for the policy agent to cite | The official boundaries, published as maps and annexures, not map files. Not traced, and not used to check the OpenStreetMap shapes |
| MSETCL "Final Cluster data" PDF | **Do not use for grid distance** | It lists indicative capacity for *generators to inject power* at ~60 renewable-energy substations (2022), with no guarantee of connection. It is not a list of all 220/400 kV substations and says nothing about load. Never show its capacity column |
| OpenStreetMap `power=substation` (with `voltage` tags) | Distance to nearest 220/400 kV substation; count within 10 km | Primary source, from the onboarding run's OpenStreetMap extract (D22). Spot-check completeness around MMR against the STU plan's appendices. Mark gaps and approximate locations. **Built 15 Oct:** 348 substations of 220 kV and above inside the outline (66 at 400 kV+), 46 more within 25 km across the border. 953 substations in Maharashtra have no voltage tag and are not counted: a known gap |
| Geofabrik OpenStreetMap extract | Every OpenStreetMap-derived layer: boundary, districts, protected areas, substations, parcels | `asia/india-latest.osm.pbf`, 1.71 GB, rebuilt daily. **VERIFIED 2026-10-11:** the western-zone extract (~220 MB) is not enough, because it lacks 1 of the 1,007 border lines of Maharashtra's boundary relation, so the outline can't close. From the all-India file stage 2 gets a closed outline (308,170 km² against the official 307,713) and 36 districts. Read with pyosmium (D32). Snapshot date and hash recorded in the pack. ODbL |
| Maharashtra STU transmission plan 2024–34 | Planned substations and lines by year: "grid ready by go-live?"; its appendices list existing substations by zone, to cross-check OpenStreetMap | Extract once to CSV; geocode where only a town is given and mark it approximate. Also goes to the policy store as a document |
| `WRI/GPPD/power_plants` (Earth Engine) | Nearby power plants by fuel: shown, not scored | Frozen at v1.3 (2021). Say so |
| Subsea cable landing stations (hand-compiled list) | Distance to nearest landing: shown, not scored | About 26 in India, mostly Mumbai and Chennai; Visakhapatnam emerging. Cite sources for the list |
| Power documents | Policy agent: renewable procurement route, grid plans | Green Energy Open Access Rules 2022; MERC orders incl. the 400/220 kV Ambernath substation for ~3 GW of data-centre load; state renewable policy |
| CGWA groundwater categories (India) | Block-level groundwater status | **Candidate:** finer than Aqueduct basins. Check whether block boundaries are obtainable |
| India NDC 2031–35 + state policies | Policy reasoning | Into Vertex AI Search. Tag drafts and announcements as *not enacted* |
| Water-supply documents (owner: A) | Water agent: where the water would come from | City water allocations and supply plans, MIDC water terms, recycled/treated-water availability, groundwater status. Own Vertex AI Search store. Keep a link per item |
| SEAC/SEIAA minutes, PARIVESH, municipal records, local news | Community concern records | Data centres usually enter clearance as building projects, generally without public hearings. SEAC minutes and hearings of *nearby* industrial projects are the real sources. Keep a link per item |

**The 2050 argument:** a data centre is a 25–40 year asset. Siting against
today's water stress is the naive analysis everyone does; siting against
projected 2050 stress across its operating life is the sophisticated one. A site
comfortable now and severely stressed by 2050 is a stranded asset. The demo turns
on catching one.

**Licensing:** WDPA and Earth Engine both carry non-commercial terms. Record them
in the README and describe this as a prototype.

---

## 6. Stack

| Layer | Choice | Why |
|---|---|---|
| Models | Gemini 3.8 Flash default; 3.1 Pro for critic and final synthesis | Current Flash beats last-gen Pro; reserve Pro for judgement |
| Agents | ADK (Python) | Code-first, sub-agents, loop orchestration, `adk web` traces |
| Tools | Custom MCP server wrapping the spatial functions | Real boundary between agents and map data; defensible on a slide |
| Retrieval | Vertex AI Search | Fastest path to citable grounding |
| Geospatial | Earth Engine (build time; the quick look only at run time) | Where the layers already live. Batch exports of region surfaces, piloted, budget-capped and cached (D23); parcels joined in code with shapely and rasterio |
| Runtime | **Cloud Run** | Competition requires Cloud Run or Firebase |
| Onboarding | **Cloud Run Job** `onboard`, same image as the API, entry point `python -m onboarding.run`, 8 GiB / 4 CPU, `osmium-tool` in the image | Batch work that runs for hours and stops; pay only while running |
| Region packs | Git (`regions/<name>/`) for pack files; private Cloud Storage for raw documents and run drafts | Reviewable diffs and history; don't republish others' documents |
| State | Firestore | Cloud Run scales to zero and loses memory |
| Front end | React + Vite + TypeScript on Firebase Hosting; Firebase JS SDK for sign-in and live reads (`onSnapshot`) | Four screens with live data need components; Hosting is required anyway |
| One origin | Firebase Hosting rewrites `/api/**` to the `siting-api` Cloud Run service | No CORS; one URL for judges. The rewrite times out at 60 s, so long work runs in the background |
| Sign-in | Firebase Authentication: anonymous for the user flow, Google for region builds (D47); the API verifies the ID token | No login to run a brief (judges reach the app at once); Google sign-in to build a region; the sample run is public and read-only |
| Background review | AI review runs as a background task on `siting-api` with CPU always allocated (`--no-cpu-throttling`), min 1 instance, timeout 900 s, ≤ 3 sites at once | Without it, Cloud Run throttles CPU after the `202` and the review stalls. Cloud Tasks is the scale path, not needed now |
| Map rendering | Google Maps vector map + deck.gl (`GoogleMapsOverlay`, overlaid: deck.gl draws in its own canvas over the map (interleaved mode blanked the map in testing, 17 Oct)) | Official Google pairing; 3D extruded hexagon columns for water and heat that sit correctly among buildings and labels. Not three.js: no need to rebuild map projection |
| Site fly-over (optional) | Photorealistic 3D Maps (`Map3DElement`) | Only if coverage exists at our sites. Unconfirmed for Indian cities |

**Motion budget** (changed 17 Oct, D48): the **Equilibrium scene**, an interactive
isometric data centre in a garden that greys under load and turns green again as
the load eases, in full on the landing page and, on Pipeline while the agents work, in a
popup behind a "Try it out while you wait" button (18 Oct; illustration, never tied to a
run's results). On the landing
page its sky spans the whole page (a sun and moon crossing it, night with a street
light over each heading, birds and butterflies by day), and the story sections' pictures
zoom in and out with the scroll (18 Oct). On the map:
the 2050 columns rising when switching from today to 2050, and a camera flight
between the JAPAC view and a region. Besides these, only the funnel counts ticking
down and the auditor's correction move. Everything else stays calm.

**Build-time tools (not part of the product):**
- Design skills for the coding agent: **Impeccable** (design system, consistency)
  and **Emil Kowalski's design-engineering skill** (reviewing animations). Not Taste
  Skill: it leans to landing pages, and stacking skills gives
  the agent conflicting instructions. Keep one `DESIGN.md` that reuses the blueprint's
  palette and fonts, so the product, blueprint and deck share one identity.
- **Playwright**: scripted end-to-end test of the demo path on the deployed URL,
  and scripted 1080p recording of demo footage, so retakes cost nothing.
- **brag** (HyperFrames): optional 20–30 s teaser or background footage for the
  architecture segment. Never the judged demo: it reads code, not the live app,
  and adds music under narration.
- AI Studio for prompt experiments; Antigravity as the IDE. Figma is optional.

**Do not build:** Terraform, microservice decomposition, elaborate IAM. Zero
judged weight in this competition. One line in the deck at most. *Deliberate
exceptions:* the MCP geo server (the boundary is the point) and the onboarding
job (different lifecycle, users and runtime from the API). Each has its own
service account because they need different rights, not for IAM's sake.

---

## 7. The site record

The contract between the two halves of the work. Agree it before writing code;
change it deliberately.

```jsonc
{
  "id": "string",
  "name": "string",
  "lat": 0.0, "lon": 0.0,
  "source": "url or citation for why this is a candidate",

  "exclusions": {
    "passed": true,
    "protected_area": { "inside": false, "nearest_km": 0.0, "name": "string" },
    "checks": [ { "rule": "string", "passed": true, "value": 0.0, "unit": "km" } ]
  },

  "water": {
    "baseline_stress": 0.0,
    "projected_2050": 0.0,
    "basin": "string",
    "scale_caveat": "basin-level; screening only"
  },

  "hazards": {
    "flood_history": false,
    "flood_events": 0,
    "heat_days_now": 0,
    "heat_days_2050": 0,
    "heat_threshold_c": 32,
    "cyclone_tracks_nearby": null
  },

  "power": {
    "nearest_ehv_km": 0.0,
    "ehv_within_10km": 0,
    "planned_ehv_by_online_year": false,
    "grid_capacity": "unconfirmed — confirm with MSETCL"
  },

  "flags": ["tree_cover", "near_protected_area_no_notified_esz"],

  "facts": {
    "seismic_zone": null,
    "cable_landing_km": 0.0,
    "nearby_generation_mw": { "coal": 0, "gas": 0, "solar": 0, "wind": 0, "hydro": 0 }
  },

  "resilience": {
    "metrics": { "water_baseline": 0.0, "water_2050": 0.0, "heat_days_2050": 0, "nearest_ehv_km": 0.0, "ehv_within_10km": 0 },
    "dominated_by": ["site_id"],
    "scenario": { "cooling": "evaporative | hybrid | closed_loop", "water_source": "municipal | recycled" }
  },

  "water_supply": [ { "source": "string", "status": "documented | assumed | missing", "claim": "string", "url": "string" } ],

  "policy": [ { "claim": "string", "document": "string", "clause": "string", "url": "string", "status": "enacted | draft | announced", "reviewed": true } ],
  "concerns": [ { "id": "c1", "concern": "string", "evidence": "string", "url": "string", "reviewed": true } ],
  "commitments": [ { "commitment": "string", "answers_concern": "c1", "cost_note": "string" } ],
  "conflicts": [ { "topic": "string", "values": ["string"], "sources": ["url"] } ],

  "verdict": "advance | conditional | do_not_advance",
  "verdict_reasons": ["string"],
  "confidence": "low | medium | high",
  "open_questions": ["string"],

  "provenance": { "run_id": "string", "computed_at": "iso8601", "datasets": {}, "models": {}, "critic_rounds": 0, "synthetic": false }
}
```

Changed 2026-09-18: the weighted `score` was replaced by `resilience`
(deterministic, stage 2) and `verdict` / `confidence` / `open_questions` (stage 3).
Added `conflicts`, and `status` on policy claims. Later the same day: added
`water_supply` (written by the water agent) and a two-part `scenario`.
Changed 2026-10-07: `reviewed` on `policy` and `concerns` entries; `false` only
for items the live check found after the pack was built (D28).
Changed 2026-09-19: added `power`, `flags` and `facts`; `seismic_zone` moved
from `hazards` to `facts` because it is shown, not scored.

**In a run** (added 2026-10-01): each site record is stored at
`runs/{runId}/sites/{siteId}` with a few run fields beside it: `parcel_id`,
`area_ha`, `district`, `estate`, `funnel_state` (excluded | dropped | tradeoff |
shortlist), `rank`, and `review` (status, critic rounds). `source` is the
parcel's OpenStreetMap URL. `exclusions.checks` holds **every** rule's result,
not just the first failure (D8). Full Firestore layout: `architecture.md`
§8.2.

Rules for the site record: deterministic fields are written only by
deterministic code. Agents read them and never overwrite them. `policy`,
`concerns` and `commitments` entries without a source are invalid, as are
`water_supply` entries marked `documented` without a URL.

### The brief

Parsed from the user's words by one Gemini call with this schema (build plan
step 5). It drives stage 1 and 2 parameters and the scenario controls. Anything
ambiguous stays `null` and becomes a `clarify` question; nothing is guessed.

```jsonc
{
  "region": "maharashtra",                    // which region pack
  "anchor": { "name": "Mumbai", "lat": 19.07, "lon": 72.88 } | null,
  "max_distance_km": 150 | null,              // from the anchor
  "capacity_mw": 200 | null,                  // IT load
  "online_year": 2029 | null,
  "horizon_year": 2050,                       // default: asset life → 2050
  "cooling": "evaporative | hybrid | closed_loop",          // no "compare" (18 Oct)
  "water_source": "municipal | recycled | compare",
  "no_potable_water_for_cooling": true | null,
  "max_grid_distance_km": null,               // optional stage-1 rule, only if stated
  "priorities": ["water_2050", "grid", "heat"] | null,  // stage-2 order; null = default (open question #6)
  "min_area_ha": 40 | null,                   // added 2026-10-01: land needed (parcel filter)
  "heat_threshold_c": 32,                     // added: one of the thresholds in assumptions.yaml (27, 29.4, 32; D46)
  "review_budget": 5,                         // added: how many sites the agents review (D7)
  "clarify": ["'near Mumbai': 100 or 150 km?"]
}
```

`anchor.lat`/`lon` are set by code (Geocoding API), never by the model. The API's
response also returns `field_sources` (user | answered | default | fixed) for the
chips. A suggested default becomes part of the brief only once the user accepts
it. Full model: `architecture.md` §9.

---

### The region pack

The contract between onboarding (which writes it) and the siting app (which
reads it). Full layout and field definitions: `onboarding.md` §3.

```
regions/<name>/
  region.yaml            status: draft | published · version · bbox · languages · camera · provenance
  recipe.yaml            adapter + parameters per stage (human-approved)
  approvals.yaml         who approved what, when, and the hash of the file approved (D33)
  rules.yaml             stage-1 rules and thresholds, each citing a source (human-written)
  boundary.geojson, protected_areas.geojson, esz/*.geojson (from OpenStreetMap, as mapped: D37)
  substations.csv, planned_substations.csv
  parcels.geojson        every industrial parcel: id, geometry, area_ha, district, estate,
                         osm_ids, source_url   (replaces candidates.csv, 2026-10-01)
  parcel_facts.json      raw measured values per parcel; no thresholds applied
  layers/*.json          H3 hexes [{h3, value}]: water today/2050, heat today/2050,
                         floods, ruled out
  assumptions.yaml       water-use factors per cooling approach, heat thresholds, each cited
  precedents.csv         named company projects: context only, never screened
  sources.yaml           every document: id, title, issuer, date, corpus, status,
                         found_query, found_on, approved_by, approved_on,
                         language, url, retrieved, sha256, gcs, licence, found_by, approved
  known_answers.yaml     test points; map_checked: true|false
  REVIEW.md              completed checklist = approval record
  build_report.json      how the pack was built: data dates, counts, Earth Engine compute,
                         agents' work, checkpoints, gaps (shown in the app, D24)
```

Rules: the siting app refuses a pack whose status isn't `published` (hackathon
exception, D44: a judge-built draft pack may be used, labelled draft). Documents
enter a corpus only through an approved `sources.yaml` entry. Parcels and
substations get coordinates from code (geocoding or map data), never from a
model. Raw documents stay in private Cloud Storage; the public repo holds URLs
and hashes. Pydantic models (`RegionConfig`, `Recipe`, `SourceEntry`, `Parcel`,
`ParcelFacts`) live in `app/models.py` next to `SiteRecord`.

---

## 8. Competition constraints that shape the product

Full detail in the playbook (see §11). What actually constrains design:

- **Must deploy on Cloud Run or Firebase.** Other clouds are not evaluated.
- **Must use Gemini/Gemma or an approved agentic platform.**
- **Fresh project only.** New repo, first commit inside the window.
- **Submission 18 Oct 2026** (we submit 17th). Registration: treat **4 Oct** as
  the deadline — the FAQ and homepage disagree.
- **Judging:** Technical Merit & Gen AI Implementation 40%, Problem Alignment &
  Impact 25%, Innovation & Creativity 25%, UX & Solution Design 10%.
- **Eligibility:** working professionals only (no students), 21+, JAPAC-based.
- Deliverables: deployed URL, video under 3 min, public GitHub repo, deck.

---

## 9. Open questions

| # | Question | Owner | Status |
|---|---|---|---|
| 1 | ~~Which state?~~ **Closed 2026-09-18: Maharashtra.** See §10. | A | closed |
| 2 | Is there a usable Ramsar boundary source? (test via WDPA filter first). If WDPA covers them, they're already excluded by the protected-area rule. If not, add "inside a Ramsar site" to stage 1 from RSIS boundaries. **Partly answered 2026-09-21:** WDPA holds India's Ramsar sites (75 features) but none of its national parks or sanctuaries; those now come from OpenStreetMap (§5). Still to do: check the Ramsar count against India's full list, and get boundaries for the 21 point-only Ramsar sites if any matter for Maharashtra | B | open |
| 3 | ~~Earth Engine access granted on our Cloud project?~~ **Closed 2026-09-20:** registered noncommercial, Contributor tier, eligibility to 20 Mar 2028. **New 2026-09-21:** the project's asset root doesn't exist yet (creating a folder fails), so the protected-area asset can't be uploaded. Try opening the Code Editor's Assets tab with the project selected. **2026-10-07:** no longer blocking: parcel facts are joined locally (D23); the land-cover export sends parcels inline in chunks if the asset still fails | B | open — assets |
| 4 | Does the hackathon provide cloud credits? | B | open |
| 5 | ~~How are the 25–40 candidate sites chosen, defensibly?~~ **Closed 2026-10-01 (D1):** every industrial-zoned parcel from OpenStreetMap plus estate boundaries, built at onboarding; a run takes the parcels inside the brief's circle with enough area. Named projects removed | A+B | closed |
| 6 | Stage 2 priority order: set by the user in the brief, or fixed? | A | open |
| 7 | Can we change the deployed app during judging (19 Oct–7 Nov)? | AB | open |
| 8 | Singapore visa lead time for Indian passport holders | AB | open |
| 9 | Will Maharashtra publish its data-centre SOP before 18 Oct? | A | watch |
| 10 | Can CGWA block-level groundwater categories be obtained with boundaries? | B | open |
| 11 | Competitor names from the reviews (e.g. "Civarea") — verify before citing any | A | open |
| 12 | ~~Flood rule: "any mapped flood" or "≥ 2 events"?~~ **Closed 2026-10-15 (team decision):** two or more mapped floods is rule R4; the flood count is a stage-2 measure. 39 of 1,393 parcels were flooded at least once, 22 twice or more | B | closed |
| 13 | Second region pack, if any, and when. Candidates: Johor (JAPAC breadth; most codifiable rules; Singapore jury knows it), Visakhapatnam (Google relevance; cyclone and connectivity come alive; never analyse Google's own Tarluvada campus), NSW Australia (water story). **Now a run of the onboarding job**, not a separate build; Johor first if time allows after the Maharashtra re-run | AB | later |
| 14 | Does photorealistic 3D coverage exist at our Maharashtra sites? | B | open |
| 15 | ~~What does MSETCL's "capacity" column measure?~~ **Answered 2026-09-19 (external review):** indicative capacity for *generators to inject power* at ~60 RE-cluster substations (2022), with no connection guarantee. Not a substation list; not load. Use OpenStreetMap for grid distance. We couldn't open the PDF ourselves (certificate error); the filename and headers match | B | closed |
| 16 | Which protected areas near MMR have notified eco-sensitive zones? **Partly answered (external review; verify each in the gazette):** Sanjay Gandhi NP (final, Dec 2016, 100 m–4 km); Thane Creek Flamingo Sanctuary (final, 2021, 0–3.89 km, reaching the Navi Mumbai mangroves); Tungareshwar (final, 2019); Tansa (final, 2019, 250 m–9 km); Karnala (final; confirm date and extent). Still to check: Phansad, Bhimashankar, Kalsubai-Harishchandragad. **Closed 2026-10-13 for the hackathon (D37):** zone shapes come from OpenStreetMap as mapped, with no gazette check | A | closed — hackathon |
| 17 | Trace the Sanjay Gandhi NP and Flamingo Sanctuary zone boundaries from the gazette into `regions/maharashtra/esz/` (~1 day). **Shortcut 2026-09-21:** OpenStreetMap already has shapes for both (tagged "(Proposed)") in `esz/osm_esz_unverified.geojson`. Check them against the gazette maps and annexures instead of tracing from scratch; edit only where they disagree. The Flamingo zone shape does not contain our Airoli test point, so check that area first: the demo relies on it. **Closed 2026-10-13 for the hackathon (D37):** not traced and not checked; the shapes are used as mapped and labelled so | B | closed — hackathon |
| 18 | Is the Maharashtra Mangrove Cell's mangrove map obtainable, and better than WorldCover? | A | open |
| 19 | ~~Heat measure: do days above 29.4 °C saturate around MMR?~~ **Closed 2026-10-17 (D45, D46):** they do (872 of 1,392 parcels at 330+ days by 2050). Heat is shown, never compared; 2050 uses ssp245, shown at 32 °C by default | B | closed |
| 20 | Is the July 2005 Mumbai flood in the Global Flood Database? Decides whether the video can say our data shows it | B | open |
| 21 | Web search for onboarding agents: does ADK's built-in `google_search` work alongside custom tools in our ADK version, and are its result links redirects that must be resolved to the real source URL? **Partly answered 2026-10-07:** ADK 1.16+ allows it with `GoogleSearchTool(bypass_multi_tools_limit=True)`; we use our own `web_search` function tool instead, so code resolves the links. Still **UNVERIFIED**: the redirect format, and what must be shown on screen when grounded results are displayed (D28) | A | open |
| 22 | Boundary source per region: OpenStreetMap admin relation or geoBoundaries? Maharashtra's official outline may differ in disputed areas; decide and record per recipe | B | open |
| 23 | Onboarding must-find list for Maharashtra (the recall eval), written *before* the first full run. Draft in `onboarding.md` §10 | A | open |
| 24 | ~~"Drop a pin"?~~ **Closed 2026-10-01 (D1, D5):** yes. The pin sets the search circle anywhere inside a published pack; outside every pack the app offers a region request and a global quick look | AB | closed |
| 25 | Which documents may be committed to the public repo? Default: none; URLs and hashes only, raw files in private Cloud Storage. Check any exceptions (e.g. clearly public-domain government orders) | A | open |
| 26 | ~~How many industrial parcels does Maharashtra have after merging and the area floor?~~ **Closed 2026-10-15:** 1,393 parcels of 5 ha or more, merged from 3,214 mapped shapes; median 18 ha, 390 of 40 ha or more, 175 of 100 ha or more. Thane, Pune and Raigad have the most | B | closed |
| 27 | Which 10–20 documents go in the first corpus for the 4 Oct run? | A | open — 1 Oct |
| 28 | Water-use factors per cooling approach, with sources, for the `water_demand` tool (`assumptions.yaml`) | A | open — 1 Oct |
| 29 | ~~Firestore location: already chosen?~~ **Closed 2026-10-15:** the `(default)` database was created in `asia-south1` (Mumbai), native mode, next to Cloud Run. The location is permanent | B | closed |
| 30 | ~~Does Geofabrik's western India extract cover all of Maharashtra?~~ **Closed 2026-10-11 (D32):** no; the recipe uses the all-India file | B | closed |
| 31 | Measured Earth Engine compute per export on the pilot district, scaled to the state (fills the budget table, `pack-build.md` §3.4) | B | open — stage 9a |
| 32 | ~~Hackathon (D34): is the per-user daily limit on region builds 1 or 2? Project-wide cap, builds at once?~~ **Closed 2026-10-17 (D42):** per user per day 2 region builds and 5 siting runs; across everyone 6 builds a day, 2 running at once | B | closed |
| 33 | ~~Hackathon (D34): who signs checkpoints A and B on a judge-started build?~~ **Closed 2026-10-17 (D43):** the judge signs A (the recipe) and B (the documents found); the pack stays draft, "approved by this judge, not reviewed by the team" | AB | closed |
| 34 | ~~Hackathon (D34): how far does a judge-started build get in a demo?~~ **Closed 2026-10-17 (D43):** end to end, both build-time agents (scout, document collector) included | AB | closed |
| 35 | ~~Hackathon (D35): may a siting run use a judge-built pack, or only Maharashtra's?~~ **Closed 2026-10-17 (D44):** yes, labelled draft | AB | closed |
| 36 | ~~Hackathon: is every signed-in user an admin, or is there an allowlist?~~ **Closed 2026-10-13 (D34, D39):** no allowlist and no roles in the demo; every signed-in user picks the admin view or the user view. Production uses role-based access control | AB | closed |
| 37 | ~~Does the admin view list the region requests users have made, so an admin can start a build from one?~~ **Closed 2026-10-15:** yes (D5, D34) | AB | closed |
| 38 | ~~Recorded forest land (WDPA Reserve and Protected Forests): exclude a parcel at screening, or flag it for the policy agent?~~ **Closed 2026-10-15 (D40):** a flag for the policy agent, never an exclusion. 189 of 1,393 parcels overlap it, including long-established estate plots (94% of a 22 ha parcel at Airoli lies in a 1927 Reserve Forest) | AB | closed |
| 39 | ~~WDPA's eco-sensitive areas (draft Western Ghats, Dahanu, Matheran, Mahabaleshwar-Panchgani, Sawantwadi-Dodamarg): use them as the flags planned in §3?~~ **Closed 2026-10-15 (D41):** yes, flags, never exclusions; the Western Ghats one labelled a draft whose village list decides | AB | closed |

---

## 10. Decision log

Append here; never rewrite history. Format: date — decision — why.

**What holds now is the newest entry on a subject.** One older entry is
overturned for the hackathon by the 13 Oct entry and is kept only as history:
19 Sep (zone boundaries traced by hand from the gazette). The 22 Sep and 1 Oct
entries on onboarding still stand: a user only requests a region, and an admin
executes onboarding.

- **2026-09-14** — Chose siting over the earlier "policy copilot" framing. The
  copilot had a reader; siting has a buyer making a decision with money at stake.
- **2026-09-14** — Community component reframed from protest-risk prediction to
  concern mapping plus commitments. Avoiding opposition is not achievable and not
  defensible; earning consent is both.
- **2026-09-14** — Deterministic/generative split adopted as an invariant.
- **2026-09-15** — Role split: A = agents and evidence, B = map data and app.
  Meeting at the site record above.
- **2026-09-18 (proposed — confirm)** — Product flow: brief first, map as the
  workspace, agents as visible work, dossier as the output. Map-first reads as a
  GIS viewer, chat-first as a wrapper, and a bare form hides the reasoning.
- **2026-09-18 (proposed — confirm)** — Three-stage decision model replaces the
  weighted score. Weights would be invented and would add quantities with no
  common unit; both external reviews flagged it.
- **2026-09-18 (proposed — confirm)** — Dossier fields added: verdict,
  confidence, open questions, evidence conflicts. Uncertainty is part of the
  output, consistent with "screening, not certification".
- **2026-09-18** — Policy corpus cites India's NDC 2031–35 (submitted April 2026),
  not the earlier NDC.
- **2026-09-18** — Community sources re-scoped. Data centres rarely get public
  hearings; use SEAC minutes, hearings of nearby projects, municipal records and
  news.
- **2026-09-18** — Map shows one layer at a time plus a "ruled out" union of hard
  rules. No combined suitability colour: it would need weights. No community
  layer: it would amount to a protest map.
- **2026-09-18** — Hazards brought into scope: flood history as a hard rule, 2050
  heat days as a stage-2 factor (ties heat to cooling water), cyclone optional,
  seismic zone as a displayed fact.
- **2026-09-18** — Hydrology agent replaced by a Water agent that reasons over
  supply documents as well as numbers. The old one only restated computed
  numbers. Separate reviser dropped; the adjudicator revises in the loop.
  Brief, lens and "why not?" are single model calls, not agents.
- **2026-09-18** — The team confirmed the three entries above marked "proposed":
  product flow, three-stage decision model, dossier fields.
- **2026-09-18** — **Main region: Maharashtra** (MMR and hinterland). It's
  India's largest data-centre hub, it has the best-documented real evidence
  (Thane), and its draft data-centre SOP lets us show policy uncertainty as a
  labelled scenario. Other regions deferred; none committed.
- **2026-09-18** — Region-pack architecture from day one, plus a JAPAC-wide
  opening view. The jury judges "regional or local" by whether the system is
  built to travel, not by how many thin regions it shows.
- **2026-09-18** — Flood hard rule not fixed in advance: count events across all
  candidates first. Mapped floods can over-exclude creek-side land and miss urban
  flash floods.
- **2026-09-18** — Two scenario controls: cooling approach and water source.
  Recycled water matches Maharashtra's anticipated SOP.
- **2026-09-18** — Added `water_supply` to the site record, and a water-supply
  document corpus (owner A). Without them the water agent's findings had nowhere
  to go.
- **2026-09-18** — Map rendering: Google vector map + deck.gl. Build-time tools:
  Impeccable and Emil Kowalski's skill, Playwright for testing and recording,
  brag only for an optional teaser.
- **2026-09-19** — Checks reorganised as five plain questions (allowed, safe,
  water, power, neighbours), used the same way in the product, dossier and pitch.
  The list was growing; this keeps it explainable in one breath.
- **2026-09-19** — Power added: grid distance, redundancy, planned upgrades
  (stage 2); procurement route and backup (policy agent). It had been wrongly
  left out as "can't model capacity"; capacity itself stays open diligence.
- **2026-09-19** — Mangrove 50 m buffer added as a hard rule (Bombay High Court,
  2018). It was missed, and it's the most MMR-specific legal constraint.
- **2026-09-19** — Protected-area buffers based on eco-sensitive-zone rules
  (notified zones exclude; otherwise a flag), not an invented distance. Tree
  cover is a flag for forest clearance, not an exclusion.
- **2026-09-19** — Shown-not-scored facts: seismic zone, cable-landing distance,
  nearby power plants. Marathi sources added to community evidence.
- **2026-09-19** — Deliberately not added: air quality, airport/defence zones
  (open diligence only), a separate power agent, more scenario controls.
- **2026-09-19** — Visakhapatnam (Google's ~1 GW AI hub) noted as deck context
  and as a candidate second region. Never analyse Google's own campus.
- **2026-09-19 (external review)** — Grid distance comes from OpenStreetMap
  substations, cross-checked with the STU plan. The MSETCL PDF we had linked
  lists generator-injection capacity at ~60 substations; using it would have
  given wrong distances.
- **2026-09-19 (external review)** — Excluding sites inside a notified
  eco-sensitive zone is stated as a conservative screening choice, because the
  zones regulate construction rather than ban it. Boundaries will be traced by
  hand from the gazette. Western Ghats (draft), Dahanu and Matheran are flags,
  not scenario controls.
- **2026-09-19 (external review)** — Heat uses ssp370 to match Aqueduct's
  business-as-usual scenario; the heat metric is decided after counting.
- **2026-09-19 (external review)** — Agents that search documents use a
  two-step pattern: a tool-using agent, then a small formatting step. ADK's
  output schema plus tools is unreliable, especially with Vertex AI Search.
  Each shortlisted site runs in its own session.
- **2026-09-19 (external review)** — Candidates are open parcels and industrial
  areas only; named company projects are context, never analysed. Brief schema
  added to §7. US statistics labelled as US and sourced; two remain unsourced.
- **2026-09-21** — Tested Earth Engine on the deployed API (`/screen/point`).
  WDPA in Earth Engine has no Indian national parks or sanctuaries, only
  international designations (§5). The site check panel says so on screen (rule 6).
  The replacement source for stage 1 protected areas is undecided.
- **2026-09-21 (external review)** — Protected areas for India come from three
  sources, each shape carrying its source: OpenStreetMap parks and sanctuaries
  (extracted once into the region pack), WDPA international designations, and
  hand-traced official boundaries only where OpenStreetMap is missing or
  disagrees. The cause is structural (India restricts the public WDPA), so no
  waiting for a fix. "Inside" is an exact containment test, not distance zero.
- **2026-09-21 (external review)** — Known-answer tests
  (`tests/known_answers.yaml`) run after every data change and deploy. The WDPA
  gap survived because nothing checked an answer we already knew. Every point's
  expected answer must be checked on a real map, not against our own layer.
- **2026-09-22** — **Region onboarding becomes a pipeline, and Maharashtra is
  its first output.** Hand-collecting each region would make the product a
  Maharashtra demo with hard-coded data. A separate Cloud Run Job runs the same
  stages for every region; a per-region recipe picks the sources, since Johor's
  sources differ from Maharashtra's. Three onboarding agents (scout, document
  collector, candidate finder) do discovery; code builds layers, geocodes and
  validates; a human approves the recipe and the pack. The siting app only reads
  published packs and never triggers onboarding. The separate job is a
  deliberate exception to "no microservices": different users, lifecycle and
  runtime. Design in `onboarding.md`; build order in the build plan.
- **2026-09-22** — Region pack files live in git (reviewable, versioned, shipped
  with the app); raw documents stay in private Cloud Storage, with URL and hash
  in `sources.yaml`. Publishing a region means review, merge and redeploy.
- **2026-10-01** — Architecture settled after the screen mockups. Each decision,
  with its reason, is in `decisions.md` (D1–D21); the system, end to end,
  is in `architecture.md`. The ones that change earlier entries:
  - Candidates are every industrial parcel in the pack, not a 25–40 hand list;
    a run is a spatial query (D1). The candidate-finder agent is dropped;
    onboarding has two agents (D6).
  - Earth Engine runs once per parcel at build time; zero calls at run time;
    thresholds apply at run time (D2).
  - The pack holds facts and reviewed documents; the run-time agents do
    brief-specific judgement, so they aren't decoration (D3).
  - A pin outside every pack never triggers onboarding: region request plus a
    global quick look (D5). Onboarding stays one Cloud Run Job with two human
    checkpoints (D4).
  - The agents review the top N of the trade-off set, N in the brief (D7).
  - Background review on Cloud Run with CPU always allocated (D11); search tools
    are our own wrappers over Vertex AI Search (D12); plain Python tools first,
    MCP second (D13).
  - Screens: Brief, Pipeline, Workspace (with the dossier popup), Decide. AI
    verdict and human decision are separate; memo for Advance and Conditional
    (D14). Radar only on Compare, measured factors only (D15).
  - Front end React + Vite on Firebase Hosting with a `/api` rewrite; Google
    sign-in; public read-only sample run (D19–D21).
- **2026-10-07** — Full pack creation at build time stays, made safe at state
  scale, and the agents made explicit and demonstrably useful (D22–D29 in
  `decisions.md`; `pack-build.md`, `agents.md`). Supersedes the
  1 Oct "tile-by-tile Overpass" and "Earth Engine once per parcel" details:
  - OpenStreetMap from one downloaded Geofabrik extract, clipped and filtered
    with `osmium`; no Overpass in any stage (D22). Statewide Overpass queries
    time out, and tiles cut polygons and mix data dates.
  - Earth Engine computes about six region surfaces in batch, each measured on a
    pilot district and capped by a budget in the recipe, cached by hash; code
    joins parcels locally (D23). Cost depends on area, not parcels or runs.
  - Build-time agents documented in full; their work shown in the app through
    `build_report.json`: a region drawer, the Pipeline's first step, and a
    provenance chain on every citation (D24).
  - Run-time agents: consults when evidence is missing (D25, after the basic
    loop works), a citation check in code before the critic (D26), gaps that feed
    the next build, a labelled live check for anything newer than the pack, on by
    default (D28), and four evaluations (D29).
  - Earth Engine at run time is the quick look only, limited and cached; the
    dossier's "verify live" button is dropped (D27).
- **2026-10-11** — Building started with the onboarding job and a screen to
  watch it (D30–D33 in `decisions.md`). Nothing at run time works until a
  pack exists, and how a build is shown had never been decided.
  - One run record (run, stages, events) for every long piece of work, behind a
    store: local files now, Firestore later (D30). No Firestore database exists
    yet and its location is permanent, so that choice doesn't block the build.
  - A fifth screen, Build, at `/build`, for whoever runs onboarding; it reads
    through the API by polling, and checkpoint A is signed on it (D31).
  - The extract is read with pyosmium, and the recipe uses the all-India file:
    the western zone is one border line short of Maharashtra's outline (D32,
    amends D22, closes open question #30).
  - An approval is a name, a time and the hash of the file approved; an edit
    voids it (D33).
- **2026-10-13 (hackathon and demo scope only)** — Six decisions for the demo
  (D34–D39 in `decisions.md` §G). They take precedence over every earlier
  entry and every other doc where they conflict; revisit each after the
  hackathon.
  - The user flow and the admin flow stay distinct: a user only requests a
    region, and an admin executes onboarding runs (D5 stands). Because judging
    needs a live URL and we can't assign roles to judges we don't know, every
    signed-in user may use both flows (D34). In the admin view they start a
    region build from a state and country, limited to 1 or 2 a day per user to
    protect Earth Engine credits.
  - After sign-in every user lands on a page with two radio options, Admin view
    and User view, with a note that the page is hackathon-only and production
    would use role-based access control (D39).
  - Maharashtra stays the one finished pack, in git, so the deployed URL can run
    a siting brief at once. A judge-started region is data in Cloud Storage,
    created by code from the place name (D35).
  - Every admin sees every region build; builds are not scoped to who started
    them (D36).
  - OpenStreetMap is trusted as mapped: no tracing of zone boundaries and no
    check against gazette notices; the app labels zone shapes so (D37).
    Overturns the 19 Sep "boundaries will be traced by hand from the gazette".
  - Earth Engine's work is shown: per-export rows on the Build screen, dataset
    and version on every measured fact, the live quick look. No joins moved
    into Earth Engine, no Earth Engine map tiles, no product added for show
    (D38).
- **2026-10-15** — Phase 2: Maharashtra's pack data built by stages 4, 5, 6, 8, 9a
  and 9b, then pulled into `regions/maharashtra/` for review. Rule R1 uses only the
  recipe's international WDPA designations, because public WDPA now holds India's
  forest land as well; forest land is kept as a raw fact until the rule is decided
  (open question #38). The live point check uses the same designations, which
  repaired the two failing known-answer tests.
- **2026-10-15** — Recorded forest land (WDPA Reserve and Protected Forests) is a
  flag for the policy agent, never a hard rule (D40): building on it needs forest
  clearance, which is the policy agent's question, and the shapes include
  long-established estate plots. Firestore's database created in `asia-south1`.
- **2026-10-15** — Flood rule: only repeated flooding (two or more mapped events)
  excludes a site (R4); the flood count moves to stage 2 as a measure. One mapped
  event can be a misread pixel at a creek's edge.
- **2026-10-15** — WDPA's area-wide eco-sensitive areas (Dahanu, Matheran,
  Mahabaleshwar-Panchgani, the draft Western Ghats) become the flags §3 planned,
  using WDPA's shapes (D41).
- **2026-10-15** — The admin view lists the region requests users have made,
  and an admin can start a build from one (D5; closes open question #37). It is
  how an admin acts on a request, in the hackathon and in production alike.
- **2026-10-17** — Heat, after counting (D45, D46 in `decisions.md` §J). Heat is
  shown on the map and in every dossier, never compared in stage 2 (team decision;
  closes #19): above 29.4 °C, 872 of 1,392 parcels have 330+ days a year by 2050.
  Earth Engine's CMIP6 copy has no ssp370, so 2050 heat uses ssp245, the nearer
  match to Aqueduct's business as usual by 2050 (IPCC AR6: 2.0, 2.1 and 2.4 °C for
  ssp245, ssp370, ssp585); shown at 32 °C by default; water demand still counts
  hot days above the 29.4 °C cooling switch-over. Chosen at the team's request. Overturns the 19 Sep "heat uses ssp370".
- **2026-10-17 (hackathon and demo scope only)** — The user flow needs no sign-in
  (Firebase anonymous sign-in, invisible), region builds need Google sign-in, and a cap
  of 40 siting runs a day across everyone is added (D47). The landing page offers "Site
  a data centre" or "Build a region". From the AI Builder Cup FAQ session: don't put a
  demo behind sign-in. Changes D21 and D39.
- **2026-10-17 (hackathon and demo scope only)** — Judge builds and limits
  (D42–D44 in `decisions.md` §I):
  - Daily limits: per user 2 region builds and 5 siting runs; across everyone 6
    builds a day, 2 running at once (D42; settles 13 Oct's "1 or 2").
  - A judge's region build runs end to end, both build-time agents included (scout
    and document collector). The judge signs checkpoint A (the recipe) and
    checkpoint B (the documents found); only approved documents reach search. The
    pack stays draft, "approved by this judge, not reviewed by the team" (D43).
  - A siting run may use a judge-built pack, labelled draft (D44).
- **2026-10-17** — Motion (D48 in `decisions.md` §K): an interactive isometric
  Equilibrium scene, a data centre in a garden that greys under load and turns green
  again as the load eases, standing for the balance between AI infrastructure and
  nature, and between hyperscale companies and the communities they build for. In
  full on the landing page; a small looping hall on Pipeline while the agents work,
  never tied to the run's results. Changes §6's motion budget. (The Pipeline hall was
  replaced on 18 Oct by a popup of the full scene: see below.)
- **2026-10-17 (team's request, product design)** — The Equilibrium scene stays
  hand-built and seamless in the page, with "Show the parts"; its controls sit under
  "See what happens", styled like a 2026 website (D48).
- **2026-10-18 (team's request, product design)** — The landing page (D48):
  - The load slider steps from zero to full and back on its own, one heartbeat then one
    step, a little slower; caption and scene change in equal steps. Any control stops
    it, and the user's values hold. No recycled-water note and no words about the
    region pack, Maharashtra or the pipeline in the scene; "Illustration, not data" in
    the controls' header row.
  - The sky spans the whole page: no oval, a large sun and moon on a clockwise arc,
    the diorama's light and shadows following them, the page turning the night colour
    with readable text, a street light over each heading at night, birds and
    butterflies by day.
  - Sections alternate sides, pictures zooming in and out with the scroll: hero; the
    data centre and the five questions; the balance (equal participation in AI for the
    Global South in JAPAC, in balance with nature and communities); siting; region
    data packs. Hero buttons "Siting" and "Region data packs" scroll there; siting ends
    with "Sample siting run" and "Site a new data centre", region data packs with
    "Sample region data pack build" and "Build a region data pack" (admin view).
  - The headline promotes harmony: "Building AI's home, in harmony with ours." The top
    bar stays docked on every screen; the admin-login note under region data packs is
    highlighted in amber; the footer has columns for the project, linked data sources,
    the Google Cloud services and the team (each name once, its profiles beneath).
- **2026-10-18 (team's request)** — The run screens, revised from the team's document:
  run tabs on their own row under the top bar, the brief below them; a CI-style pipeline
  graph whose nodes filter the activity log, the full trace always shown; resizable
  workspace columns with the dossier as one of them, and compare checkboxes that open
  Decide; dossier sections collapsible, an "i" for how data was made, a Summary of
  points, the spider graph (D15 extended), live sources linked, metadata at the foot;
  Decide merges the mockup's Compare page with the table. Agents write in the third
  person (prompts changed; older records shown so).
- **2026-10-18 (team's request)** — The fifth question becomes "What would it mean for
  the community around it?", replacing "Will the neighbours accept it, and on what
  terms?", which read from the developer's side only. Changed on the site, in the
  memo prompt and in every doc that quotes it.
- **2026-10-18 (team's request)** — The product is named **Buildable**, with the tagline
  "Siting under constraints", in the app, the page title, the API's title and the docs'
  headings.
- **2026-10-18 (team's request)** — The trade-off set is the top N of the Pareto front by
  the brief's priorities (N is the review budget, default 5), and the AI reviews every site
  in it: no site is shown as "in the trade-off set, not reviewed". Changes D7.
- **2026-10-18 (team's request, for the time being)** — No cost cap per run; the per-run
  limits are set by environment variables on the API: `SITING_REVIEW_BUDGET` (default 5),
  `SITING_REVIEW_BUDGET_MAX` (10), `SITING_SEARCHES_PER_AGENT` (6),
  `SITING_LIVE_CALLS_PER_AGENT` (2), `SITING_MAX_ROUNDS` (3).
- **2026-10-18 (team's request)** — "Why this rank?" explains both halves, and the AI
  review's verdict carries the most weight: each site's verdict and its main reasons first,
  then code's ranking on the brief's priorities; where they disagree, it says so and why the
  AI review outweighs code's order. The prompt and the API's answer changed (it now carries
  both verdicts and their reasons).
- **2026-10-18 (team's request)** — Top bar: "Admin view" is renamed "Region Data Packs
  (Admin)", a "Sample Region Build" tab is added, and a Sign in button replaces "Visitor ·
  no sign-in needed", so a judge can sign in at any time. Siting still needs no sign-in (D47).
- **2026-10-18 (team's request)** — A pack built from the admin view is a first-class pack once
  published: publishing (stage 13) marks it `published`, like Maharashtra's, and anyone can
  site a data centre in it. The brief picks the region whose published pack holds the place, and
  the Brief screen's map, count and region drawer follow it. Overturns the earlier rule that
  such packs stay labelled drafts. Packs published under that rule were promoted with
  `python -m onboarding.promote`.
- **2026-10-18 (team's request)** — Continuing a build can be pressed once: the build is queued
  at once, and the button waits, with a spinner, until the build is seen to move.
- **2026-10-18** — Pack files can't be edited while a build of that region runs: the job writes
  them back from its own copy after each stage, which undid edits made meanwhile.
- **2026-10-18 (team's request)** — Fresh samples from live runs on the deployed system: the
  public sample run is `20261018-149fd4` (Navi Mumbai brief, five sites reviewed), and the
  admin view opens on Johor's build `2026-10-18-afae` (built in the Cloud Run Job, both
  checkpoints signed by Kaustubh B, 263 parcels, 33 documents in search; a labelled draft,
  as every pack built from the admin view stays).
- **2026-10-18 (team's request)** — Final pass before submission:
  - Build files open as documents: Markdown rendered, CSV as a table.
  - A pack kept in the repository (Maharashtra) is rebuilt on a developer's machine, never by
    the deployed job: a job's copy would be lost and publishing would reload its documents.
    New regions are built in the job, their files kept in Cloud Storage with the pack.
  - The admin view opens on a chosen sample build (`python -m onboarding.sample <build>`),
    and the public sample run is chosen the same way (`python -m app.runs.sample <run>`).
  - No tool is named in attributions, approvals or docs: people sign as themselves, tests as
    "Cloud test". This file is the project's context in the public repo.
- **2026-10-18 (team's request)** — Admin view, second pass: "Build a new region" opens on
  India and Maharashtra; the build log keeps Headlines / Everything and newest / oldest when
  a stage filters it; a file a build wrote opens read-only in a popup (Maharashtra's
  document-collector outputs now ship with its pack so the sample can show them); lists of
  records among a stage's facts show as tables. On the Brief, Send and Start screening line
  up with their bars.
- **2026-10-18 (team's request)** — Run screens, third pass: "Sample Region Build" leaves the
  top bar (the landing page still links the sample build), and "Go to Decide" leaves the
  Pipeline. The sites ticked to compare are kept between Workspace and Decide. "Why this
  rank?" is a resizable column, at most half the window, and asks Gemini only when Explain
  is pressed. The dossier keeps its layout when dragged narrow.
- **2026-10-18 (team's request)** — The admin view, revised:
  - Its own tabs under the top bar, like a run's: Region packs (country and state
    dropdowns, Maharashtra, India by default), Build a new region (country and state
    dropdowns, define and start, stop), Region requests (build this region, or reject).
  - A build can be stopped by a person, and continued later.
  - Builds are named by the version they published; the pack's version from region.yaml
    shows above the stages. The CODE tag reads "Deterministic".
  - A clicked stage filters the activity; every stage has an "i"; the stage panel is laid
    out like the dossier, with a "Your part" box saying what needs a person, or what to
    check in that stage's output.
  - At the approval stages a plain text editor for the pack's YAML files (recipe, rules,
    assumptions), with the recipe and pack approvals beside it.
  - No screen, pack file or stored record refers to the team's decision log, and sample
    texts describe the app as built, not an older version of it.
- **2026-10-18 (team's request)** — The run screens, second pass: the top bar, the run's
  tabs and its brief stay docked while a screen scrolls. Pipeline: every step drawn the same
  size (the agents unchanged), a selected step turns the trace table's blue, an "i" on every
  step and agent says what it does, the gavel redrawn, the auditor's strike-through crosses
  every line of a long claim. Dossier: an "i" note closes on a click anywhere else, "Where
  the evidence disagrees" keeps only its numbered references, and "Add to compare" is a
  button. Decide: two columns, the comparison with your decisions docked under it on the
  same columns, and "Why this rank?" beside it; the best value in a row is also marked with
  a chip; "Open the dossier" is a button.
- **2026-10-18 (team's request)** — The run screens, fourth pass:
  - Decide: each memo has "Download MD" and "Download PDF" beside "Read the memo", docked
    with the decision so nothing needs scrolling, all in one coloured style. The PDF comes
    from the browser's print dialog ("Save as PDF"), with no PDF library added.
  - A decision being written (the choice and the reason) survives going to another tab and
    coming back.
  - Pipeline: "Open the workspace" is there while the pipeline runs, and the workspace's
    list updates as sites are screened and reviewed.
  - Pipeline: the small hall becomes a "Try it out while you wait" button. It opens the
    landing page's Equilibrium scene in full (garden, data centre, the slider stepping on
    its own, every control) in a centred popup, closed with X and fresh each time it opens
    (D48).
  - When fewer than two sites are shortlisted, every "Add to compare" in the workspace
    becomes "Decide".
- **2026-10-18 (team's request, hackathon only)** — A list of runs, newest first, with a
  prominent button to start a new run; any run opens on its Pipeline, Workspace and Decide
  tabs (at first the page "Site a data centre" opened on; changed the same day, below). An amber note says that in production siting would
  sit behind Google sign-in and the list would hold only your own runs; for the hackathon
  the list shows every visitor's runs, and runs that are not yours open read-only.
- **2026-10-18 (team's request)** — Stronger guardrails on the brief conversation, after the
  model offered "compare" as a fourth cooling approach and a slow turn (102 s) reached the
  user as a 502 from Hosting's 60 s limit while the turn was saved behind it.
- **2026-10-18 (team's request)** — Cooling is one of three approaches: evaporative, hybrid or
  closed-loop. "Compare" is no longer a cooling option.
- **2026-10-18 (team's request)** — Siting runs need no sign-in, so every run is visible to
  every visitor. "Site a data centre" opens the Brief, as before; a "Previous runs" button
  there opens the runs list.
- **2026-10-18 (team's request)** — The admin view's sample build is Maharashtra's again
  (`2026-10-16-f28a`), not Johor's. Viewing the sample run keeps "Sample run" lit in the top bar.
  Firestore keeps two siting runs: the sample (`20261018-149fd4`) and the team's completed Johor
  run (`20261018-5bdf8c`); the rest were deleted.
- **2026-11-22 (reviewer's request, for the finals)** — A dedicated security layer for the AI
  (D49 in `decisions.md` §L). For the finals (top 50, Singapore: a 10-minute presentation and
  5 minutes of questions) the reviewer asked for LLM security, guardrails, evals, and OCR
  standardisation using Pydantic with an accuracy metric; for security, VPC Service Controls
  and Model Armor. The team decided: all of it is built before the presentation, one phase at
  a time; VPC Service Controls in dry-run mode first, then enforced, with a command to undo it;
  when Model Armor flags something, a live input (a brief chat message, a live-check item) is
  blocked and logged, and a document found during a region build is kept as a draft, marked
  flagged, for a person to decide at checkpoint B. Overturns the 17 Oct "OCR of scanned PDFs:
  not needed" and architecture.md's "No VPC, no private networking".
- **2026-12-02 (team, for the finals)** — Of D49's phases only S1 is done: Model Armor on the
  brief chat, live on the public link. Security evals, OCR with Pydantic and VPC Service
  Controls are not being done for the finals. Nothing in the live demo may break, so
  everything deployed has a fallback: a Model Armor check that fails lets the message
  through, and the previous API version and page can be restored (runbook §4c). Overturns
  the 22 Nov "all of it is built before the presentation".

---

## 11. Related

- **Playbook** (rules, rubric, architecture patterns, learning plan, video and
  deck structure): (kept privately by the team)
- **Sprint board** (dated tasks, owners, exit checks, cut list):
  (kept privately by the team)
- **Blueprint** (screen-by-screen flow, architecture, Google tool map; screens
  superseded by the mockup canvas below):
  (kept privately by the team)
- **Screen mockups** (Brief, Pipeline, Workspace, dossiers, Decide; clickable):
  (kept privately by the team)
- **System blueprint** (interactive: what calls what, step by step; agents;
  onboarding; deployment): (kept privately by the team)
- `architecture.md` — the whole system end to end: run steps, agents, tools,
  onboarding, data, API, network, deployment, operations, stack
- `decisions.md` — decisions D1–D39 (1, 7, 11 and 13 Oct) with reasons, and open questions; section G is hackathon scope and takes precedence
- `agents.md` — every agent at build time and run time, in depth, and how we prove they matter
- `pack-build.md` — OpenStreetMap from one extract; Earth Engine exports within quota
- `screens.md` — what each screen shows, reads and calls
- `stack-primer.md` — agents and the Google stack in plain words
- `plan-to-oct4.md` — critical path to the 4 Oct milestone, with the coding agent prompts
- `build-plan.md` — implementation steps, in build order, with code sketches
- `runbook.md` — every setup command, in order, to rebuild the project from scratch
- `onboarding.md` — region onboarding: stages, recipes, agents, checkpoints, the region pack
- `concepts.md` — the technical concepts, explained in depth
- `finals-qa.md` — finale questions and answers; keep it true to the build
- `japac-domain.md` — water, cooling, power, policy and approvals across JAPAC
- `story.md` — how to present it: the five questions, real examples, the
  three moments that make people say "wow"

---

## 12. Keeping this file current

- Update it in the same commit as the change it describes.
- New decision → §10, with the reason. Question answered → move it out of §9 into
  the body.
- Anything unverified stays marked **UNVERIFIED** until someone checks it.
- Copy this file to the competition repo root when that repo exists, so coding
  agents pick it up as context.
