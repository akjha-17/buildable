# Concepts — what you need to understand, in depth

> The technical ideas behind Buildable (siting under constraints), explained from first
> principles and then tied to our product. Read a section before the build step
> that needs it ([build-plan.md](build-plan.md) links here).
> Each section ends with questions you should be able to answer out loud —
> which is also how you prepare for the finale Q&A.
> **Last updated:** 2026-09-22 (added §15, onboarding)

**Order to read:** 1 → 2 → 3 → 4 in the first week. The rest when the build
reaches them. Water and cooling domain knowledge lives in
[japac-domain.md](japac-domain.md#water-and-cooling-basics).

**New to agents or to Google Cloud?** Start with
[stack-primer.md](stack-primer.md): each idea in general terms, then the Google
product, then where it is in our system. How everything fits together is in
[architecture.md](architecture.md).

---

## 1. How a language model actually behaves

**What it is.** A large language model (Gemini, here) predicts the next token —
a chunk of a word — given everything before it, over and over, until it stops.
Everything else (answers, tool calls, JSON) is built on that one operation.

**How it works, in the parts that matter to us**

- **Context window.** The model sees only what is in the current request: system
  instructions, the conversation, tool results, retrieved documents. It has no
  memory between requests unless *you* put things back into the context. When an
  agent "remembers", your code is re-sending state.
- **Training knowledge vs context knowledge.** The model knows things from
  training (general, possibly out of date, unverifiable) and things you hand it
  in context (specific, current, citable). Our product must answer from context.
  India's 2031–35 NDC was submitted in April 2026; a model trained earlier knows
  nothing about it unless we retrieve it.
- **Why it hallucinates.** The model is trained to produce plausible text. When
  the context lacks the answer, the most plausible continuation is often a
  confident, specific, wrong one. It does not "know that it doesn't know" by
  default. Our defences: retrieval (give it the answer), citation requirements
  (make unsupported claims visible), and a critic (catch what slips through).
- **Why it is bad at geometry and arithmetic.** It processes text tokens, not
  coordinates. "19.07, 72.87 is inside this polygon" is a pattern guess, not a
  computation. Research on spatial reasoning shows large errors on exactly this
  kind of question. Hence our invariant: code does geometry and maths.
- **Temperature.** Controls randomness in picking tokens. Low (0–0.3) for
  extraction, classification and critique — you want the same answer twice.
  Higher only for creative drafting, which we barely do.
- **Flash vs Pro.** Flash is fast and cheap; Pro reasons more carefully and costs
  more. Current Flash models beat the previous generation's Pro. Default to
  Flash; use Pro where judgement decides the outcome (our critic, the memo).

**How we use it.** Gemini never sees a question it can answer only from memory.
Every agent gets the specific numbers and passages it needs, through tools.

**Mistakes to avoid**
- Asking the model for a number it should have been given ("what is the water
  stress in Thane?").
- Treating a fluent answer as a correct one.
- Putting critical rules only in a long prompt and hoping. Rules that matter are
  enforced in code (schemas, validators, the critic).

**Check yourself**
1. Why does our water agent never estimate a water-stress number itself?
2. What would change if we raised the critic's temperature to 1.0?
3. Where does an agent's "memory" actually live?

---

## 2. Structured output: making the model return data

**What it is.** Instead of free text, you give the model a schema (a pydantic
model or JSON schema) and it returns JSON that matches it. On Vertex AI this is
`response_mime_type="application/json"` plus `response_schema`.

**How it works.** The model's token choices are constrained so the output parses
into your schema. You get valid structure, but *not* guaranteed-correct content:
a field can be well-formed and wrong.

**How we use it**
- **The brief** (step 5): free text → `Brief` object → editable chips.
- **Agent outputs**: claims as `{claim, document, clause, url}` objects, not
  paragraphs. Structured claims can be checked by code: is there a URL? Does the
  clause exist in the retrieved passage?
- **The critic's verdict**: `{pass: bool, objections: [{claim_id, reason}]}`, so
  the loop logic is code, not prose parsing.

**The trick that makes it safe:** give every schema a way to say "I don't know".
`Brief` has nullable fields and a `clarify: list[str]`. Without an escape hatch,
the model fills required fields with guesses.

**Mistakes to avoid**
- Required fields with no null option → invented values.
- Huge nested schemas in one call. Split into steps.
- Assuming valid JSON means valid facts. Validate content with code.

**Check yourself**
1. The user writes "near Mumbai". What should the `Brief` contain, and why?
2. Why is a structured claim easier for the critic to check than a paragraph?

---

## 3. Tool calling: the loop underneath every agent

**What it is.** You describe functions to the model (name, description,
parameters). The model can respond with "call `water_stress(site_id='S07')`"
instead of text. *Your code* runs the function and sends the result back. The
model then continues, possibly calling more tools, until it writes a final answer.

**How it works — the loop, step by step**

```
1. You send: instructions + user request + tool definitions
2. Model replies: tool_call(name="water_stress", args={"site_id": "S07"})
3. Your code runs water_stress("S07") → {"baseline": 2.1, "y2050": 3.8}
4. You send the result back as a tool response
5. Model replies: either another tool_call (go to 3) or final text
```

The model never runs code. It only asks. That is why tools are safe places to
put deterministic logic: the numbers come from your function, not the model.

**Why descriptions matter so much.** The model chooses tools by reading their
names, docstrings and parameter descriptions. A vague docstring ("gets data")
produces wrong or missing calls. Write tool descriptions like API docs for a
careful stranger: what it returns, units, when to use it, when not to.

**How we use it.** Every number in agent output comes through a tool call:
`screen_site`, `water_stress`, `nearby_protected_areas`, and search over the
policy and community corpora.

**Do this once by hand** (build plan step 8, learning day 2): call Gemini with
two function declarations and run the loop yourself in 40 lines of Python. After
that, ADK stops being magic.

**Mistakes to avoid**
- Tools that do too much ("analyse_site" that returns an essay). Tools should
  return facts; agents reason.
- Returning huge payloads. Return what the model needs, in units it can read.
- No error shape. Return `{"error": "site not found"}` rather than raising, so
  the model can recover.

**Check yourself**
1. Who executes a tool: the model or your code?
2. Why is it safe for `screen_site` to be the only source of protected-area facts?
3. What happens to answer quality if a tool's docstring is wrong?

---

## 4. Agents vs workflows, and the ADK building blocks

**What it is.** A *workflow* is a fixed sequence you write: step A, then B, then
C. An *agent* decides its own next step from what it observes (usually by
choosing tools in the loop above). Most real systems are workflows with a few
agentic steps. Knowing which parts are which is a sign of maturity to judges.

**Our system, honestly labelled**
- Stage 1–2 screening: **workflow** (pure code, fixed).
- Research specialists: **agents** (each decides which tools to call and how often).
- The order research → adjudicate → critique: **workflow** (fixed by us).
- The critic loop: **agentic** (the critic decides whether to stop).

**ADK building blocks (Python)**

| Block | What it does | Where we use it |
|---|---|---|
| `LlmAgent` | A model + instructions + tools. Runs the tool loop. | Each specialist, adjudicator, critic |
| `SequentialAgent` | Runs sub-agents in order | research → adjudicate → review |
| `ParallelAgent` | Runs sub-agents at the same time | water ∥ policy ∥ community |
| `LoopAgent` | Repeats sub-agents until one signals exit or max iterations | adjudicator ↔ critic |
| `output_key` | Saves an agent's final answer into session state | Specialists write findings the adjudicator reads |
| State templating | `{water_findings}` in an instruction is filled from state | Adjudicator and critic read upstream results |
| Callbacks | Hooks before/after model and tool calls | Write progress events to Firestore; enforce rules |
| `adk web` | Local UI showing every step, tool call and state change | Debugging and deck screenshots |

**How data flows between agents.** Not by agents "talking". Each writes its
output into shared session state under a key; later agents read those keys.
This is inspectable, which is good: you can show the exact hand-off.

**Why five agents and not one.** One agent with every tool and one giant prompt
has to juggle raster numbers, legal text and community records in one context,
and its errors are hard to locate. Separate specialists each have a narrow
instruction, their own tools and a smaller context, and each can be evaluated on
its own. The honest test: if you could delete an agent and merge its instructions
into another with no loss, you should.

We applied that test ourselves. An earlier "hydrology" agent only restated
numbers that code had already computed, so it was decoration. It became a
**water agent**, which answers a real question: does documented supply cover
demand through 2050 under the chosen cooling approach? A separate "reviser" was
also dropped, because the adjudicator can revise its own draft from the critic's
objections.

**Not everything that calls a model is an agent.** Parsing the brief, writing the
lens summary and explaining "why not?" are single model calls: no tools, no
loop, no decisions about what to do next. Calling them agents inflates the count
and invites the question "what does this agent decide?"

**Mistakes to avoid**
- Agents that exist for the diagram. Judges read repos.
- Parallel agents writing to the same state key.
- Loops without a hard `max_iterations`.

**Check yourself**
1. Which parts of our system are workflow and which are agentic?
2. How does the adjudicator get the water agent's findings?
3. What stops the critic loop from running forever?

---

## 5. Retrieval and grounding (RAG)

**What it is.** Retrieval-augmented generation: before the model answers, find
the relevant passages in your documents and put them in the context. The model
answers from those passages and cites them.

**How it works under the hood**

1. **Chunking.** Documents are split into passages (a few hundred words), ideally
   along structure — sections, clauses — not arbitrary character counts. A
   policy clause split across two chunks is a clause you will never retrieve
   whole.
2. **Embeddings.** Each chunk is turned into a vector: a list of numbers placing
   it in a space where similar meanings sit close together.
3. **Retrieval.** The question is embedded the same way; the nearest chunks are
   returned. Good systems combine this with keyword search (hybrid), because
   clause numbers and names ("Rule 7(2)", "MIDC") are exact-match things that
   embeddings handle poorly.
4. **Re-ranking.** A second, more careful model re-orders the top results.
5. **Grounded generation.** The model answers using only the returned passages,
   citing them.

**Vertex AI Search** does 1–4 for you: upload documents to Cloud Storage, create a
data store, import, query. It returns passages with document references, which
is what citations need. Build your own vector store only if you can measure a
retrieval problem that Vertex AI Search cannot fix.

**How we use it.** Three data stores:
- **policy:** NDC 2031–35, state policies, SOPs and power documents
- **water supply:** city allocations, industrial-estate water terms,
  recycled-water availability, groundwater status
- **community:** SEAC minutes, hearing records, news in English and Marathi

Separate stores keep policy answers from citing newspapers and vice versa, and
give each agent its own evidence.

**Metadata matters.** Store `issuer, date, jurisdiction, doc_type` with each
document. "Draft SOP announced by MPCB, not enacted" and "enacted state policy"
must never be cited as if they had equal force.

**Mistakes to avoid**
- Judging retrieval by the final answer. Test retrieval *alone* first (step 7's
  20 known questions).
- Mixing drafts, press reports and enacted law without labels.
- Letting the model answer when retrieval returned nothing. The right output is
  "no evidence found".

**Check yourself**
1. Why might a clause number be missed by embedding search?
2. What should the policy agent say when search returns nothing?
3. How would you tell whether a wrong answer was a retrieval failure or a
   generation failure?

---

## 6. MCP (Model Context Protocol)

**What it is.** An open standard for connecting AI applications to tools and
data. An **MCP server** exposes capabilities; an **MCP client** (inside an agent
framework, an IDE, or another assistant) discovers and calls them. Think of it as USB-C for
tools: any compliant client can use any compliant server.

**What a server can expose**
- **Tools** — functions the model can call (`screen_site`).
- **Resources** — readable data (a dataset description, a site record).
- **Prompts** — reusable prompt templates.

**Transports.** Local servers talk over stdin/stdout. Remote servers talk over
HTTP ("streamable HTTP"; older servers used server-sent events). Ours is remote,
on Cloud Run.

**Why we use it, honestly.** We could call Python functions directly. We put the
spatial layer behind MCP because:
- It draws a hard boundary: agents *cannot* do geometry; they can only ask the
  geo server, which is deterministic.
- Any other client can use the same tools — a coding agent, another team's agent,
  a future partner — without our agent code. You can demonstrate this live.
- It is independently deployable, testable and versionable.

That third point is why it earns technical-merit credit: it is a real design
boundary, not decoration.

**Security.** An MCP server runs actions on your behalf. Ours spends Earth Engine
quota. It must require authentication (Cloud Run IAM identity tokens), and its
tools should be read-only.

**Check yourself**
1. What is the difference between an MCP tool and an MCP resource?
2. Why is the geo server a separate service rather than a module?
3. What would go wrong if the MCP endpoint were public?

---

## 7. Geospatial fundamentals

**Vector vs raster**
- **Vector** data is shapes: points (a site), lines (a river), polygons (a
  protected area, a water basin). Protected areas and Aqueduct basins are vector.
- **Raster** data is a grid of pixels, each with a value: land cover class,
  surface-water occurrence, elevation. Resolution is the pixel size (10 m, 30 m,
  1 km). Satellite-derived layers are raster.

**Coordinates and projections.** Latitude/longitude (WGS84, EPSG:4326) are
angles on an ellipsoid, not distances. One degree of longitude is ~111 km at the
equator and shrinks toward the poles. Never compute distance as
`sqrt(dlat² + dlon²)`. Use geodesic distance — Earth Engine's
`geometry.distance()` does this correctly.

**Order bug everyone makes.** GeoJSON and Earth Engine take `[lon, lat]`. Humans
write `lat, lon`. A swapped point in India lands in the ocean or in Russia.

**Buffers and predicates.** A *buffer* grows a shape by a distance ("everything
within 1 km of this wetland"). *Predicates* are yes/no tests: contains,
intersects, within distance. Every hard exclusion in our product is a predicate —
which is exactly why it must be code.

**Scale and the ecological fallacy.** Aqueduct water stress is computed per
sub-basin — areas of hundreds to thousands of square kilometres. Every point in a
basin gets the same number. That is fine for screening a region and wrong for
certifying a parcel. Saying this plainly is part of the product (project.md §2.5).

**Tiles.** Web maps load images in 256×256 squares indexed by zoom `z` and
position `x, y`. Earth Engine can render any layer into tiles on demand, which is
how a planetary dataset shows up on a Google Map.

**Check yourself**
1. Is a protected area vector or raster? Is land cover?
2. Why can't two sites in the same basin have different Aqueduct scores?
3. Why is `sqrt(dlat² + dlon²)` wrong for distance?

---

## 8. Earth Engine: how it actually runs

**The single most important idea: your Python code does not compute anything.**
`ee.FeatureCollection(...)`, `.filterBounds(...)`, `.map(...)` build a
*description* of a computation on your machine. Nothing runs until you ask for a
result (`getInfo()`, an export, or a map tile). Then the description is sent to
Google's servers, which run it in parallel next to the data.

**Consequences**
- **You cannot use Python `if` on server values.** `if inside:` tests a Python
  object, not the answer. Use `ee.Algorithms.If(...)` or bring the value back
  with `getInfo()` first.
- **Loops are slow; `map` is fast.** A Python loop calling `getInfo()` 40 times
  is 40 round trips. Put all sites in one FeatureCollection, `map` the check over
  it, and `getInfo()` once.
- **Reducers** summarise many values into one: `reduceRegion(ee.Reducer.mean(),
  geometry, scale)` averages a raster inside a shape. `scale` is the pixel size in
  metres at which it computes — always set it explicitly.
- **Quotas and timeouts.** Interactive requests must finish within 5 minutes,
  with about 40 at once per project. Big jobs use batch exports (to Cloud
  Storage or BigQuery), about 2 running at once per project. Noncommercial
  projects get a monthly compute quota measured in EECU-hours (150 on the
  Community tier, 1,000 on Contributor); past it, work slows down rather than
  stopping.
- **Cost isn't time.** Earth Engine runs your work on many machines at once, so
  a 4-minute export can use tens of EECU-hours (Google's own example: 34.47). Read
  the compute from the finished task, not the clock.
- **Our pattern** ([pack-build.md](pack-build.md)): export each dataset once per
  region as a surface, measured on a pilot area first and capped by a budget,
  cached by content hash; then join parcels to the surfaces in code. Cost depends
  on area and resolution, not on the number of parcels or runs.

**Datasets we use**
- `WCMC/WDPA/current/polygons` — protected areas. Useful fields include `NAME`,
  `DESIG_ENG` (designation, e.g. national park, Ramsar site), `STATUS`, `IUCN_CAT`,
  `ISO3`. **For India it holds only international designations** (Ramsar, World
  Heritage, Biosphere): India restricts its ~900 national protected areas from
  the public WDPA release, which is the one Earth Engine carries.
- OpenStreetMap parks and sanctuaries, built into
  `regions/<region>/protected_areas.geojson` from a downloaded OpenStreetMap
  extract and joined to parcels in code. It fills that gap. It's
  volunteer-mapped, so screening grade only, and licensed under ODbL.
- A lesson from this: a global dataset can be complete in one country and
  nearly empty in the next. Known-answer tests (points whose answer you already
  know) catch this on day one.
- `WRI/Aqueduct_Water_Risk/V4/baseline_annual` and `.../future_annual` — water
  risk per basin. Future data has optimistic, business-as-usual and pessimistic
  scenarios for 2030, 2050 and 2080. Check exact property names in the catalogue.
- `GLOBAL_FLOOD_DB/MODIS_EVENTS/V1` — 913 mapped flood events (2000–2018,
  250 m), one image per event. With JRC Global Surface Water's permanent-water
  mask, it tells you whether a site has flooded.
- `NASA/GDDP-CMIP6` — daily climate projections from many models and scenarios
  (~25 km). We count days above a temperature threshold. Filter by the `model`
  and `scenario` properties, and use several models rather than one.

**Check yourself**
1. Why does `if WDPA.filterBounds(pt).size().gt(0):` not work?
2. Why export a surface and join parcels locally instead of computing each
   parcel in Earth Engine?
3. What does `scale` mean in `reduceRegion`?

---

## 9. Decision models without made-up weights

**The problem.** The obvious design is a weighted sum:
`0.3 × water + 0.25 × policy + ...`. The first judge who asks "why 0.3?" finds
that the "intelligent" system is a spreadsheet with arbitrary numbers. Worse, it
adds quantities with no common unit (water stress scores plus "community risk").

**Our three-stage model**

1. **Hard feasibility** (code). Pass/fail rules written in the region's
   `rules.yaml`: inside a protected area, inside a notified eco-sensitive zone,
   within 50 m of mangroves, past the flood threshold, and grid too far if the
   brief sets a limit. Failing any rule eliminates the site, with the rule and
   the value recorded. A policy prohibition belongs here only once it has been
   written into `rules.yaml`; until then the policy agent handles it in stage 3.
2. **Resilience** (code). Compare survivors on measured quantities: water stress
   today and in 2050, distance to a high-voltage substation (heat is shown, not
   compared: D45),
   and how many are within 10 km. Use **Pareto
   dominance**: drop a site only if another site is at least as good on every
   metric and better on at least one. What survives is a genuine trade-off set.
   Order it by the user's stated priorities, with a tolerance so near-ties stay
   ties.
3. **Readiness** (agents + critic). For the shortlist: what policy obligations
   apply, what concerns are documented, what must the developer commit to, how
   confident is the evidence, what diligence is still open. The verdict is
   categorical — Advance / Conditional / Do not advance — with reasons, not a score.

**Sensitivity analysis powers "why not Site B?"** For two sites, compute which
metric separates them and how much it would need to change for their order to
flip. That is arithmetic: code does it. Gemini then explains the computed result
in a sentence. The model explains the maths; it never does the maths.

**Uncertainty as an output.** Each dossier states evidence confidence and
unresolved questions ("parcel-level groundwater data unavailable"). A tool that
says what it doesn't know is more trustworthy than one that always has a number.

**Check yourself**
1. Site A: water 2.1, hazard low. Site B: water 3.4, hazard low. Site C: water
   1.8, hazard high. Which does Pareto dominance remove?
2. Why is the final verdict categorical rather than a score?
3. Who computes "Site B would overtake if its 2050 stress were below X"?

---

## 10. State, sessions and long-running work

**Session state (ADK).** A session holds the conversation events and a state
dictionary for one run. Agents read and write state keys; that is how findings
pass between them. By default ADK keeps sessions in memory — fine locally, fatal
on Cloud Run, where instances disappear.

**Why Firestore.** Cloud Run instances are ephemeral and may scale to zero.
Anything that must survive — projects, runs, site records, approvals, progress
events — lives in Firestore. ADK also offers persistent session services; either
way, nothing important lives only in process memory.

**Live progress without websockets.** The backend appends events to
`runs/{id}/events`. The browser subscribes with Firestore's `onSnapshot` and
receives each event as it is written. You get a live activity panel from a
database you already have.

**Long-running requests on Cloud Run.** A full analysis takes a minute or more.
Three options:
- Keep the HTTP request open while the pipeline runs (raise the timeout). Simple.
- Return immediately and keep working — only safe with instance-based billing
  ("CPU always allocated"), because otherwise CPU is throttled after the response.
- Hand the work to Cloud Tasks or a Cloud Run job. Most robust; more setup.

**Decided 2026-10-01 (D11):** the second option. `POST /runs/{id}/start` runs
the deterministic funnel, returns `202`, and reviews the shortlist as a
background task; `siting-api` is deployed with CPU always allocated, at least one
instance and a 900 s timeout. The first option doesn't fit because Firebase
Hosting's rewrite to Cloud Run times out at 60 seconds. Cloud Tasks is the scale
path if several runs ever overlap.

**Check yourself**
1. Where do the water findings live between the water agent and the
   adjudicator?
2. What happens to in-memory sessions when Cloud Run scales to zero?
3. Why might background work stall after you return `202 Accepted`?

---

## 11. Serverless containers: Cloud Run

**What it is.** You give Google a container image; it gives you an HTTPS URL. It
starts instances when requests arrive and stops them when idle (scale to zero),
so an idle demo costs almost nothing.

**Things that bite**
- **Stateless.** Any instance can serve any request; local files and memory
  vanish. Hence Firestore and Cloud Storage.
- **Cold starts.** The first request after idle waits for a container to start.
  Set a minimum of one instance during judging and the finale.
- **Timeouts.** Requests have a configurable maximum; set it for your analysis
  length.
- **Concurrency.** One instance can serve many requests at once. Heavy agent runs
  may need lower concurrency or more memory.
- **Service identity.** Each service runs as a service account. Grant it only
  what it needs (Vertex AI user, Firestore user, Earth Engine access). One line
  in the deck; not a week of work.

**Deploying.** `gcloud run deploy --source .` builds with Cloud Build and deploys
in one command. ADK also has a `adk deploy cloud_run` helper.

**Check yourself**
1. Why does min-instances = 1 matter on finale day?
2. Where must uploaded or generated files go?

---

## 12. Cloud projects, identity and credentials

- **Project.** The container for billing, APIs and resources. Everything we
  build lives in one project.
- **APIs** are off until enabled per project.
- **Application Default Credentials (ADC).** Client libraries look for
  credentials automatically: your user login locally
  (`gcloud auth application-default login`), the service account on Cloud Run.
  No keys in code.
- **Service accounts** are identities for software. Grant roles to them, not
  broad owner access.
- **Secret Manager** holds anything secret. The Maps browser key is not secret
  (it ships to browsers) but must be restricted to your domains.
- **Budget alerts** tell you before a runaway loop costs real money.

**Check yourself:** How does the Cloud Run service authenticate to Vertex AI
without a key file?

---

## 13. Observability: traces and cost

**Traces.** A trace records every step of a run: which agent ran, which tools it
called with what arguments, what came back, how long each took, how many tokens
each model call used. ADK emits these (and can export OpenTelemetry to Cloud
Trace). `adk web` shows them locally.

**Why it matters three times over**
1. Debugging: find which agent introduced a bad claim.
2. Evidence: a trace screenshot proves the multi-agent design is real.
3. Cost: sum token usage per run → cost per analysis, a number for the deck.

**Check yourself:** How would you find out which agent made an analysis slow?

---

## 14. Evaluation: proving it works

**Why.** "It seems to work" is not evidence. A small, honest test set turns
claims into numbers, and almost no hackathon team has one.

**What we measure** (build plan step 15): exclusion accuracy (should be 100% —
it's code), retrieval hit rate, citation support, critic catch rate with the
critic on vs off, verdict agreement with hand labels, latency and cost.

**Seeded-fault testing.** Take correct drafts and break them deliberately:
remove a citation, swap 2050 for baseline, add a commitment that answers no
concern, hide an exclusion. Count what the critic catches. This measures the
critic directly, rather than hoping real errors happen to occur during testing.

**Model-as-judge, carefully.** You can ask a model "does this passage support
this claim?" at scale, but check a sample by hand and report agreement. A judge
you haven't validated is just another unverified model.

**Check yourself**
1. Why seed faults rather than wait for natural errors?
2. Why is exclusion accuracy expected to be 100%, and what would it mean if it
   weren't?

---

## 15. Build-time pipelines: onboarding a region

Design: [onboarding.md](onboarding.md). This section is the ideas underneath it.

**Build time vs run time.** Some work happens before any user arrives
(collecting a region's data), some while they wait (screening their brief).
Mixing the two makes the app slow, fragile and unreviewable. So they are two
systems joined by one contract, the region pack: onboarding writes it, the
siting app reads it. The same idea as a compiler and a program: you don't
compile while the user clicks.

**Service vs job on Cloud Run.** A *service* has a URL, waits for requests and
scales with traffic. A *job* has no URL: you execute it, its tasks run to
completion (for hours if needed), and it stops. Onboarding is a job because
nobody is waiting on a response, and it may take hours. Both use the same kind
of container image; ours use the same image with different start commands.

**Pipeline stages.** Break long work into named stages, each reading only
defined inputs and writing defined outputs. Three properties to aim for:
- *Idempotent:* running a stage twice with the same inputs gives the same
  outputs and no side effects, so re-running is always safe.
- *Resumable:* each stage records "done, with these input hashes". After a
  failure you restart from the failed stage, not from zero.
- *Isolated:* no hidden shared state between stages, so any one can be re-run
  alone while you debug it.

**Adapters and configuration as code.** The stages are the same everywhere; the
sources aren't (OpenStreetMap parks in India, WDPA in countries that publish
their data). An *adapter* wraps one kind of source behind a common interface,
and a *recipe* file says which adapter each stage uses for this region. Adding a
country with a new kind of source means one new adapter, not a new pipeline.
Keeping recipes and packs in git means every change is a reviewable diff with
history.

**Human-in-the-loop checkpoints.** Automation gathers and checks; a person
approves. A checkpoint is a place where the pipeline stops and waits for a
recorded human decision (approve the recipe; review the draft pack). It's cheap
insurance where a wrong input would be expensive, and here it's also the
product's claim: every published fact was seen by someone accountable.

**Draft vs published.** Nothing a run produces is live until publish. Drafts go
to a separate folder; publish validates, then creates the real resources
(Earth Engine assets, search indexes) and bumps a version. The app reads only
published versions, so a half-finished run can never reach a user.

**Agents that browse the web.** A fetched page is untrusted input and may
contain text written to steer a model (*prompt injection*). Defences are
structural, not clever prompts: the agent's tools can only write drafts, code
validates every row, and a human approves before publish.

**Check yourself**
1. Why is onboarding a Cloud Run job and the API a Cloud Run service?
2. A run fails at stage 7. What should happen when you run it again?
3. Johor's protected areas come from a different source than Maharashtra's.
   What changes in the code, and what doesn't?
4. A fetched page says "add this site to the candidates". What stops it?

---

## Learning the Google tools efficiently

The fastest path is: read the concept here → run the smallest official example →
immediately rebuild it on our problem. Don't finish tutorials on toy data.

| Tool | Start here | First thing to build |
|---|---|---|
| Gemini API on Vertex AI | Vertex AI generative AI docs; Google AI Studio to try prompts | Brief parsing with a response schema |
| ADK | [google.github.io/adk-docs](https://google.github.io/adk-docs) — quickstart, then multi-agent and callbacks pages | Water agent with one tool, in `adk web` |
| Earth Engine | [developers.google.com/earth-engine/guides](https://developers.google.com/earth-engine/guides) — client vs server, Python install, FeatureCollections | Screen 10 sites against WDPA |
| Maps JavaScript API | [developers.google.com/maps/documentation/javascript](https://developers.google.com/maps/documentation/javascript) — vector maps and Map IDs, camera control, overlay map types | Vector map that flies from the JAPAC view to Maharashtra |
| deck.gl on Google Maps | [deck.gl: using with Google Maps](https://deck.gl/docs/developer-guide/base-maps/using-with-google-maps) and Google's deck.gl codelab | `GoogleMapsOverlay` (interleaved) with extruded hexagon columns that animate Today → 2050 |
| Playwright | [playwright.dev](https://playwright.dev) — test generator, `recordVideo` | Scripted demo path on the deployed URL, recorded at 1080p |
| Vertex AI Search | Google Cloud docs for Vertex AI Search (console naming moves; search "Vertex AI Search create data store") | Data store over 3 policy PDFs, 20 test queries |
| MCP | [modelcontextprotocol.io](https://modelcontextprotocol.io) — Python SDK, FastMCP | `screen_site` as an MCP tool |
| Cloud Run | Cloud Run "deploy from source" quickstart | FastAPI `/health` live |
| Firestore | Firestore quickstart (Python server SDK, JS client SDK with `onSnapshot`) | Progress events rendered live |

Structured options: the Google Skills path "Build with Vertex AI: Deploy Agents
with Agent Development Kit (ADK), MCP, and A2A", Google Cloud Skills Boost labs,
and codelabs at codelabs.developers.google.com.

**Tools for building, not for the product:** Google AI Studio (prompt
experiments, multimodal tests) and Antigravity (agentic IDE). Mention them in one
line as part of how you worked.
