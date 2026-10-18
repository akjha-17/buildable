# Finals Q&A bank

> Questions a Google Cloud jury is likely to ask, with short answers and the
> evidence that backs each one. Answers must stay true to what we actually
> built — edit them as the build changes. If an answer here stops being true,
> fix the answer or fix the product before the finale.
> **Last updated:** 2026-10-13 (hackathon scope D34–D39: a judge can pick the admin view and start a region build; zone shapes from OpenStreetMap as mapped) · 2026-10-01 (architecture decisions D1–D21: agents, packs, Earth Engine)

**How to use it:** one person asks, the other answers in under 30 seconds, no
notes. Then swap. Anything that takes longer than 30 seconds needs a sharper
answer or a slide. Rehearse the ones marked ★ until they are boring.

---

## The problem and the product

**★ What does it actually do?**
It tells you where a data centre can be built, and what you'd have to promise
to build it there. Every candidate site gets five questions. Is it allowed here?
Will it stay safe? Will there be water, now and in 2050? Can it get power? What
would it mean for the community around it? Rules and satellite data answer what can be measured.
AI specialists read the policy and local evidence, an AI auditor checks their
work, and a person signs off. Each site gets a verdict — advance, conditional or
do not advance — with its promises and open questions.
*Back it with:* the live demo.

**★ Who is the user, and what did they do before this?**
A site-selection lead at a data-centre developer. Today that work is weeks of
consultants, GIS analysts and lawyers producing separate reports that nobody
reconciles.
*Back it with:* the practitioner quote.

**Isn't this just a GIS tool with a chatbot?**
No. The GIS part is deterministic screening, which we deliberately keep away from
the model. The AI work is reading policy and community evidence, tying concerns to
commitments, and a critic that rejects unsupported claims. A GIS tool tells you
where things are; this tells you whether a site can be defended and on what
conditions.

**Products like this already exist. What's new?**
Site-selection platforms exist, mostly US-focused and score-based. What we built
is an evidence workflow: deterministic facts, cited policy and community findings,
concerns linked to commitments, stated uncertainty — for Indian policy and data.
We don't claim the category is new; we claim the decision workflow is.
*Rule:* never say "first".

**Why data centres, and why now?**
In the US alone, at least 48 data-centre projects worth ~$156B were blocked or
stalled by local opposition in 2025 (Data Center Watch and Carbon Direct). In
India, more than half of data centres are already in water-stressed regions
(WRI India). Water permitting now sits on the critical
path alongside grid connection.

---

## Ethics and trust

**★ Doesn't this help companies avoid communities that would object?**
No, by design. The system never ranks a site higher because opposition there is
weak. It surfaces documented concerns and turns them into commitments the
developer would have to make. The regulator and community lens shows the same
evidence. You can't evade people with a tool that shows them your analysis.

**★ Would you trust this to make a US$500M decision?**
No, and neither does the product. It is a first screen: it tells you which sites
deserve expensive diligence and what that diligence must answer. It says so on
every dossier. Basin-scale water data cannot clear a parcel.

**How do you handle conflicting evidence?**
The community agent flags it rather than choosing. Real example: one Thane data
centre has three official-looking water figures — 10 KLD, 125 KLD and 12 MLD. The
dossier shows the conflict and lists it as open diligence.

**What happens if the model is simply wrong?**
Four layers. Facts come from code, not the model. Every claim must cite a retrieved
passage. A critic on a stronger model rejects unsupported claims and forces
revision. A human approves before anything is issued. And we measure how often
the critic catches seeded errors.

---

## The AI and the architecture

**★ Why not just let Gemini decide whether a site overlaps a protected area?**
Because overlap is a geometry question with one right answer. Language models
guess at geometry. Earth Engine computes it, the same way every run, and it can be
audited. Gemini reads documents and weighs trade-offs, which is what it's good at.

**★ Why multiple agents instead of one?**
Each specialist has its own sources, its own rules and its own test set: water
supply against 2050 demand, policy with enacted-versus-draft status, community
concerns with conflicting evidence flagged. Keeping them separate keeps each
context narrow and lets us find which one made an error. The critic is an
independent check on a stronger model. We applied the merge test ourselves: we
dropped a hydrology agent that only restated computed numbers, and a separate
reviser. The count is five agents in a fixed workflow. Brief parsing and
explanations are single model calls, and we don't call them agents. Region
onboarding, which runs before any user arrives, has two more (scout and
document collector), counted separately because they're a separate system.

