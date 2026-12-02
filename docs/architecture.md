# Architecture — the whole system, end to end

> What runs where, what calls what, in what order, with which credentials, and
> why. Written so a newcomer to agents and to Google Cloud can follow it, and so
> A coding agent can build from it without guessing.
> **Last updated:** 2026-10-16 (phase 4: the brief and the agents built, §5) ·
> **Hackathon-scope decisions D34–D39 take
> precedence where this file disagrees.** Decisions referenced as D1–D41 are in
> [decisions.md](decisions.md). New terms are explained in
> [stack-primer.md](stack-primer.md). Screen-by-screen detail is in
> [screens.md](screens.md). Every agent in depth: [agents.md](agents.md). How the
> pack's data is built within OpenStreetMap and Earth Engine limits:
> [pack-build.md](pack-build.md). The order to build it in is in
> [plan-to-oct4.md](plan-to-oct4.md).

**Contents**
1. [The system on one page](#1-the-system-on-one-page)
2. [Two systems, one contract](#2-two-systems-one-contract-build-time-and-run-time)
3. [Domain: five questions, three kinds of work](#3-domain-five-questions-three-kinds-of-work)
4. [A run, step by step](#4-a-run-step-by-step)
5. [Agents at run time](#5-agents-at-run-time)
6. [Tools the agents call](#6-tools-the-agents-call)
7. [Onboarding: how a region pack gets built](#7-onboarding-how-a-region-pack-gets-built)
8. [Data: the region pack and Firestore](#8-data-the-region-pack-and-firestore)
9. [API contract](#9-api-contract)
10. [Front end](#10-front-end)
11. [Network: who calls whom, and how they prove who they are](#11-network-who-calls-whom-and-how-they-prove-who-they-are)
12. [Deployment](#12-deployment)
13. [Operations](#13-operations)
14. [Tech stack](#14-tech-stack)
15. [Repository layout](#15-repository-layout)
16. [What we deliberately don't use](#16-what-we-deliberately-dont-use)

---

## 1. The system on one page

**In one sentence:** a web app where a user describes the data centre they need,
code screens every industrial parcel in the area against rules and measurements,
AI specialists judge the best few for that brief, an AI critic checks their
work, and a person decides.

```mermaid
flowchart LR
  subgraph Browser["Browser · React app"]
    UI["Screens: Brief, Pipeline,<br/>Workspace, Decide"]
  end
  subgraph Firebase["Firebase (same Google Cloud project)"]
    HOST["Firebase Hosting<br/>static app + /api rewrite"]
    AUTH["Firebase Auth<br/>Google sign-in"]
    FS[("Firestore<br/>runs, sites, events, decisions")]
  end
  subgraph CR["Cloud Run · asia-south1"]
    API["siting-api<br/>FastAPI + ADK agents"]
    GEO["siting-geo<br/>MCP server over pack facts"]
  end
  subgraph VX["Vertex AI"]
    GEM["Gemini<br/>Flash and Pro"]
    VAS["Vertex AI Search<br/>policy · water · community"]
  end
  MAPS["Maps JavaScript API<br/>+ deck.gl"]
  GEOC["Geocoding API"]
  PACK[("Region pack<br/>regions/maharashtra")]
  JOB[["onboard · Cloud Run Job<br/>build time: OpenStreetMap extract,<br/>Earth Engine exports, web sources"]]

  UI --> HOST
  UI --> AUTH
  UI -->|"live reads"| FS
  UI --> MAPS
  HOST -->|"/api/**"| API
  API --> GEM
  API --> VAS
  API --> GEOC
  API -->|"writes"| FS
  API -->|"MCP tools"| GEO
  API --> PACK
  GEO --> PACK
  JOB -->|"publishes"| PACK
  JOB -->|"approved docs"| VAS
```

The diagram shows run time in full; the onboarding job's own inputs (the
OpenStreetMap extract, Earth Engine, Cloud Storage, public web pages) are in §2
and §7.

Six moving parts, and that's the whole system:

| Part | What it is | Google product | Runs |
|---|---|---|---|
| Web app | The four screens | React app on **Firebase Hosting** | In the browser |
| `siting-api` | The brain: brief parsing, the funnel, the agents, decisions | **Cloud Run** service (FastAPI + **ADK**) | Per request, plus background review |
| `siting-geo` | Geo tools for agents, behind a hard boundary | **Cloud Run** service (MCP server) | Called by `siting-api` |
| `onboard` | Builds a region pack | **Cloud Run Job** | On demand, hours, no users waiting |
| Firestore | Live state of every run; the screens listen to it | **Firestore** | Always on |
| Vertex AI | The model and the document search | **Gemini**, **Vertex AI Search** | Called by the API and the job |

---

## 2. Two systems, one contract: build time and run time

```mermaid
flowchart LR
  subgraph BUILD["BUILD TIME · once per region · hours · no users waiting"]
    direction TB
    S1["Scout agent drafts the recipe"] --> CA{{"Checkpoint A<br/>a human approves the recipe"}}
    CA --> ST["Code stages: boundary, protected areas, zones,<br/>grid, parcels, parcel facts, map layers"]
    CA --> DC["Document collector agent<br/>policy, water, community"]
    ST --> CB{{"Checkpoint B<br/>a human reviews the draft pack"}}
    DC --> CB
    CB --> PUB["Publish: pack version,<br/>search indexes"]
  end
  subgraph RUN["RUN TIME · per brief · minutes"]
    direction TB
    B["Brief"] --> F["Find candidates · code"]
    F --> R["Rules · code"]
    R --> M["Measurements · code"]
    M --> AI["AI review per site · agents + critic"]
    AI --> D["Your decision · human"]
  end
  PUB ==>|"published region pack, read-only"| F
```

- **The region pack is the contract.** Onboarding writes it; the siting app only
  reads published versions. Think of a compiler and a program: you don't compile
  while the user clicks.
- **The siting app never triggers onboarding** (D5). A pin outside every pack
  gets "Request this region" and a global quick look instead (§7.4). An admin
  executes onboarding runs; in the hackathon every signed-in user may pick the
  admin view as well as the user view (D34, D39).
- **Our primary goal is the run.** The Maharashtra pack can be produced by
  running the onboarding stages locally; the job, the scout and the admin flow
  come after the 4 Oct milestone ([plan-to-oct4.md](plan-to-oct4.md)).

---

## 3. Domain: five questions, three kinds of work

Every check exists to answer one of five questions about a site. If a check
answers none of them, it isn't in the product.

| Question | Hard rule (stage 1, code) | Measured (stage 2, code) | Judged (stage 3, agents) | Data |
|---|---|---|---|---|
| 1 · Is it allowed here? | R1 inside a protected area · R2 inside a notified eco-sensitive zone · R3 mangroves within 50 m | — | Policy agent: which obligations apply here (clearance route, consents, draft SOP) | OpenStreetMap (areas and zone shapes, as mapped: D37) + WDPA, ESA WorldCover, policy corpus |
| 2 · Will it stay safe? | R4 mapped floods at or above the threshold | Flood count; days above the cooling threshold (shown) | — | Global Flood Database, NASA GDDP-CMIP6 |
| 3 · Water, now and in 2050? | — | Water stress today and 2050 | Water agent: does documented supply cover *this* demand through 2050? | WRI Aqueduct, water corpus, `assumptions.yaml` |
| 4 · Can it get power? | R5 grid farther than the brief's limit | Distance to nearest 220/400 kV; count within 10 km; planned by go-live year | Policy agent: how renewable power can be bought | OSM substations, STU plan, policy corpus |
| 5 · What would it mean for the community around it? | — | — | Community agent: documented concerns → adjudicator: promises that answer them | Community corpus (English and Marathi) |

And three kinds of work, each done by the right thing at the right time (D3):

| Kind | Who | When | Example |
|---|---|---|---|
| **Facts** | Code | Build time, every parcel | "22 m to the nearest mangrove pixel" |
| **Evidence** | Onboarding agents + human approval | Build time, once per region | "These 40 documents are the authoritative water and policy sources" |
| **Judgement** | Run-time agents + critic | Run time, per brief × site | "Conditional: buildable with four promises; two things to confirm" |

**Why the run-time agents are not cosmetic.** The pack precomputes inputs, never
answers. The brief changes the question every time: IT load and cooling change
water demand; "no potable water" removes a source; the go-live year decides
whether a planned substation counts; the priorities reorder the shortlist. The
agents search documents filtered to *this* site's district and estate, compare
documented supply with *this* demand, map *these* concerns to promises, and the
critic rejects unsupported claims live. None of that can be computed ahead.
Since 7 Oct the loop also has a citation check in code (D26), consults when
evidence is missing (D25), gaps that feed the next build, and a labelled live
check for anything newer than the pack (D28); the verdict can overturn the code's
ranking, and four evaluations test that the agents matter (D29). Every agent, in
depth: [agents.md](agents.md).

**The model never does maths or geometry.** Every number in agent output comes
from a tool (code). The model reads documents, weighs trade-offs and writes.

---

## 4. A run, step by step

### 4.1 What happens at each step

| # | Screen | User does | Call | Who works | Reads | Writes | Time |
|---|---|---|---|---|---|---|---|
| 1 | Brief | Types what they need | `POST /api/brief/turn` | Gemini (1 structured-output call), Geocoding API | — | `runs/{id}` (draft brief) | 1–3 s |
| 2 | Brief | Adjusts radius or pin | `GET /api/regions/{r}/preview` | Code (spatial index) | Pack parcels | — | < 100 ms |
| 3 | Brief | Clicks Start | `POST /api/runs/{id}/start` | Code: find → rules → measurements | Pack parcels + facts, `rules.yaml` | `runs/{id}/sites/*`, funnel counts, events | < 1 s, then `202` |
| 4 | Pipeline | Watches | Firestore `onSnapshot` | ADK agents in the API, background, ≤ 3 sites at once | Pack facts (tools), Vertex AI Search; live web for items newer than the pack (labelled, D28) | Events, site findings, verdicts, `region_gaps` | 1–3 min |
| 5 | Workspace | Filters, hovers, opens dossiers | Firestore `onSnapshot`; `GET /api/regions/{r}/layers/{layer}` | — | Sites, hex layers | — | live |
| 6 | Decide | Compares up to 3, decides | `POST /api/runs/{id}/sites/{sid}/decision` | Code | Site records | `runs/{id}/decisions/{sid}` | < 1 s |
| 7 | Decide | Opens the memo | `POST /api/runs/{id}/sites/{sid}/memo` | Gemini Pro (1 call) | Approved record only | Memo HTML | 5–15 s |

### 4.2 The same run as a sequence

```mermaid
sequenceDiagram
  autonumber
  actor U as User
  participant W as Web app
  participant A as siting-api
  participant G as Gemini
  participant GC as Geocoding API
  participant F as Firestore
  participant AG as ADK agents, one session per site
  participant S as Vertex AI Search
  U->>W: types the brief
  W->>A: POST /api/brief/turn
  A->>G: structured output with the Brief schema
  G-->>A: brief fields and clarifying questions
  A->>GC: geocode the place name
  GC-->>A: latitude and longitude
  A->>F: save the draft run
  A-->>W: brief, next question or confirmation, pin, region
  U->>W: Start screening
  W->>A: POST /api/runs/ID/start
  A->>A: funnel in code, under a second
  A->>F: sites, funnel counts, events
  A-->>W: 202 Accepted
  W->>F: subscribe to the run, its sites and events
  loop each shortlisted site, at most 3 at once
    A->>AG: run the site pipeline
    AG->>S: search documents filtered to the site
    AG->>G: specialist, adjudicator and critic calls
    AG->>AG: citation check in code before each critic round
    AG->>F: events as they happen
    AG->>F: findings, verdict, promises
  end
  F-->>W: live updates to Pipeline and Workspace
  U->>W: decides on Compare
  W->>A: POST /api/runs/ID/sites/SID/decision
  A->>F: decision, with who and when
```

### 4.3 The run's states

```mermaid
stateDiagram-v2
  [*] --> draft
  draft --> screening: Start
  screening --> screened: funnel written
  screened --> reviewing: AI review starts
  screening --> no_candidates: nothing survives the rules
  reviewing --> reviewing: a site is retried
  reviewing --> awaiting_decision: every shortlisted site has a verdict or failed
  awaiting_decision --> done: every reviewed site decided
  no_candidates --> [*]
  done --> [*]
```

Each site has its own small state: `excluded | dropped | tradeoff | shortlist`,
and for shortlisted sites a review status `queued | running | done | failed`.

### 4.4 The deterministic funnel (code, `app/screening/`)

Runs inside `POST /runs/{id}/start`. No model calls, no network calls.

1. **Find candidates.** Parcels whose geometry intersects the brief's circle and
   whose area ≥ `min_area_ha`, from an in-memory spatial index (shapely
   `STRtree`) built when the API starts. Only parcels inside a published pack.
2. **Rules.** For every candidate, evaluate R1–R5 against its raw facts and the
   thresholds in `rules.yaml` plus the brief (R5 applies only when the brief
   sets `max_grid_distance_km`, as project.md §3 says). Record every result in
   the site record's `exclusions.checks`: `{rule, passed, value, unit}` (D8).
   Any failure → `excluded`.
3. **Measurements.** For survivors, build the measure vector: water today, water
   2050, hot days 2050 at the brief's threshold, grid distance, substations
   within 10 km (planned ones count only if their target year ≤ the brief's
   online year), flood count. Drop any site another site beats or equals on
   every measure and beats on at least one → `dropped`, with `dominated_by`.
4. **Rank and cut.** Order the trade-off set by the brief's priorities, with
   tolerances so near-ties stay ties (e.g. 0.5 km on grid distance). The top
   `review_budget` (default 5) → `shortlist`; the rest stay `tradeoff` (D7).

Same inputs → same output, every time. This is unit-tested.

---

## 5. Agents at run time

> **Built 15 Oct (phase 4), and where the build differs from the design below.**
> The tree below runs end to end on real models: `app/agents/pipeline.py` (agents,
> instructions, the code check), `app/agents/tools/` (site, search, live),
> `app/runs/review.py` (the orchestrator: events, usage, verdicts in Firestore).
> - **Models** are called on Vertex AI by name with the process's own identity
>   (ADC on a laptop, the service account on Cloud Run); there is no API key.
>   Flash is `gemini-3.8-flash`; Pro is `gemini-3.1-pro-preview` (no id without
>   `-preview` exists yet). Both are set in `app/agents/__init__.py`.
> - **Thinking effort per step:** specialists and formatters `low`, adjudicator
>   `medium`, critic default. It halved the first review's time and cut its cost
>   by a third.
> - **Retries:** every model call retries a busy (429) or failing (5xx) Vertex AI
>   about 2, 4, 8, 16, 32 s apart (`retry_options()`); without it one 429 failed
>   a whole site when three ran at once.
> - **Instructions are Python functions** reading session state, not
>   `{placeholders}`: the ADK version we use (2.12) can't fill an optional key.
> - **The critic** sees code's facts (rule results, flags, area, water, nearest
>   substation by name) as evidence beside the cited passages, raises at most 3
>   objections, only material ones, and approves in the last round unless a
>   material problem remains.
> - **The code check** (D26) also refuses a reason that judges a site by
>   opposition (framing rule 1), and accepts a number when the passage the same
>   reason cites contains it. Tested without a model: `tests/test_citation_check.py`.
> - **Built since:** `heat_days` and `region_gaps` records (17 Oct).
> - **Not done, after the front end (decided 17 Oct):** consults (D25), the four
>   evaluations (D29), the MCP geo server (§6.4), "Ask about this run" (D18). OCR of
>   scanned PDFs at collection time: not needed at this point (17 Oct; **overturned 22 Nov
>   by D49**: OCR standardised with Pydantic, with its accuracy measured, was
>   planned, and on 2 Dec dropped for the finals).

### 5.1 The shape for one site

```mermaid
flowchart TD
  START(["site_pipeline · SequentialAgent"]) --> RES
  subgraph RES["research · ParallelAgent"]
    direction LR
    subgraph WS["water_step · SequentialAgent"]
      W1["water · LlmAgent + tools"] --> W2["water_format · no tools, output schema"]
    end
    subgraph PS["policy_step · SequentialAgent"]
      P1["policy · LlmAgent + tools"] --> P2["policy_format"]
    end
    subgraph CS["community_step · SequentialAgent"]
      C1["community · LlmAgent + tools"] --> C2["community_format"]
    end
  end
  RES --> LOOP
  subgraph LOOP["review · LoopAgent, at most 3 rounds"]
    direction LR
    ADJ["adjudicator · drafts, revises,<br/>may consult a specialist"] --> AF["adjudicator_format"]
    AF --> CC["citation_check · code, no model"]
    CC --> CRIT["critic · Gemini Pro"]
    CRIT -->|"objections in state"| ADJ
  end
  CRIT -->|"approve() ends the loop"| OUT[["orchestrator writes the verdict to Firestore"]]
```

- **Five model agents** (water, policy, community, adjudicator, critic) and three
  workflow agents (sequential, parallel, loop). The four `*_format` steps are
  single model calls with no tools, and `citation_check` is code (an ADK custom
  agent with no model); neither counts as an agent.
- **Consults (D25):** the adjudicator can ask a fresh copy of a specialist a
  targeted question through `AgentTool` when the critic says evidence is missing,
  at most 2 per round and 4 per site. Built after the basic loop works.
- **Each shortlisted site gets its own ADK session**, so state keys like
  `water_findings` never collide between sites.
- **Order is decided by code** (workflow agents), not by a model. Only the
  judgement steps use a model.

### 5.2 How information moves between agents

There is no agent-to-agent chat. Each agent writes its result into the session's
**state** under a key (`output_key`), and later agents read those keys through
`{placeholders}` in their instructions.

| State key | Written by | Read by |
|---|---|---|
| `brief`, `site`, `facts`, `pack` | Orchestrator, at session start | Everyone |
| `water_findings` → `water_out` `{water_supply, gaps}` | water → water_format | adjudicator, critic, citation_check |
| `policy_findings` → `policy_out` `{policy, gaps}` | policy → policy_format | same |
| `community_findings` → `community_out` `{concerns, conflicts, gaps}` | community → community_format | same |
| `passages_water`, `passages_policy`, `passages_community`, `passages_consult`; `tool_numbers` | `after_tool_callback`s: every passage and every number a tool returned (one key per branch, because the branches run in parallel) | citation_check |
| `consults` | Consult tools | adjudicator, critic |
| `draft_text` → `draft` (verdict, verdict_reasons, commitments, conflicts, confidence, open_questions, evidence_added) | adjudicator → adjudicator_format | citation_check, critic |
| `code_objections` | citation_check | critic, adjudicator |
| `critic_objections` | critic (`raise_objection`) | adjudicator (next round) |

The lists use the site record's own field names (project.md §7), so the
orchestrator copies them straight into the record. "Promises" on screen are the
record's `commitments`.

### 5.3 Each agent

| Agent | Job (the real question) | Tools | Writes | Model |
|---|---|---|---|---|
| **water** | Does documented supply cover *this* site's demand through 2050 under the brief's cooling approach and water source? Where would water come from? | `site_facts`, `water_stress`, `heat_days`, `water_demand`, `water_balance`, `search_water_docs` | `water_findings` | Flash |
| **policy** | Which obligations apply to *this* site: clearance route, consents, the draft SOP (labelled draft), forest and zone flags, how renewable power can be bought, grid plans by go-live? | `site_facts`, `power`, `search_policy_docs`, `news_since_pack` | `policy_findings` | Flash |
| **community** | Which concerns are documented near *this* site? Where does evidence conflict? Never a score, never a prediction of opposition. | `precedents_near`, `search_community_docs`, `news_since_pack` | `community_findings` | Flash |
| **adjudicator** | Draft the verdict: category, reasons, commitments (each answering a concern), open questions, conflicts, confidence. On later rounds, revise to answer `{code_objections}` and `{critic_objections}`. | `ask_water`, `ask_policy`, `ask_community` (consults, D25) | `draft_text` | Flash |
| *citation_check* (code) | Every cited passage was retrieved; quotes match; numbers match tool output; documented sources linked; promises point to concerns; gaps carried (D26) | — | `code_objections` | none |
| **critic** | Check meaning: each claim supported by its passage; no missed hard exclusion; the 2050 projection used; each promise answers a found concern; conflicts flagged; nothing rests only on assumed sources or unreviewed live items. Approve or object. | `raise_objection()`, `approve()` (refuses while code objections are open) | `critic_objections` | **Pro**, temperature 0.1 |

Rules written into every specialist instruction: get numbers only from tools;
no passage, no claim; when search returns nothing, say "no evidence found" and
record a gap; label drafts, announcements, news and live items as such; keep
local-language passages in the original with a translation. Instruction
outlines, guards and the adjudicator's verdict rubric: [agents.md](agents.md) §4.4.

### 5.4 The two-step pattern (why `*_format` exists)

In ADK, an agent with an `output_schema` can't reliably use tools. So each
specialist is two steps inside a `SequentialAgent`: the tool-using agent writes
free text with citations, then a no-tools formatter turns that text into the
structured list the critic checks and the dossier shows (for example
`water_supply: [{source, status: documented|assumed|missing|not_used, claim, url}]`).
The adjudicator has consult tools, so it gets the same treatment
(`adjudicator_format`). The critic writes structure through its tools instead
(`raise_objection(type, target, claim, check, suggestion)`).

### 5.5 The critic loop

`LoopAgent(sub_agents=[adjudicator, adjudicator_format, citation_check, critic],
max_iterations=3)`. Round 1: the adjudicator drafts, the formatter structures it,
code checks citations and numbers, the critic judges. If anything fails, the
objections sit in state and the loop continues; the adjudicator's instruction
includes `{code_objections}` and `{critic_objections}`, so it revises its own
draft, consulting a specialist if evidence is missing. When the critic is
satisfied it calls `approve()`, a tool that sets
`tool_context.actions.escalate = True`, which ends the loop; `approve()` refuses
while a code objection is open. After 3 rounds the loop ends anyway and the site
records "critic did not approve" with the open objections.

### 5.6 The orchestrator: turning ADK events into product events

`app/runs/review.py` (built 15 Oct; planned as `orchestrator.py`) is the only
place that talks to both ADK and Firestore:

```python
# sketch — check ADK class names against the current docs before copying
runner = Runner(agent=site_pipeline, app_name="siting", session_service=InMemorySessionService())

async def review_site(run_id: str, site_id: str) -> None:
    session = await runner.session_service.create_session(
        app_name="siting", user_id=run_id, session_id=f"{run_id}:{site_id}",
        state={"brief": brief_json, "site": site_json, "facts": facts_json})
    async for event in runner.run_async(user_id=run_id, session_id=session.id,
                                        new_message=start_message):
        store.append_event(run_id, to_run_event(site_id, event))   # tool calls, drafts, objections
        usage.add(event.usage_metadata)                            # tokens → cost
    final = await runner.session_service.get_session(...)          # read state keys
    store.write_verdict(run_id, site_id, final.state)
```

- **Events** come from the runner's event stream (each has an author, function
  calls and responses, and usage metadata). One mapping function,
  `to_run_event`, decides the event's `kind` and `level` (D17).
- **Callbacks** are used as guardrails (a `before_tool_callback` that blocks a
  search outside the run's region) and as recorders (`after_tool_callback`s that
  fill the passage and number registries the citation check reads).
- **Gaps:** after review, each specialist gap goes to the site's
  `open_questions` and to `region_gaps/{region}/items/{gapId}`, which the next
  onboarding run reads ([agents.md](agents.md) §3.8).
- **Run options:** `runs/{id}.options.live_check` (default on) decides whether
  `news_since_pack` is available to the session (D28).
- **Concurrency:** `asyncio.gather` over shortlisted sites with a semaphore of 3,
  to stay inside Gemini quotas.
- **Sessions in memory are fine here:** a session only lives while its site is
  being reviewed, and everything worth keeping is written to Firestore.

### 5.7 Single model calls (not agents)

| Call | Where | Model | Output |
|---|---|---|---|
| Brief parsing | `/brief/turn` | Flash, structured output | `Brief` with nullable fields + `clarify[]` |
| Lens summary | dossier, `GET /runs/{id}/sites/{sid}/lens/{developer\|regulator}` | Flash | Two short paragraphs from record fields only. **Built 17 Oct**, cached on the site |
| "Why this rank?" | Compare, `POST /runs/{id}/whynot` | Flash | One paragraph explaining what code computed: the deciding measure, the gap, the value that would swap them. **Built 17 Oct** |
| Memo | Decide, `POST /runs/{id}/sites/{sid}/memo` | Pro | Memo from the record only; code numbers the sources and appends the provenance block. **Built 17 Oct** |
| Ask about this run (stretch) | drawer | Flash | Answer from the run's records with citations |

---

## 6. Tools the agents call

All tools are plain Python functions with clear docstrings (the model chooses
tools by reading them). They return small JSON objects, never essays, and return
`{"error": "..."}` instead of raising.

### 6.1 Geo tools (code over pack facts; `app/agents/tools/geo.py`, later served by `siting-geo` over MCP)

| Tool | Returns | Notes |
|---|---|---|
| `site_facts(site_id)` | Name, area, district, estate, every rule result, distances to protected areas, mangroves, coast | From `parcel_facts.json` |
| `water_stress(site_id)` | `{basin, today, y2050, scenario, source}` | Aqueduct, basin scale |
| `heat_days(site_id, threshold_c)` | `{today, y2050, models, scenario}` | Precomputed per threshold (D10) |
| `water_demand(site_id)` | `{typical_day_kld, hot_day_kld, hot_days_2050, assumptions_ref}` | Reads IT load and cooling from the session's brief; factors from `assumptions.yaml` (D9) |
| `power(site_id)` | `{nearest_ehv_km, ehv_within_10km, planned_by_online_year}` | Never spare capacity |
| `water_balance(entries)` | Coverage of typical and hot-day demand by the supply figures the agent read from passages | The model reads figures; code does the sums |
| `precedents_near(site_id)` | Named projects within 25 km from `precedents.csv` | Context only, never a finding about this site |

### 6.2 Search tools (`app/agents/tools/search.py`)

`search_water_docs(query)`, `search_policy_docs(query)`,
`search_community_docs(query)` each call **Vertex AI Search** (the Discovery
Engine API) on the region's data store for that corpus, and add a filter from the
session: `region = <r> AND district: ANY("<site district>", "statewide")`. They
return up to 5 passages: `{doc_id, title, issuer, status, date, language, url,
passage}`. Metadata fields must be marked filterable in each data store's schema.

**As built (15 Oct):** one data store per region (`maharashtra-docs`) holds all
three corpora, told apart by a `corpus` field; the filter is
`corpus: ANY("water") AND district: ANY("<district>", "statewide")`. The layout
parser splits documents into passages of about 500 tokens, and the search app
(`maharashtra-search`) is on the **Enterprise** edition, which is what returns
passages (chunks) rather than whole documents. A passage's id is
`<doc id>#c<N>`, which is what the agents cite. Each specialist gets 6 searches
per site; past that the tool says "budget reached" and the agent writes up what it
has. Loaded by `python -m onboarding.corpus <region>` (runbook §6c).

### 6.3 Live and consult tools (D25, D28)

| Tool | Who has it | What it does |
|---|---|---|
| `news_since_pack(query)` | policy, community | One Gemini call with Grounding with Google Search; code resolves and fetches each link, keeps items dated after the pack's build date, returns passages with `reviewed: false`. 2 calls per agent per site; off when the run option is off |
| `ask_water`, `ask_policy`, `ask_community` | adjudicator | `AgentTool` over fresh copies of the specialists; answer returned as text with citation ids; 2 per round, 4 per site |
| `raise_objection`, `approve` | critic | Structured objections; ends the loop |

### 6.4 Moving geo tools behind MCP (after 4 Oct)

`geo_mcp/server.py` (FastMCP, streamable HTTP) exposes the same functions. The
agents switch from `tools=[site_facts, ...]` to an MCP toolset pointed at
`siting-geo`, sending a Google-signed ID token. Nothing else changes. Why bother:
a hard boundary (agents can only ask the geo server; they can't do geometry), and
any MCP client (a coding agent, the MCP inspector) can call the same tools, which is
the live proof for judges.

---

## 7. Onboarding: how a region pack gets built

> **Built 17 Oct: every stage of the plan has code, both agents included.**
> - **Stage 0, a new region from a place name** (`onboarding/define.py`, D35):
>   Google Geocoding finds the place, Nominatim its OpenStreetMap boundary
>   relation and level, Geofabrik's index the smallest extract; code writes
>   `region.yaml` (`origin: admin_view`), a draft recipe, template rules and
>   assumptions (marked `# TEMPLATE`), an empty `sources.yaml`.
> - **Stage 1, the scout** (`onboarding/agents/scout.py`, Gemini Pro, 16 searches,
>   24 pages): institutions, languages, document leads, rule proposals with quoted
>   clauses; written into the recipe before checkpoint A. Skipped when the recipe is
>   already approved (Maharashtra's), since scouting would void the approval.
> - **Stage 3, global coverage**: one Earth Engine request at 40 points per dataset.
> - **Stage 7, the document collector** (`onboarding/agents/collector.py`, Gemini
>   Flash): a code-built query plan (policy topics statewide; water and community
>   in the three districts with the most industrial land; each language; recent
>   run-time gaps), one short session per cell, four at a time; a source-support
>   check per draft; named projects placed by Nominatim. Maharashtra, 17 Oct: 17
>   cells, 49 searches, 34 drafts, 5 named projects, 20 gaps, $1.33, 10 minutes.
> - **Stage 10, map layers** (`s10_layers.py`); **11** checks the rules;
>   **12** validates, writes `REVIEW.md` and `build_report.json`; **checkpoint B**
>   is where a person approves the draft documents (`approve_pack`); **13** loads
>   the approved documents into search and publishes (a judge-built pack stays a
>   draft, D43).
> - **Tested end to end on Johor, Malaysia (17 Oct, the judge's path on a laptop):**
>   defined from "Johor, Malaysia" (relation 2939653, Geofabrik's Malaysia-Singapore-
>   Brunei extract); the scout found 9 institutions and Malay and English ($0.40);
>   stage 2 found the 10 districts by itself; the collector saved 37 drafts in both
>   languages ($1.31); 263 parcels, 5 layers over 804 hexagons; 35 documents in
>   Johor's own search index; the pack stayed a draft labelled with its (test)
>   approver. A siting run near Johor Bahru then cited Malaysia's data-centre
>   guidelines and Johor's own water documents. OpenStreetMap draws Johor's
>   boundary out to sea (33,310 km² against about 19,200 km² of land), which the
>   coverage check reports honestly.
> - **On a laptop**, a judge-defined region's pack folder (`.packs/<region>`) gets
>   each stage's outputs as they are written (`LocalMirror`); Maharashtra's draft
>   files reach git only through `onboarding.pull` and a person's diff.
> - **In the cloud** (`onboarding/cloud.py`): a judge-defined region's pack and
>   caches live in `gs://<project>-region-packs/<region>/{pack,work}/`; the job pulls
>   them before a build and pushes changed files after every stage. Run records in
>   Firestore when `SITING_RUN_STORE=firestore`. The runner ends its process directly
>   after a build, because the Google client libraries can crash the interpreter on
>   shutdown (exit 139), which a job would count as a failure.

### 7.1 Stages

Same stages for every region; the recipe picks which adapter each stage uses.

| # | Stage | Who | Output |
|---|---|---|---|
| 0 | Define | Human | Minimal `region.yaml` |
| 1 | Scout | Agent | Draft `recipe.yaml`, source list, cited rule proposals |
| — | **Checkpoint A** | Human | Approved recipe |
| 2 | Boundary and OpenStreetMap snapshot | Code (`osm_extract`, D22) | `boundary.geojson`; the clipped extract every OSM stage reads; snapshot date and hash |
| 3 | Global coverage | Code | Coverage report, dataset versions |
| 4 | Protected areas | Code | `protected_areas.geojson` (OSM from the snapshot + WDPA) |
| 5 | Zones | Code (snapshot): OpenStreetMap zone shapes as mapped, not checked against gazette notices (hackathon, D37) | `esz/*.geojson` |
| 6 | Grid | Code (snapshot) + one extractor call | `substations.csv`, `planned_substations.csv` |
| 7 | Documents | Agent (collector) | Raw files in Cloud Storage, `sources.yaml` entries, `precedents.csv` |
| 8 | **Parcels** (D1) | Code | `parcels.geojson`: OSM `landuse=industrial` from the snapshot; touching plots merged; slivers dropped; parcels overlapping a named project removed; district and estate name attached |
| 9 | **Parcel facts** (D2, D23) | 9a Earth Engine: ~6 batch exports, piloted, budget-guarded, cached · 9b code: local joins | `parcel_facts.json`: raw values per parcel (overlaps, distances, flood count, water stress, heat per threshold, substation distances), each with a provenance pointer |
| 10 | **Map layers** | Code, from the same exports | `layers/*.json`: H3 hexes for water today/2050, heat today/2050, floods, ruled out |
| 11 | Rules | Human, from the scout's cited proposals | `rules.yaml`, `assumptions.yaml` |
| 12 | Validate | Code | Validation report, generated `REVIEW.md`, `build_report.json` (D24) |
| — | **Checkpoint B** | Human | Completed `REVIEW.md`, approvals set |
| 13 | Publish | Code | Approved documents imported to Vertex AI Search; `status: published`; `version` bumped; known-answer tests pass |

### 7.2 Orchestration: automated between two human checkpoints (D4)

- **One Cloud Run Job, one stage runner.** `python -m onboarding.run <region>
  [--stage N | --from-stage N]`. Each stage reads only the pack and earlier
  stages' outputs, writes its outputs plus a hash to the run folder in Cloud
  Storage, and records its status in Firestore
  `onboarding_runs/{runId}/stages/{stage}`. Re-running skips stages whose inputs
  are unchanged.
- **Checkpoints are where the job stops.** It ends with status
  `awaiting_recipe_approval` or `awaiting_review`, or `awaiting_budget_approval`
  when an Earth Engine export's projected compute exceeds the recipe's budget
  (D23). A person edits and approves; the next execution continues with
  `--from-stage`.
- **Starting it:** an admin starts it from the Build screen. Locally the API
  starts the job as its own process (built). On Cloud Run the API calls the Cloud
  Run Admin API to execute the job; in the hackathon that is open to any
  signed-in user in the admin view, within a per-user daily limit (D34; not built
  yet). `gcloud run jobs execute onboard --args=...` does the same from a
  terminal.
- **Locally first.** For the 4 Oct milestone, run stages 8–10 for Maharashtra on
  a laptop; the job wraps the same code later.
- **Built 11 Oct (D30–D33):** the runner, stage 0, checkpoint A and stage 2, with
  run records in a local file store shaped like the Firestore paths, and a Build
  screen to watch a build and sign checkpoint A ([screens.md](screens.md) §6).

### 7.3 What the agents at build time do, and don't do

| Agent | Does | Never |
|---|---|---|
| Scout | Finds which sources exist in the jurisdiction; drafts the recipe, cited rule proposals and known-answer place names | Proposes a link it hasn't fetched; writes rules directly; publishes |
| Document collector | Works through a query plan built by code (corpus × district × language); finds, fetches and classifies documents; records URL, hash, licence, the search that found it; lists named projects for `precedents.csv`; finds zone notices | Writes outside the run's draft folder; marks anything approved |

Both treat fetched pages as data, not instructions (prompt injection). The model
never writes coordinates: places are geocoded by code. Each writes structured
items through validated `propose_*` tools. Full detail, instruction outlines,
budgets and evaluation: [agents.md](agents.md) §3.

**How their work shows up at run time (D24).** Stage 12 writes
`build_report.json`. The app shows it in a "How this region was built" drawer
(from the region badge on Brief), as the first step on the Pipeline ("Region
pack v3, built by onboarding"), and as a provenance chain on every citation in a
dossier: passage → document → found by the collector, with which search, when →
approved by whom, when.

### 7.4 A pin outside every published pack (D5)

```mermaid
flowchart TD
  PIN["Pin from the brief"] --> Q{"Inside a published pack?"}
  Q -->|"yes"| RUN["Normal run"]
  Q -->|"partly"| PART["Run on the covered part<br/>and say what isn't covered"]
  Q -->|"no"| NONE["No region pack here yet<br/>Start is disabled"]
  NONE --> REQ["Request this region<br/>writes region_requests"]
  NONE --> LOOK["Quick look, global data only<br/>live Earth Engine for the pin,<br/>limited and cached (D27)"]
  REQ --> ADMIN["The admin view lists the request;<br/>an admin starts onboarding from it<br/>(hackathon: anyone in the admin view, D34)"]
  ADMIN --> JOB[["onboard job: stages run unattended<br/>between two human checkpoints"]]
  JOB --> PUB["Published pack"]
  PUB -.->|"next time"| RUN
```

---

## 8. Data: the region pack and Firestore

### 8.1 The region pack (`regions/<name>/`, in git)

| File | Written by | Read by | Notes |
|---|---|---|---|
| `region.yaml` | Stage 0, publish | API, front end | `status: draft\|published`, `version`, `bbox`, `camera`, languages, `crs_m` (metric CRS for distances), `provenance.osm_snapshot` |
| `recipe.yaml` | Scout, human | Onboarding | Which adapter each stage uses |
| `rules.yaml` | Human | Funnel | R1–R4 thresholds with citations (R5 comes from the brief) |
| `assumptions.yaml` | Human | `water_demand`, heat options | Water-use factors per cooling approach, heat thresholds, each cited (D9, D10) |
| `boundary.geojson` | Stage 2 | API (is the pin inside?) | |
| `protected_areas.geojson`, `esz/*.geojson` | Stages 4–5 | Stage 9, map overlay | Zone shapes are OpenStreetMap's, used as mapped and labelled so (D37) |
| `substations.csv`, `planned_substations.csv` | Stage 6 | Stage 9, Grid layer | |
| `parcels.geojson` | Stage 8 | API spatial index, map | **Replaces `candidates.csv`** |
| `parcel_facts.json` | Stage 9 | Funnel, geo tools | Raw values only; no thresholds; a provenance pointer per fact (export key or file + snapshot) |
| `layers/*.json` | Stage 10 | Front end via the API | `[{h3, value}]` per layer |
| `precedents.csv` | Stage 7 | Stage 8 | Named projects: context only, never screened |
| `sources.yaml` | Stage 7, human | Publish, dossier | Every document; `approved` flag; `found_by`, `found_query`, `found_on`, `approved_by`, `approved_on` for the provenance chain (D24) |
| `known_answers.yaml` | Stage 4, human | Tests | |
| `REVIEW.md` | Stage 12, human | Publish | The approval record |
| `build_report.json` | Stage 12, publish | API → "How this region was built" drawer | Data dates, counts, Earth Engine compute per export, agent statistics, checkpoints, coverage gaps (D24) |

Size budget: if `parcels.geojson`, `parcel_facts.json` and `layers/` together
pass ~50 MB, move them to `gs://<project>-region-packs/<name>/published/v<N>/`
and let `region.yaml` point there with hashes. The API loads the published
version at start-up.

### 8.2 Firestore collections

> **As built, 17 Oct.** `runs/{id}` with `sites/` and `events/` (siting runs);
> `onboarding_runs/{id}` with `stages/` and `events/` (region builds, when
> `SITING_RUN_STORE=firestore`); and four small collections beside them
> (`app/docs_store.py`): `region_requests/{id}` (D5), `region_gaps/{id}` (a
> review's "no evidence found", searched by the next build), `usage/{uid}:{day}`
> and `usage/_all:{day}` (the daily limits, counted in a transaction, D42),
> `config/sample_run` (D21), and `quick_look_cache/{h3}`. Every query is a single
> equality or range on one field, so no composite index is needed. Browsers never
> read Firestore directly: everything goes through the API.

```mermaid
erDiagram
  RUN ||--o{ SITE : contains
  RUN ||--o{ EVENT : logs
  RUN ||--o{ DECISION : records
  RUN {
    string owner
    string region
    int region_version
    map brief
    string status
    map funnel
    map review_progress
    map usage
    bool is_sample
    timestamp created_at
  }
  SITE {
    string parcel_id
    string name
    float area_ha
    string district
    string state
    list rules
    map measures
    string dominated_by
    int rank
    map review
    map findings
    map verdict
  }
  EVENT {
    timestamp ts
    string site_id
    string agent
    string kind
    string level
    string summary
    map detail
  }
  DECISION {
    string decision
    string reason
    string decided_by
    timestamp decided_at
  }
```

Paths: `runs/{runId}` (including `options.live_check`), `runs/{runId}/sites/{siteId}`,
`runs/{runId}/events/{eventId}`, `runs/{runId}/decisions/{siteId}`,
`region_requests/{id}`, `region_gaps/{region}/items/{gapId}` (D24),
`quicklook_cache/{h3}` (D27), `onboarding_runs/{runId}` (with
`ee_eecu_hours`), `onboarding_runs/{runId}/stages/{stage}`,
`onboarding_runs/{runId}/events/{eventId}`. Browsers read only `runs/**`; the
rest is API or job only.
The run list is a query: `runs where owner == uid order by created_at desc`.

**An event** (what the Pipeline screen renders):

```json
{
  "ts": "2026-10-04T01:13:02Z",
  "site_id": "S-07",
  "agent": "critic",
  "kind": "objection",
  "level": "headline",
  "summary": "\"Estate water supply guaranteed\" has no clause cited",
  "detail": {"claim": "...", "check": "Every claim cites a passage", "round": 1},
  "tokens": {"in": 3214, "out": 402}
}
```

`kind` is one of `stage | tool_call | draft | consult | code_check | objection |
live_source | gap | approved | verdict | error`. `level` is `headline` (verdicts,
objections, code-check failures, consults, live items, failures, stage results,
the `water_demand` call) or `detail` (other tool calls, drafts, gaps) (D17).
Mapping table: [agents.md](agents.md) §4.8.

**A site** is the site record from project.md §7, unchanged, plus a few run
fields. Abridged, for a shortlisted site after review:

```jsonc
{
  // run fields (new)
  "parcel_id": "mh-p-01842", "area_ha": 46, "district": "Raigad", "estate": "…",
  "funnel_state": "shortlist",          // excluded | dropped | tradeoff | shortlist
  "rank": 1,
  "review": {"status": "done", "critic_rounds": 2, "objections_fixed": 1},

  // the site record (project.md §7); `source` is the parcel's OSM URL
  "id": "S-07", "name": "Plateau industrial estate", "lat": 0.0, "lon": 0.0,
  "exclusions": {"passed": true, "checks": [{"rule": "R3", "passed": true, "value": 1900, "unit": "m"}]},
  "water": {"baseline_stress": 0.34, "projected_2050": 0.58, "basin": "…"},
  "hazards": {"flood_events": 0, "heat_days_now": 188, "heat_days_2050": 214, "heat_threshold_c": 32},
  "power": {"nearest_ehv_km": 4.0, "ehv_within_10km": 2, "planned_ehv_by_online_year": true},
  "resilience": {"metrics": {}, "dominated_by": []},
  "water_supply": [], "policy": [], "concerns": [], "commitments": [], "conflicts": [],
  // policy and concerns entries carry "reviewed": false when they come from the live check (D28)
  "verdict": "conditional", "verdict_reasons": [], "confidence": "medium", "open_questions": [],
  "provenance": {"run_id": "…", "critic_rounds": 2}
}
```

Deterministic fields are written only by the funnel; agents' fields only by the
orchestrator after review (project.md §7 rules).

### 8.3 Security rules

Browsers only read; the API writes with its service account (which bypasses
rules).

```
rules_version = '2';
service cloud.firestore {
  match /databases/{db}/documents {
    function canRead(run) {
      return run.is_sample == true || (request.auth != null && run.owner == request.auth.uid);
    }
    match /runs/{runId} {
      allow read: if canRead(resource.data);
      match /{sub=**} {
        allow read: if canRead(get(/databases/$(db)/documents/runs/$(runId)).data);
      }
    }
    match /{document=**} { allow read, write: if false; }
  }
}
```

---

## 9. API contract

FastAPI, `siting-api`. Every route except `/health`, `GET /regions*` and reads of
the sample run requires `Authorization: Bearer <Firebase ID token>`, verified with
`firebase_admin.auth.verify_id_token`.

| Method and path | Body / query | Returns | Notes |
|---|---|---|---|
| `GET /health` | — | `{ok}` | |
| `GET /regions` | — | `[{name, label, status, status_label, version, origin, bbox, camera, built, parcels, layers, siting_ready}]` | **Built 17 Oct.** Every pack: published ones, and drafts labelled as drafts (a judge-built pack is a draft, D44) |
| `GET /regions/{r}` | — | The same, with data provenance and the layer resolution | **Built 17 Oct** |
| `GET /regions/{r}/boundary` | — | GeoJSON, simplified to about 100 m | **Built 17 Oct** |
| `GET /regions/{r}/outlines` | — | Protected areas and zones, simplified, for the Workspace map | **Built 17 Oct.** Zone shapes labelled "from OpenStreetMap, not checked against the gazette" (D37) |
| `GET /regions/{r}/layers` | — | The layer catalogue stage 10 wrote: ids, labels, columns, periods, units, sources, caveats, heat thresholds and defaults | **Built 17 Oct.** The map builds its layer switcher from this |
| `GET /regions/{r}/layers/{layer}` | `threshold` (heat only) | `{columns, rows: [[h3, v, ...]]}` (+ `points` for grid) | **Built 17 Oct.** `water`, `heat`, `floods`, `ruled_out`, `grid`; H3 resolution 6; cache header, gzip |
| `GET /layers/japac` | — | `{resolution: 3, columns: [h3, today, y2050], rows}` | **Built 17 Oct.** The opening view: Aqueduct water stress across JAPAC (`global/japac_water.json`) |
| `GET /regions/{r}/build` | — | `build_report.json` | **Built 17 Oct** (stage 12, updated by 13). The "How this region was built" drawer (D24) |
| `GET /regions/{r}/preview` | `lat, lon, max_distance_km, min_area_ha` | `{candidates, parcels_in_circle, area_ha, pin_inside_pack, share_outside_pack}` | **Built 17 Oct.** About 40 ms once the pack is loaded |
| `POST /runs` | `{brief, region?}` | The draft run | **Built 15 Oct.** A brief given directly (the map pin or a form); refuses a place outside the pack. `/brief/turn` will create runs the same way |
| `GET /runs/{id}` | `after` (last event number) | `{run, events}` with only the new events | **Built 15 Oct.** The run document carries the stage strip (`stages`) and the funnel counts |
| `GET /runs/{id}/sites`, `GET /runs/{id}/sites/{sid}` | — | Site records | **Built 15 Oct.** Every candidate, whatever its fate in the funnel |
| `POST /brief/turn` | `{run_id?, message}` | `{run_id, brief, field_sources, assistant_message, clarify[], missing[], ready, pin, region}` | **Built 15 Oct.** Creates the draft run on the first turn; one Flash call per turn (2–10 s), then code geocodes and checks the pack |
| `POST /runs/{id}/start` | `{options?: {live_check}}` | `202 {status}` | **Built 15 Oct.** Funnel, then the background review (`?review=false` stops at `screened`); the run ends `awaiting_decision`. The `options` body isn't read yet: the live check is always on (D28) |
| `POST /runs/{id}/sites/{sid}/review` | — | `202` | **Built 15 Oct.** Retry, or "review this site too" |
| `POST /runs/{id}/sites/{sid}/decision` | `{decision, reason?}` | The decision record | **Built 17 Oct.** Kept beside the AI verdict (D14); `422` without a reason when they differ; the run becomes `decided` when every reviewed site is |
| `GET /runs/{id}/parcels` | — | GeoJSON of the run's candidate parcels: id, fate, rank, verdict, decision | **Built 17 Oct.** The Workspace map's parcels |
| `GET /runs/sample` | — | `{run_id, brief, status}` | **Built 17 Oct.** Public (D21); chosen with `python -m app.runs.sample <run_id>` |
| `GET /usage` | — | Today's use against the limits (D42) | **Built 17 Oct** |
| `POST /runs/{id}/sites/{sid}/memo` | — | `{markdown, sources, model, at}` | **Built 17 Oct.** Advance and Conditional decisions only; one Gemini Pro call over the record; code numbers the sources and appends the provenance; kept on the site |
| `POST /runs/{id}/whynot` | `{a, b}` | `{kind, higher, lower, steps, deciding_measure, gap, swap_at, explanation}` | **Built 17 Oct.** Code walks the brief's priorities with the ranking's tolerances; one Flash call explains; dropped and excluded sites explained too |
| `POST /region-requests` | `{place, lat?, lon?, note?}` | The request | **Built 17 Oct.** Code geocodes the place (D5) |
| `GET /region-requests` | — | Requests users have made, newest first, with any build started from each | **Built 17 Oct.** The admin view's list (D5) |
| `GET /screen/point` | `lat, lon, region` | Live facts for a point | Existing endpoint, kept for development and the known-answer tests; the region's bbox guard stays. Not called by the app inside a pack (D27) |
| `GET /quick-look` | `lat, lon` | Water today and 2050, floods within 1 km, land cover, WDPA areas within 10 km | **Built 17 Oct** (planned as `/screen/point?scope=global`). The quick look (D5, D27): sign-in, 20 per user per day, cached per H3 cell of resolution 7. No heat: a point's climate-model count takes too long |
| `POST /runs/{id}/ask` | `{question}` | `{answer, citations}` | Stretch (D18) |
| `GET /onboarding/stages` | — | The plan: every stage, its kind, whether it is built | Build screen (D31); open |
| `GET /onboarding/runs` | `region?` | Builds, newest first, with `stale` | Open today. Hackathon: sign-in required; everyone in the admin view sees every build (D36) |
| `GET /onboarding/runs/{id}` | `after` (last event number seen) | `{run, stages, events}` with only the new events | Polled once a second by the Build screen |
| `GET /onboarding/regions/{r}/recipe` | — | `{text, sha256, approval}` | Checkpoint A |
| `POST /onboarding/regions/{r}/approvals/recipe` | `{by, sha256}` | The approval | Today local admin only; hackathon: signed-in users in the admin view (D34). `409` if the recipe changed since it was shown (D33) |
| `POST /onboarding/regions` | `{state, country, request_id?}` | `{region, label, country, relation, extract, bbox}` | **Built 17 Oct.** Code defines the region (D35): Google Geocoding, then Nominatim for the boundary relation, then Geofabrik's index for the extract; writes region.yaml, a draft recipe and template rules (to the bucket when deployed) |
| `POST /onboarding/runs` | `{region, resume?, force?, refresh_osm?, request_id?}` | `202 {run_id, where, execution}` | **Built 17 Oct.** Any signed-in user (D34): 2 new builds a day each, 6 across everyone, 2 at once (D42); a queued run records who started it (D36). On a laptop a separate process; deployed, an execution of the Cloud Run Job `onboard`. `409` if a build of the region is running |
| `GET /onboarding/regions/{r}/review` | — | `{text, sha256, approval, drafts, approved_documents}` | **Built 17 Oct.** Checkpoint B: REVIEW.md and the draft documents |
| `POST /onboarding/regions/{r}/approvals/pack` | `{by, sha256, documents?}` | The approval | **Built 17 Oct.** Checkpoint B (D43): chosen drafts become approved sources, the rest rejected; `409` if REVIEW.md changed |

The `Brief` model is project.md §7's brief, with three fields added for the
parcel-based run (marked *new*):

```python
class Anchor(BaseModel):
    name: str                         # from the model
    lat: float | None = None          # set by code (Geocoding API), never by the model
    lon: float | None = None

class Brief(BaseModel):
    region: str | None = None         # set by code: the published pack containing the pin
    anchor: Anchor | None             # required
    max_distance_km: float | None     # required: the search circle's radius
    capacity_mw: float | None         # required: IT load
    online_year: int | None           # required
    min_area_ha: float | None         # required (new): land needed
    cooling: Literal["evaporative", "hybrid", "closed_loop", "compare"] | None   # required
    water_source: Literal["municipal", "recycled", "compare"] | None = None
    no_potable_water_for_cooling: bool | None = None
    max_grid_distance_km: float | None = None    # stage-1 rule R5 only if the user states it
    priorities: list[str] | None = None          # stage-2 order; None = default (open question #6)
    horizon_year: int = 2050
    heat_threshold_c: float = 32      # new: one of the thresholds in assumptions.yaml (D46)
    review_budget: int = 5            # new: how many sites the agents review (D7)
    clarify: list[str] = []           # questions for the user; nothing is guessed
```

The response also carries `field_sources`, mapping each field to
`user | answered | default | fixed`; the chips use it. A default is only ever
proposed: `max_grid_distance_km` becomes a rule only once the user accepts a
value.

---

## 10. Front end

React + Vite + TypeScript, served by Firebase Hosting (D19). Detail per screen in
[screens.md](screens.md).

| Screen | Listens to (Firestore) | Calls (API) | Map |
|---|---|---|---|
| Brief | `runs/{id}` (draft) | `/brief/turn`, `/regions/{r}/preview`, `/regions/{r}/build` (drawer), `/region-requests`, `/screen/point?scope=global` | Pin, circle, pack boundary |
| Pipeline | `runs/{id}`, `runs/{id}/sites`, `runs/{id}/events` (`orderBy ts`, `limitToLast 200`) | `/sites/{sid}/review` (retry), `/regions/{r}/build` (Region pack step) | — |
| Workspace | `runs/{id}/sites` | `/regions/{r}/layers/{layer}` | Hex layer, parcels, site markers |
| Dossier (popup) | `runs/{id}/sites/{sid}` | — (provenance from the pack's `sources.yaml`, served with the region) | Small site map |
| Decide | `runs/{id}/sites`, `runs/{id}/decisions` | `/decision`, `/memo`, `/whynot` | — |

Map stack: Google Maps JavaScript API vector map (needs a Map ID) with deck.gl
`GoogleMapsOverlay`, overlaid: deck.gl draws in its own canvas over the map (interleaved mode blanked the map in testing, 17 Oct); `H3HexagonLayer` (extruded for the
Today → 2050 animation), `GeoJsonLayer` for parcels and protected areas,
`ScatterplotLayer` for site markers.

---

## 11. Network: who calls whom, and how they prove who they are

| From | To | Protocol | Identity |
|---|---|---|---|
| Browser | Firebase Hosting | HTTPS | — |
| Browser | `/api/**` → `siting-api` | HTTPS, same origin through the Hosting rewrite (D20) | Firebase ID token in `Authorization` |
| Browser | Firestore | Firebase JS SDK (streaming) | Firebase Auth + security rules |
| Browser | Firebase Auth | Google sign-in popup | Google account |
| Browser | Maps JavaScript API | HTTPS | Browser key restricted to our domains |
| `siting-api` | Gemini (including Grounding with Google Search for the live check), Vertex AI Search | HTTPS (Google client libraries) | Its service account (Application Default Credentials) |
| `siting-api` | Public web pages found by the live check | HTTPS GET, size and time limits | None |
| `siting-api` | Firestore | Admin SDK | Its service account |
| `siting-api` | Geocoding API | HTTPS | Server API key from Secret Manager |
| `siting-api` | `siting-geo` | MCP over streamable HTTP | Google-signed ID token; `siting-geo` is private (IAM invoker only) |
| `siting-api` | Model Armor (`asia-south1`) | gRPC | Its service account (`modelarmor.user`); screens the brief chat (D49) |
| `siting-api` | Earth Engine | HTTPS | Service account, only for the quick look (`/screen/point`) |
| `onboard` | Geofabrik (OpenStreetMap extract), public web | HTTPS | None; one download per snapshot, fetches rate-limited and cached |
| `onboard` | Earth Engine, Cloud Storage, Vertex AI, Firestore | HTTPS | Its service account |

Every Google API is reached over its public endpoint, and IAM decides who may call
what. A VPC Service Controls perimeter was decided on 22 Nov and dropped for the finals on
2 Dec (D49); none exists. `siting-api` must allow
unauthenticated invocation because Firebase Hosting calls it publicly; the app
checks the Firebase ID token itself.

---

## 12. Deployment

> **As deployed 17 Oct** (commands in the runbook §4):
> - `siting-api` (Cloud Run, asia-south1): CPU always allocated, at least one
>   instance, 900 s timeout (D11); its own service account; env
>   `SITING_RUN_STORE=firestore`, `SITING_PACK_BUCKET`, `ONBOARDING_JOB=onboard`,
>   `SITING_REQUIRE_SIGNIN=1`; the geocoding key from Secret Manager.
> - `onboard` (Cloud Run Job, same image): command `python -m onboarding.run`, the
>   API overrides the arguments per build; 16 GiB, 4 CPU (the OpenStreetMap extract
>   is read from the container's in-memory disk), no retries; its own service account.

```mermaid
flowchart LR
  subgraph P["Google Cloud project"]
    subgraph RUNR["Cloud Run · asia-south1"]
      API["siting-api<br/>public, app checks tokens<br/>min 1 · CPU always on · timeout 900 s"]
      GEO["siting-geo · MCP<br/>private: IAM invoker only"]
      JOB[["onboard · job<br/>task timeout 6 h"]]
    end
    AR["Artifact Registry<br/>one image, three entry points"]
    FS[("Firestore")]
    GCS[("Cloud Storage")]
    SM["Secret Manager"]
    VX["Vertex AI"]
    EE["Earth Engine"]
  end
  subgraph FB["Firebase, same project"]
    HOST["Hosting"]
    AUTH["Auth"]
  end
  HOST -->|"/api/**"| API
  API -->|"ID token"| GEO
  API --> FS
  API --> VX
  API --> SM
  JOB --> EE
  JOB --> GCS
  JOB --> VX
  JOB --> FS
  AR -.-> API
  AR -.-> GEO
  AR -.-> JOB
```

**One container image, three entry points:** `uvicorn app.main:app` (siting-api),
`python -m geo_mcp.server` (siting-geo), `python -m onboarding.run`
(onboard). Cloud Build builds it from the repo's Dockerfile on every
`gcloud run deploy --source .`. Today's Dockerfile copies `app/` and `regions/`;
add `onboarding/` and `geo_mcp/` to it when they exist, and `apt-get install
osmium-tool` for the extract (D22). The existing CORS
middleware in `app/main.py` becomes unnecessary once the `/api` rewrite is live;
keep `localhost:5173` for Vite during development.

```bash
# siting-api (CPU always allocated so background review isn't throttled — D11)
gcloud run deploy siting-api --source . --region asia-south1 \
  --no-cpu-throttling --min-instances 1 --timeout 900 --memory 2Gi \
  --set-env-vars GOOGLE_GENAI_USE_VERTEXAI=TRUE,GOOGLE_CLOUD_PROJECT=<PROJECT>,GOOGLE_CLOUD_LOCATION=global,MODEL_FLASH=<id>,MODEL_PRO=<id> \
  --set-secrets GEOCODING_API_KEY=geocoding-key:latest

# siting-geo (private)
gcloud run deploy siting-geo --source . --region asia-south1 --no-allow-unauthenticated \
  --command python --args=-m,geo_mcp.server
gcloud run services add-iam-policy-binding siting-geo --region asia-south1 \
  --member=serviceAccount:<API_SA> --role=roles/run.invoker

# onboard (job): memory and CPU for osmium and the local joins
gcloud run jobs deploy onboard --source . --region asia-south1 \
  --command python --args=-m,onboarding.run --task-timeout 6h --max-retries 1 \
  --memory 8Gi --cpu 4

# front end
cd web && npm run build && cd .. && firebase deploy --only hosting,firestore:rules
```

`firebase.json` (the rewrite that makes one origin):

```json
{
  "hosting": {
    "public": "web/dist",
    "rewrites": [
      { "source": "/api/**", "run": { "serviceId": "siting-api", "region": "asia-south1" } },
      { "source": "**", "destination": "/index.html" }
    ]
  },
  "firestore": { "rules": "firestore.rules" }
}
```

FastAPI mounts its routes under `/api` so the same paths work through the rewrite
and locally.

**Service accounts and roles.** For the 4 Oct milestone the existing default
compute service account is fine with these roles added; split into one account
per service in hardening (build plan step 17).

| Account | Roles |
|---|---|
| siting-api | Vertex AI User · Discovery Engine Viewer · Cloud Datastore User (Firestore) · Secret Manager Secret Accessor · Earth Engine Resource Viewer + Service Usage Consumer (for `/screen/point`) · Cloud Run Invoker on siting-geo |
| siting-geo | none beyond defaults (reads the pack baked into the image) |
| onboard | Earth Engine Resource Writer · Storage Object Admin on the packs bucket · Discovery Engine Editor · Cloud Datastore User · Vertex AI User · Service Usage Consumer |

**Model IDs** live in environment variables (`MODEL_FLASH`, `MODEL_PRO`); check
the current IDs in Vertex AI before deploying. Use the `global` location for
Gemini unless a regional endpoint is needed.

---

## 13. Operations

| Concern | How |
|---|---|
| Logs | Structured JSON to stdout (`severity`, `message`, `run_id`, `site_id`); Cloud Logging collects them |
| Product-level trace | Firestore events: what the Pipeline screen shows and what "Ask about this run" reads |
| Developer trace | `adk web` locally; optional OpenTelemetry export to Cloud Trace |
| Cost per run | Sum `usage_metadata` tokens per run into `runs/{id}.usage`; shown on Pipeline and in the deck. **Measured 16 Oct** (Navi Mumbai, 80 km, 200 MW, hybrid, recycled; run `20261015-e6e013`): 5 sites in 781 s, 159 model calls, 1.14 M tokens in and 0.16 M out, **$3.19** (about $0.64 a site); the critic approved 3 of 5 and left real evidence objections open on the other 2. Prices: Flash $1.50 / $7.50 and Pro $2 / $12 per million tokens in / out (billing catalogue, 15 Oct) |
| Guardrails | Review budget ≤ 5 sites, ≤ 3 in parallel, ≤ 3 critic rounds, a token cap per run, the budget alert |
| Gemini 429s | Retries with backoff on every model call (`app/agents/__init__.py`, built 15 Oct after a 429 failed a site); the semaphore keeps load steady |
| Search finds nothing | Agents must say "no evidence found"; the critic checks it |
| A site's review fails | Event `error`, site review status `failed`, "Retry" on Pipeline |
| Cold starts | `--min-instances 1` during judging and the finale |
| Earth Engine down | Doesn't affect runs in a published region (D2); only the quick look |
| Earth Engine quota | Build: pilot, projection and budget guard per export, cache by content hash, EECU recorded per export (D23). Run: quick look limits and cache (D27). Watch the completed-EECU metric in Cloud Monitoring |
| OpenStreetMap | One extract per onboarding run, date and hash in the pack; no Overpass in any stage (D22) |
| Live check | Off switch per run; 2 calls per agent per site; results labelled unreviewed (D28) |
| Tests | Known-answer tests on pack facts; unit tests on the funnel (same input, same output); agent evals with seeded faults (`eval/`); Playwright on the demo path after every deploy |
| Sample run | `scripts/make_sample_run.py` runs one real run and marks it `is_sample: true`; the landing page opens it instantly |

---

## 14. Tech stack

**Back end (Python 3.11+)**

| Library | For |
|---|---|
| `fastapi`, `uvicorn` | The API |
| `pydantic` v2 | Every contract: Brief, site record, events, pack files |
| `google-adk` | Agents and workflow agents |
| `google-genai` | Direct Gemini calls (brief, memo, explanations) |
| `google-cloud-discoveryengine` | Vertex AI Search queries (our search tools) |
| `google-cloud-firestore` / `firebase-admin` | Writes, and verifying Firebase ID tokens |
| `shapely` 2, `pyproj` | Spatial index, point-in-polygon, geodesic distance |
| `h3` (v4) | Hex layers at build time |
| `rasterio` | Reading exported rasters for the local joins (build time) |
| `osmium-tool` (apt) | Clipping and filtering the OpenStreetMap extract (build time) |
| `pypdf` | Text from fetched PDFs (scanned or legacy-font pages go to Gemini) |
| `earthengine-api` | Build-time facts; `/screen/point` |
| `mcp` (FastMCP) | The geo server |
| `httpx` | Geocoding, the extract download, page fetches |
| `pytest` | Tests |

**Front end (TypeScript)**

| Library | For |
|---|---|
| React + Vite | The app |
| `react-router` | The four screens and the dossier route |
| `firebase` (JS SDK) | Auth and Firestore `onSnapshot` |
| `@vis.gl/react-google-maps` | Google Maps in React |
| `@deck.gl/google-maps`, `@deck.gl/geo-layers`, `@deck.gl/layers` | Overlay, H3 hexes, GeoJSON, markers |
| Plain CSS with design tokens from the mockup | Styling (no UI kit needed) |
| Playwright | End-to-end test and demo recording |

---

## 15. Repository layout

```
siting/
├── project.md
├── docs/                 architecture, decisions, screens, stack-primer, plan-to-oct4, build-plan, ...
├── regions/maharashtra/  region pack (§8.1): + parcels.geojson, parcel_facts.json, layers/, assumptions.yaml; − candidates.csv
├── onboarding/
│   ├── run.py            stage runner (built: stages 0, A, 2, 4, 5, 6, 8, 9)
│   ├── approve.py        sign a checkpoint; approvals.py keeps regions/<name>/approvals.yaml
│   ├── stages/           built: s00_define, cp_recipe, s02_boundary, s04_protected (+ zones), s06_grid, s08_parcels, s09_facts; planned: s01_scout, s07_documents, s10_layers … s13_publish
│   ├── adapters/         built: osm_extract, earth_engine
│   ├── geo.py            projections, GeoJSON in and out
│   ├── pull.py           draft pack files → regions/<name>/ for review
│   ├── fetch_sources.py  fetch approved documents, record hash and size in sources.yaml
│   ├── corpus.py         approved documents → private bucket → Vertex AI Search
│   └── agents/           planned: scout.py, document_collector.py, tools.py, query_plan.py
├── app/
│   ├── main.py           FastAPI app, routes under /api
│   ├── auth.py           Firebase ID token check (or the local user with SITING_LOCAL_ADMIN=1)
│   ├── geocode.py        Google Geocoding, key from Secret Manager
│   ├── models.py         Brief, SiteRecord, RunEvent, pack contract
│   ├── regions.py        loads packs (published only, unless drafts are allowed); spatial index
│   ├── api/              built: onboarding.py, runs.py, brief.py; planned: regions.py, decisions.py
│   ├── screening/        CODE ONLY, no model calls: funnel.py, rules.py, pareto.py, ee_client.py
│   ├── agents/           pipeline.py (agents, instructions, the code check), schemas.py; __init__.py (models, retries)
│   │   └── tools/        site.py (site_facts, water_*, power, precedents_near), search.py, live.py (news_since_pack); planned: consult.py
│   ├── runs/             service.py (create, screen), review.py (background review, events, usage), brief.py, store.py (Firestore / memory)
│   └── store.py          onboarding run records: a local file store now, Firestore later (D30)
├── geo_mcp/server.py     MCP server over app/agents/tools/geo.py
├── web/                  React + Vite app; web/dist is what Hosting serves
├── eval/                 cases.jsonl, faults.jsonl, run_eval.py
├── tests/                known answers, pack stages, funnel, brief, runs API, the code check
├── firebase.json, firestore.rules, Dockerfile, requirements*.txt
```

The rules the layout enforces: nothing under `app/screening/` imports a model
client; no region is hard-coded; packs come out of onboarding stages, never hand
edits outside the two checkpoints.

---

## 16. What we deliberately don't use

Each of these is a real Google product that a reviewer might expect. We leave it
out because the problem doesn't need it yet, and we can say what would trigger
adding it.

| Not used | Why not | We'd add it when |
|---|---|---|
| Vertex AI Agent Engine | Cloud Run is required by the competition and keeps API and agents in one place | Many concurrent users need managed sessions and memory |
| Cloud Tasks / Pub/Sub | Background tasks on an always-on instance are enough for one run at a time (D11) | Several runs at once, or retries across restarts |
| Cloud Workflows / Composer / Vertex AI Pipelines | A stage runner with Firestore status handles one or two regions (D4) | Many regions on a schedule |
| BigQuery | A region's parcels fit in memory | Country-scale parcels or analytics across runs |
| A vector database | Vertex AI Search does chunking, hybrid search and re-ranking | We can show Vertex AI Search is the bottleneck |
| WebSockets | Firestore `onSnapshot` already streams changes | Never, for this app |
| VPC / private networking | All calls go to Google APIs with IAM | We handle private data. A VPC Service Controls perimeter was decided on 22 Nov and dropped for the finals on 2 Dec (D49) |
