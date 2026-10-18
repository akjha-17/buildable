# Screens — what each one shows, reads and calls

> The run-time screens, from the mockup canvas "Siting screens mockup", with the
> data behind every element. Layout and visual detail will be refined in the
> page-by-page design pass; the data contract here is what the code builds
> against. **Last updated:** 2026-10-15 (§6: the admin view lists region requests) ·
> 2026-10-13 (hackathon scope, D34–D39: a post-login page
> where every user picks the admin view or the user view, §7) ·
> 2026-10-11 (§6 Build, the region build's own screen, D31, built) · 2026-10-07 (build-time work made visible, D24;
> agents' new events, D25–D28; "Verify live" removed, D27)

Shared across screens:
- **Top bar:** product name · run switcher (`runs where owner == uid`, newest
  first; status dot from `runs/{id}.status`) · tabs Brief / Pipeline /
  Workspace / Decide · account (Google sign-in). Tabs unlock as the run
  progresses; Pipeline and Workspace both work while the review is running.
- **Look:** warm paper ground, Newsreader for headings, IBM Plex Sans for UI,
  IBM Plex Mono for numbers and ids. Verdict colours: Advance teal, Conditional
  amber, Do not advance red; always with a text label, never colour alone.
- **Labels on screen:** "Illustrative data" on anything synthetic.
- **Dashed outline** marks stretch features in the mockup.

---

## 0. Runs (`/runs`)

> **Added 18 Oct (team's request, hackathon only).** Opened from the Brief's "Previous runs"
> button ("Site a data centre" opens the Brief): every visitor's started runs, no sign-in
> needed, newest first (and your own drafts), each opening on its Pipeline, Workspace and
> Decide; "Start a new siting run" opens the Brief. An amber note says that in
> production siting would sit behind Google sign-in and this list would hold only your own
> runs. Runs that are not yours open read-only, with no names shown. Reads `GET /api/runs`.

---

## 1. Brief

**Purpose.** Turn plain words into a complete, checked brief and a search area.

| Region | Shows | Data | Calls |
|---|---|---|---|
| Chat | User messages; the assistant's clarifying questions, with quick-reply chips for fixed choices (cooling) | Local state; `runs/{id}.brief_messages` | `POST /api/brief/turn` per message |
| What we understood | One chip per field: label, value, source tag (from you · you answered · default · fixed). "Required n of 6" counter. Click a chip to edit | `brief`, `field_sources` from the last turn | Same endpoint with an edit |
| Search area | Place search, map with pin and circle, pack boundary, radius slider, "N candidate sites in this area", region pack badge ("Maharashtra · pack v3 · data of 6 Oct") | `anchor`, `region`, `max_distance_km` | `GET /api/regions/{r}/preview` on change (debounced) |
| How this region was built (drawer, from the badge) | Data dates (OpenStreetMap snapshot, Aqueduct, flood database, CMIP6, WorldCover); counts (parcels, protected areas, substations, documents approved of proposed); each stage tagged CODE / AGENT / PERSON with its result; what the scout and the document collector did (searches, fetches, sources proposed and kept, must-find recall); Earth Engine compute used against the budget; checkpoints A and B with reviewer and date; coverage matrix (corpus × district × language) with gaps, including gaps reported by runs | `build_report.json` | `GET /api/regions/{r}/build` (D24) |
| Actions | Save draft · **Start screening** (disabled until required fields are set and the pin is inside a pack) | | `POST /api/runs/{id}/start`, then go to Pipeline |

**States.**
- Missing required field → the assistant asks for it; the chip shows "missing";
  Start disabled.
- Suggested values (for example a 10 km maximum distance to the grid) are only
  proposals: they become part of the brief, and rule R5, once the user accepts
  them. Nothing is guessed (project.md §7).
- Pin outside every pack (D5) → banner "No region pack here yet" with
  **Request this region** (`POST /api/region-requests`) and **Quick look**
  (`GET /api/screen/point?scope=global`, a card of global facts for the pin;
  limited per user and per day, D27). Start disabled.
- Run options, under Start: "Check for anything newer than the pack
  (unreviewed)", on by default (D28).
- Circle partly outside the pack → note under the count: "n% of the area is
  outside the Maharashtra pack".
- Geocoding finds nothing or several places → the assistant asks which one.

**Not in v1:** dragging the pin (search moves it instead).

---

## 2. Pipeline

**Purpose.** Show the run happening, honestly labelled code / AI / you. The
story's third wow moment, the critic rejecting a claim, happens here.

> **Changed 18 Oct (team's request).** Under the top bar, the run's tabs (Pipeline,
> Workspace, Decide) sit on their own row, left-aligned, and the run's brief on a row
> below them. The stages are drawn as a CI-style pipeline: a node per step with an
> animated line icon and a live status mark, arrows between them. AI review opens into
> the agents ADK runs per site: water, policy and community in parallel (ParallelAgent),
> then the adjudicator and the AI auditor in a two-way loop (LoopAgent). Every node,
> and the loop as one, filters the activity log to what it produced. The funnel's
> arrows are bold. The full trace is always shown, above the log, and a row filters the
> log to that site. The log is headed "Activity", with Headlines / Everything, the
> active filters and a newest/oldest sort. "Go to Decide" sits beside "Open the workspace".

Feedback on the mockup: too much at once (D17). v1 has two layers:

**Story view (default)**
- Stage strip: **Region pack** · Brief · Find candidates · Rules · Measurements ·
  AI review · Your decision, each with its kind tag (BUILD, CODE, AI, YOU),
  result line and time, from `runs/{id}.funnel`, `review_progress`, stage
  timings. The Region pack step ("v3, built 8 Oct by onboarding: 2 agents, 2 human
  checkpoints, 46 approved documents") opens the "How this region was built"
  drawer (D24).
- Headline feed: events with `level == "headline"` only, newest first: verdicts,
  critic objections, **code-check failures** (labelled "code check", distinct from
  the critic), **consults** ("Adjudicator asked Water: …"), **items newer than the
  pack** (labelled unreviewed), the `water_demand` call with the brief's numbers,
  failures, stage results. A critic objection shows the claim, the failed check and
  the revised text. Event kinds and levels: agents.md §4.8.
- Run totals: elapsed, model calls, tokens, estimated cost (`runs/{id}.usage`).

**Trace view (on demand, "Show the full trace")**
- Per-site grid: rows = shortlisted sites, columns = water · policy · community
  (in parallel) · adjudicator · critic (loop) · verdict, from
  `runs/{id}/sites/{sid}.review`. Clicking a row filters the events.
- Full activity list (all levels) and an inspector for the selected event
  (arguments, results, before/after text, checks, model and tokens).

**Data:** `runs/{id}`, `runs/{id}/sites` (review status), `runs/{id}/events`
(`orderBy ts`, `limitToLast 200`).
**Calls:** `POST /api/runs/{id}/sites/{sid}/review` from a "Retry" button on a
failed site.

---

## 3. Workspace

**Purpose.** Screening, analysis and dossiers in one place: where every
candidate went in the funnel, and why.

> **Changed 18 Oct (team's request).** The list, the map and the dossier are three
> columns with draggable dividers; opening a dossier pushes the map aside and centres
> the parcel in the map's column. Every reviewed shortlisted site has a checkbox (three
> at most); with two or more ticked, "Compare in Decide" opens Decide with them.

| Region | Shows | Data |
|---|---|---|
| Funnel filter | All candidates · Pass rules · Trade-off set · Shortlist, with counts; AI review progress | `runs/{id}.funnel`, `review_progress` |
| Map (left) | Hex layer: Ruled out · Water · Heat · Floods · Grid, one Today/2050 switch, legend with the data caveat; protected areas and mangrove buffer outlines; search circle and pin; site markers by state (shortlist = verdict colour with id, trade-off = outlined with id, dropped = small ring, excluded = small square with ×). Filter **dims** markers outside the selected stage (D16). Hover shows a card (with the parcel's OpenStreetMap source and data date); click pins it with "Open dossier"; Grid layer draws the 10 km ring around the site in focus | `GET /api/regions/{r}/layers/{layer}`; `runs/{id}/sites` |
| List (right) | Grouped: Shortlist · Trade-off set, not reviewed · Dropped at measurements · Excluded by rules. Each row: id, name, area, chip, key facts or the reason (rule and value; or "S-07 is as good or better on every measure"); "Dossier" link. Filter **hides** rows outside the stage. Hover syncs with the map | `runs/{id}/sites` |
| Compare bar | Checkboxes on shortlisted sites with a finished verdict, at most 3; "Compare" when 2–3 are picked | Local state |

**Map behaviour:** fits the circle on open; zoom allowed; panning limited to the
area; "fit to search area" button.

---

## 4. Dossier (popup over Workspace; also a route `/runs/{id}/sites/{sid}`)

> **Changed 18 Oct (team's request).** A column of the workspace, not a popup over the
> map. Links to the parcel on OpenStreetMap and on Google Maps (satellite, free map
> URL). Under the main highlights, a spider graph of measured factors against the
> trade-off set. Every section is collapsible and starts collapsed, with a one-line peek;
> text that explains how a section's data was made sits behind an "i" button. The lens
> section is called Summary, written as short points. Agents' words show in the third
> person. Sources link every live web item to its page. Metadata is its own section at
> the foot, and the previous / next buttons are docked at the bottom.

Two variants from one component, chosen by site state.

**Shortlisted (full)**
- Header: id, name, verdict chip, lens toggle (developer ↔ regulator &
  community), previous/next through the current list, close.
- Summary: verdict banner ("Conditional advance: buildable if the four promises
  below are made. Two things are still to confirm."), lens summary (single model
  call from record fields), funnel path.
- The five questions: one card each with an answer chip and two or three facts,
  plus "also shown, not scored" (seismic zone, cable landing, nearby plants).
- Where the site sits among the trade-off set: strip plots per measured factor
  (D15).
- Where the water would come from: `water_supply` with status chips
  documented / assumed / missing / not used.
- Concerns and promises: `concerns` joined to `commitments` on
  `answers_concern` ("promises" is the on-screen word for commitments).
- Policy that applies: `policy` with status (enacted / draft / announced).
- Still to confirm: `open_questions`; evidence conflicts from `conflicts`.
- Since the pack (unreviewed): items the live check found after the pack was
  built, in their own box, never mixed with reviewed evidence (D28). Shown only
  when there are any.
- How this dossier was made: code / AI / you; passages read, consults, code-check
  failures fixed, critic rounds, gaps recorded; link to the trace.
- Screening disclaimer.
- Evidence rail: every `[n]` opens its passage (title, issuer, status, date,
  clause, passage; Marathi original with translation), the source link, and its
  **provenance chain**: found by the document collector on *date* with the search
  *"…"* → approved by *reviewer* on *date* at checkpoint B, pack v*N* (D24).
  Measured facts show their source the same way (dataset and version, or
  OpenStreetMap snapshot date).

**Excluded or dropped (short)**
- Every rule with result and measured value (D8); for the deciding rule, its
  legal source and a sketch; "can the brief change this?"; what the site would
  have offered (measured anyway); for dropped sites, the site that beats it on
  every measure.

**Data:** `runs/{id}/sites/{sid}`; sources resolved from the pack's
`sources.yaml`. No live Earth Engine call: the 1 Oct "Verify live" button is
removed (D27).

---

## 5. Decide (Compare and decide)

> **Changed 18 Oct, fourth pass (team's request).** Each memo's "Read the memo", "Download MD"
> and "Download PDF" sit in the docked decision row, in one coloured style; the PDF is the
> browser's print dialog. A decision being written is kept when moving to another tab and
> back. With fewer than two sites shortlisted, the Workspace's "Add to compare" is "Decide".

> **Changed 18 Oct, again (team's request).** "Why this rank?" sits in a column the reader can
> drag wider or narrower (at most half the window) and calls Gemini only when Explain is pressed.
> The sites to compare are the same list as the Workspace's checkboxes, kept while moving
> between the two screens.

> **Changed 18 Oct (team's request).** The mockup's Compare page merged with the
> table: comparing chips (remove, add), the spider graph of measured factors with one
> line style per site, then the comparison table (the five questions, measured
> factors, best and weakest of these), why this rank, and three-button decisions. Opens
> with the sites sent from the workspace (`?compare=`).

| Region | Shows | Data / calls |
|---|---|---|
| Tray | Sites in the comparison (≤ 3, removable); shortlisted sites to add (disabled while one is in review or 3 are in) | Local state |
| Radar | Measured factors only, each relative to the trade-off set; one line style per site | `runs/{id}/sites` |
| Columns (one per site) | Code rank and AI verdict side by side (the verdict can overturn the rank, and that is shown, not hidden); summary; the five questions in one line each; "best of these on" / "weakest of these on" (computed in the browser from measures); "Why this rank?" (computed by code, explained by Gemini) | `POST /api/runs/{id}/whynot` |
| Your decision | Advance · Conditional · Do not advance. Different from the AI verdict → reason required. Advance or Conditional → "Memo"; Do not advance → recorded, no memo. "Recorded by you, time" | `POST .../decision`, `POST .../memo`; `runs/{id}/decisions` |
| Ask about this run (stretch, drawer) | Questions answered from this run's records with links to them | `POST /api/runs/{id}/ask` |

Memo v1: an HTML page with a print stylesheet; "Download PDF" = the browser's
Save as PDF (D14).

---

## 6. Build (the admin view: region builds; build time)

> **Changed 18 Oct (team's request).** The admin view has its own tabs under the top bar,
> like a run's: **Region packs** (`/build/packs`: a country and a state dropdown, Maharashtra,
> India by default, then a pack's builds), **Build a new region** (`/build/new`: country and
> state dropdowns, "Define and start the build", and every build in progress with Watch and
> Stop) and **Region requests** (`/build/requests`: what users asked for, with "Build this
> region" and "Reject"). A build can be stopped, and continued later. Builds are named by the
> version they published, and the pack's own version from region.yaml shows above the stages.
> The CODE tag reads "Deterministic". Clicking a stage filters the activity to it; every stage
> has an "i". The stage panel is laid out like the dossier, with a "Your part" box: what needs a
> person now, or what to check in that stage's output. Checkpoint A, stage 11 and checkpoint B
> have a plain text editor for recipe.yaml, rules.yaml and assumptions.yaml; saving voids that
> file's approval. No screen names the team's decision log.

**Purpose.** The admin's screen: start an onboarding run, watch the job work
through its stages, and sign its checkpoints. Not one of the four run-time
screens: a siting user never starts a build, and nothing here publishes a pack
(D5, D31). **Built 11 Oct** (`web/src/screens/Build.tsx`), running locally.

**Hackathon scope, not built yet (D34–D36, D39).** On the deployed site the
screen needs Google sign-in and is reached by picking the admin view (§7), which
any signed-in user may do. Everyone in the admin view sees every build, running
or finished: builds are not scoped to whoever started them. To start one, they
enter a state and a country; each user may start 2 a day, 6 a day across
everyone, 2 running at once (D42). Maharashtra's
finished pack is always there, so a siting run never waits on a build.

| Region | Shows | Data | Calls |
|---|---|---|---|
| Heading | Region, build id, started, elapsed; counters (stages done, waiting for you, not built yet, events); the CODE / AI / YOU legend | Run document | — |
| Toolbar | Build switcher (newest first, with status); **Start a new build**, **Continue this build** (local admin only) | Runs of the region | `GET /api/onboarding/runs?region=`, `POST /api/onboarding/runs` |
| Region requests (planned) | The requests users have made from the Brief screen, newest first: the place, when it was asked for, and any build started from it; **Start a build** from a request | `region_requests` | `GET /api/region-requests`, `POST /api/onboarding/runs` |
| Banner | One line when the build needs something: waiting for you at a checkpoint; a stage failed and why; the job has gone quiet (no heartbeat for 30 s); ran every stage that exists, n not built | Run status, `stale` | — |
| Stages (left) | Every stage of the plan in order, built or not: number, name, kind tag, status in words, the result (or, before it runs, what it is for), time taken, a bar while downloading. Stages not built yet are dashed | Stage documents | — |
| Activity (middle) | Events newest first: Headlines (default) · Everything · this stage only. A row opens its detail (a failure's traceback, a file's hash) | Events | — |
| Stage details (right) | The stage in focus (the one running, waiting or failed unless you pick another): what it does, why it failed, result, facts grouped as recorded (snapshot, boundary, districts), files written with size and hash | Stage document | — |
| Checkpoint A (in Stage details) | The recipe as text, its fingerprint, who approved it and when, or the form to approve it; then **Continue the build** | `recipe.yaml`, `approvals.yaml` | `GET /api/onboarding/regions/{r}/recipe`, `POST .../approvals/recipe` |

**How it stays live.** One request a second while the build runs,
`GET /api/onboarding/runs/{id}?after=<last event number>`, which returns the run,
its stages and only the new events; every five seconds while it is stopped.

**States.** No build yet → the plan is shown with a Start button, or the command
when the screen is read-only. API not running → the command to start it.
Read-only (today: deployed, or `SITING_LOCAL_ADMIN` unset) → no buttons; the
checkpoint shows the command to run instead. Hackathon: signed out → sign-in
prompt; daily limit reached → Start disabled, with the reason.

**Not yet:** a map of the outline and districts; stopping a running build; starting a
single stage. **Built 17 Oct:** Google sign-in for the admin view (D47), the state and
country form, the region requests list, the daily limits on screen, and checkpoint B
with a tick per document (D43). Earth Engine's work per export is in the "How this
region was built" drawer (D38).

---

## 7. View chooser (hackathon only)

> **Changed 17 Oct (D47):** this is the landing page, shown before any sign-in. "Site a data
> centre" opens the user view with no login (Firebase anonymous sign-in, invisible); "Build a
> region" asks for Google sign-in, then opens the admin view.
>
> **Changed 17 Oct (D48):** the landing page carries the interactive Equilibrium scene, and
> a third door, "Try the sample run". A small hall from the same scene loops on Pipeline
> while the agents work, never tied to the run's results. **Changed 18 Oct (team's
> request):** the hall is replaced by a "Try it out while you wait" button that opens the
> full scene in a popup, fresh each time.
>
> **Changed 17 Oct (D48, team's request):** the scene's controls sit under "See what
> happens": the IT-load slider, cooling, water, today/2050 and "Show the parts".
>
> **Changed 18 Oct (D48, team's request):** the slider steps from zero to full and back
> on its own (one heartbeat, then one step) until any control is touched. The page's sky
> spans the whole page, with a street light over each heading at night. Below the hero,
> sections alternate sides: the data centre and the five questions; the balance;
> siting (buttons "Sample siting run" → `/sample`, "Site a new data centre" → `/brief`);
> region data packs (buttons "Sample region data pack build" → `/build`, Maharashtra's
> newest build, and "Build a region data pack" → `/build?new=1`, the new-region form;
> both behind Google sign-in). The hero's two buttons, "Siting" and "Region data packs",
> scroll to those sections.
>
> **Changed 18 Oct (team's request):** the headline promotes harmony, not negotiation:
> "Building AI's home, in harmony with ours." The top bar stays docked on every screen.
> Under region data packs, the note on why builds sit behind an admin login is
> highlighted in amber. The footer has columns: the project, data sources (each linked
> to its Earth Engine catalog page or official site), the Google Cloud services it runs
> on, and the team, each name once with its GitHub and LinkedIn links beneath.

**Purpose.** Let a judge experience both the user flow and the admin flow from
one live URL, without us assigning roles to people we don't know yet (D34, D39).
Built 17 Oct as the landing page (D47, D48).

| Region | Shows | Leads to |
|---|---|---|
| Choice | Two radio options: **Admin view** and **User view** | Admin view → Build (§6): onboarding runs. User view → Brief (§1): siting runs |
| Note | "This page exists only for the hackathon. In production, role-based access control would send each user to the right view." | — |

**Rules.** Every signed-in user lands here after sign-in. The choice is a
toggle, not a role: the same person can use both views. It changes which screens
they see, never what a flow can do: in the user view a user can still only
*request* a region (§1), and only the admin view can start an onboarding run.