**★ If the region pack is built ahead of time, what do the agents actually do at run time?**
The pack holds the inputs, never the answers: measured facts for every parcel,
and documents a person has approved. Judgement depends on the brief, so it can
only happen in the run. Your IT load and cooling approach set the water demand;
"no potable water" removes a source; your go-live year decides whether a planned
substation counts. The agents read the documents filtered to that site, compare
documented supply with that demand, tie that site's concerns to promises, and the
critic rejects anything unsupported, live. It's a library built in advance and
consultants who read it for your project.
*Follow-up, "prove it":* the same site with three different briefs gives
different findings, and we wrote down beforehand which way they should move
(*fill in*: share that moved as expected). The verdict can overturn the code's
ranking, and Compare shows both. When the critic says evidence is missing, the
adjudicator asks a specialist a follow-up, live, on the Pipeline. And with
search switched off, unsupported claims jump (*fill in*), so the evidence, not
the model's memory, drives the answer.

**★ Your build-time agents: what do they actually do, and where would I see it?**
Two of them. The scout works out which sources are authoritative in a new region
and drafts the recipe; a person approves it. The document collector works
through a plan that code builds, every corpus by district by language, and
finds, fetches and labels the documents; a person approves each one. Neither can
propose a link it hasn't opened or quote text that isn't on the page; code checks
both. In the app, the region badge opens "How this region was built": data dates,
what each agent did, who approved what and when, and the gaps. Every citation in
a dossier shows its chain: found by the collector with this search on this date,
approved by this person on this date.

**Why not let the agents search the web live instead of building a pack?**
Because a dossier that drives a large investment has to be reproducible and
reviewed, and live pages can carry instructions aimed at the model. So the pack
holds reviewed evidence, and the agents also run a labelled check for anything
newer than the pack: if the state's data-centre SOP were notified after we built
the pack, the policy agent would flag it as unreviewed and raise it as a
conflict. It can't carry a verdict on its own.

**What happens if I drop a pin in Johor?**
There's no published Johor pack, so the app won't pretend. Start is disabled.
You can take a quick look with global data (protected areas, water stress today
and 2050, flood history, heat) for that point, and you can request the region.
The request appears in the admin view's list, and an admin starts the onboarding
job from it; it runs unattended
between two human checkpoints and publishes a Johor pack. A user's click never
starts onboarding, because it takes hours, reads untrusted web pages and needs
two approvals.
*In this demo you can also be the admin.* After sign-in, pick "Admin view",
start a build from a request or enter a state and country, and watch the
onboarding job start. We can't
assign roles to judges we don't know, so the demo lets everyone choose; a
product would use role-based access control. Each user can start one or two
builds a day, which protects our Earth Engine allowance (D34, D39).

**Who decides the order the agents run in?**
Code. The top level is ADK workflow agents (sequential, parallel, loop), not a
model deciding what to do next. Only the judgement steps use a model, so the
process is the same on every run.

**★ Do you consider natural disasters?**
Yes. Flood history comes from 913 mapped flood events in satellite data,
2000–2018. We counted events across all candidates before setting the rule
*(fill in: "any flood" or "two or more floods" excludes a site, and why)*. Future heat is a measured factor: how many days a year in 2050 a
site would have to use water for cooling. That links climate straight to water,
which is the core constraint. Cyclone exposure is optional and seismic zone is
shown as a fact. The flood data is 250 m resolution and misses short urban flash
floods, and we say so.

**★ What about power? Isn't that the first thing developers check?**
Yes, and we check it as question four. Using OpenStreetMap substations
cross-checked against the state's transmission plan, we compute distance to the
nearest 220/400 kV substation, whether a second is within 10 km (so two
independent feeds are *possible*), and whether a planned substation arrives by
the go-live year. We don't claim spare capacity; that isn't public, and
MSETCL's own documents say published capacity figures are indicative only. Every dossier lists "connection capacity to be
confirmed with MSETCL". The policy agent covers how renewable power can be
bought under India's open-access rules, which is how data centres actually buy
renewables. They don't rely on panels on site.

**What's a constraint people miss in Mumbai?**
Mangroves. Since a 2018 Bombay High Court ruling, all mangroves are treated as
forest, with a 50-metre no-construction buffer. Creek-side industrial land can
look perfect on a map and be unbuildable. That's a hard rule in our screen,
checked from 10 m satellite land cover and flagged for verification on the
ground.

**Is it the law that you can't build inside an eco-sensitive zone?**
No, and we say so. Notified eco-sensitive zones regulate activity rather than
ban construction. Excluding them is our conservative screening choice. The
dossier says: "excluded at screening; development here would need approval
from the zone's monitoring committee". The zone shapes come from OpenStreetMap
as mapped; we did not check them against the gazette notices, and the app says
so.

**How did you decide what to check?**
Five questions every site must answer: is it allowed here, will it stay safe,
will there be water now and in 2050, can it get power, and what would it mean
for the community around it. Each check answers one of them, or it isn't in the product. We
deliberately left out air quality and airport zones to keep it clear.

**Why doesn't the map show one overall "good vs bad" colour?**
Combining water, heat and flood into one colour needs weights, and weights would
be invented. The map shows one factor at a time, plus a "ruled out" view that
combines only the hard rules, which are yes/no. And there's deliberately no
community-concern layer: a region-wide concern map would amount to a protest map.

**Walk me through one run.**
The brief becomes structured constraints. Then:
- **Stage 1, rules in code,** answers "allowed?" and "safe?": protected areas,
  notified eco-sensitive zones, mangroves within 50 m, and the flood rule.
- **Stage 2, measurements in code,** covers water and power: water stress today
  and in 2050, heat, and distance to high-voltage substations. It drops only
  sites beaten on every measure, which gives the shortlist.
- **Stage 3, AI judgement:** for each shortlisted site, in its own session, the
  water, policy and community specialists run in parallel. The adjudicator
  drafts a verdict and promises. Code checks every citation and number first;
  then the critic checks that the evidence supports the claims, that no
  exclusion was missed, that 2050 data was used, and that each promise answers
  a real concern, with up to two revisions.

A person approves, and the memo carries full provenance.

**How do the agents share information?**
Through session state. Each specialist writes its findings under a key; the
adjudicator and critic read those keys. It's inspectable — here's the trace.

**Why is scoring not a weighted average?**
Weights would be invented and would add numbers with no common unit. Stage 1
eliminates on hard rules. Stage 2 removes only sites that are worse on every
measured factor (Pareto). Stage 3 gives a categorical verdict with reasons. No
number in the system is a guess.

**How does "why not Site B?" work?**
Code computes which factor separates the two sites and how much it would need to
change to swap them. Gemini writes the explanation from that computed result. The
model explains the maths; it never does the maths.

**Why 2050?**
A data centre operates for 25–40 years. A site that's comfortable today and
severely stressed by 2050 is a stranded asset. We use one future throughout:
Aqueduct's business-as-usual scenario (SSP3-7.0) for water. For heat, Earth
Engine's CMIP6 data has no ssp370, so we use ssp245, which by 2050 warms almost
exactly as much (IPCC AR6: 2.0 °C against 2.1 °C); ssp585 is kept as the
pessimistic alternative. Heat is shown, never used to rank or exclude a site.

---

## Google Cloud choices

**★ Why ADK?**
Code-first, Python, with parallel, sequential and loop orchestration built in, and
traces we can inspect locally and in Cloud Trace. It runs anywhere a container
runs, which let us deploy on Cloud Run as the competition requires.

**Why Cloud Run and not Agent Engine?**
The competition requires Cloud Run or Firebase, and Cloud Run gives us one place
to run the API and agents. Agent Engine is the managed path for scale — sessions,
memory, deployment — and a natural next step.

**Why an MCP server for the geospatial tools?**
It draws a hard boundary: agents can only *ask* the geo server, which is
deterministic. And any MCP client can use it — we can show a coding agent or another
agent calling the same tools. It's independently deployable and testable.

**Why Vertex AI Search rather than your own vector database?**
It handles chunking, hybrid search and re-ranking and returns document references
for citations. We measured retrieval on 20 known questions before building on it
(*fill in the number*). We'd only build our own if we could show Vertex AI Search
was the bottleneck.

**Why Earth Engine?**
Most layers we need (WRI Aqueduct including future projections, flood history,
climate projections, land cover) are already in its catalogue, and it computes
spatial predicates at scale next to the data. It also serves map tiles straight
onto Google Maps. One layer isn't there: India restricts its national parks and
sanctuaries from the public protected-area database, so the catalogue's WDPA has
only Ramsar and World Heritage sites for India. Our known-answer tests caught it:
a point inside Sanjay Gandhi National Park came back as outside. We built that
layer from OpenStreetMap, combine it with WDPA's international sites, and cite
each boundary's source in the dossier.

**Which Gemini models, where, and why?**
Flash for brief parsing and the specialists: fast and cheap, and current Flash
matches last generation's Pro. Pro for the critic and the memo, where judgement
decides the outcome.

**★ How do you handle Earth Engine latency and quotas?**
Earth Engine runs at build time only, and it computes surfaces, not parcels:
about six batch exports per region (water, floods, heat, land cover, protected
areas, power plants), and code joins every parcel to them locally. Cost depends
on the area and resolution, not on how many parcels or runs there are. Each export
is measured on one district first, and if the projection for the state is over
budget the job stops and asks a person. Maharashtra's budget is about 40
EECU-hours, 4% of our noncommercial tier's month (*fill in the measured
number*), and cached exports make re-runs nearly free. A run makes zero Earth
Engine calls, so screening takes under a second and gives the same answer every
time. Live Earth Engine is used only for the quick look outside every pack, and
that's limited per user and cached.

**Doesn't OpenStreetMap time out for a whole state?**
The public query servers do, so no stage uses them. We download one daily
extract of the region (about 210 MB for western India), clip and filter it
locally in minutes, and every layer comes from that one snapshot, with its date
shown in the app.

**How do you keep secrets and access safe?**
Service accounts per service with only the roles they need, secrets in Secret
Manager, the Maps key restricted to our domains, and the MCP server requires an
identity token.

**What did AI Studio and Antigravity do for you?**
AI Studio was where we iterated on prompts and schemas before coding. Antigravity
was our development environment. Neither is part of the running product.

---

## Evaluation, cost and scale

**★ How do you know it works?**
*Fill in:* exclusion accuracy (100% — it's code), retrieval hit rate on 20 known
questions, critic catch rate on 30 seeded faults with the critic on vs off,
verdict agreement with our hand labels on 30 cases.

**What does one analysis cost and how long does it take?**
*Fill in from traces:* cost per shortlist analysis, time per run. Agents only run
on the shortlist, not every candidate, which keeps both low.

**★ Isn't this just an India project?**
It's built for JAPAC and proven in depth in one place. Everything
region-specific — candidate sites, rules, policy, water and community documents —
lives in a region pack; the engine never hard-codes Maharashtra. The data layers
are global, which is why the app opens on 2050 water stress across the whole
region. We went deep on Maharashtra because it's India's largest data-centre hub
and has a real, documented water dispute. A thin demo of five countries would
have proven less.

**How would this scale to all of JAPAC?**
Through region packs: boundary, layers, codified rules, policy corpus and
community sources. The engine doesn't change. Johor's rules — WUE 1.8, reclaimed
water, distance from housing — drop straight into stage 1 as configuration.
And packs aren't hand-built: an onboarding job produces them (next question).

**★ Isn't all your data hand-collected? How do you add a region?**
No: region data comes out of an onboarding pipeline, and Maharashtra is its
first output. A Cloud Run job runs the same stages for every region. A scout
agent finds which sources exist in that jurisdiction and drafts a recipe; a
human approves it. Then code builds the boundary, protected-area and grid
layers and every industrial parcel with its measured facts; a document collector
agent gathers policy, water and community documents, each with a source; code
geocodes and validates. A human reviews the draft pack before it's published,
and the app shows how the pack was built. Stages are the same everywhere;
the recipe differs, because Johor's sources aren't Maharashtra's. On
Maharashtra, run from scratch, it found *fill in* of our *fill in* must-find
sources, and review took *fill in* minutes.
*Follow-up, "why not fully automatic?":* because the product's claim is that
every published fact was checked by someone accountable. We automate gathering
and checking; a human approves. Legal thresholds stay human. Zone shapes are
the exception for the hackathon: OpenStreetMap's, used as mapped and labelled so.

**What about power and grid, which matter more in Japan, Korea and Taiwan?**
We already check grid proximity: distance to high-voltage substations, a second
one nearby, and planned upgrades. What we don't check is spare capacity, which
isn't public anywhere. In those markets, the published rules — Korea's
grid-impact assessment, Taiwan's 5 MW limit north of Taoyuan — would become
stage-1 rules in their region packs.

**What did you leave out?**
One state, one facility type, a handful of hard exclusions, no spare-capacity
or outage modelling (not public), no land price or title, air quality and
airport zones left out, and seismic risk shown but not scored. Saying it
before they ask shows judgement.

---

## Business

**Who pays?**
Site-selection teams at developers and hyperscalers, per analysis or per region.
Secondary: state investment and environment agencies using the regulator lens.

**What's the value of one avoided mistake?**
One stranded or blocked site costs far more than years of subscriptions — land,
design, permits and delay on a multi-hundred-million-dollar project.

**What's next?**
Groundwater data at block level for India (CGWA categories), a Johor region pack,
grid-capacity data, and parcel-level water studies as a paid diligence step.

---

## Questions we can't answer well yet — fix before the finale

- Actual evaluation numbers (all *fill in* items above).
- A real practitioner quote.
- Whether Ramsar coverage is complete through WDPA (open question #2).
- How accurate OpenStreetMap's park boundaries are against official notices
  (only spot-checked so far).
- Onboarding recall, precision and review time on the Maharashtra re-run
  (build plan step 12b).
- Cost per run.
- The flood rule and the counts behind it (open question #12).
- Measured Earth Engine compute per export for Maharashtra (pack-build.md §3.4).
- Brief-sensitivity, single-agent and search-off results (agents.md §5).
- Whether a second region pack exists by the finale (open question #13).
