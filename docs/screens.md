# Screens — what each one shows, reads and calls

> The run-time screens, from the mockup canvas "Siting screens mockup", with the
> data behind every element. Layout and visual detail will be refined in the
> page-by-page design pass; the data contract here is what the code builds
> against. **Last updated:** 2026-10-01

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

## 1. Brief

**Purpose.** Turn plain words into a complete, checked brief and a search area.

| Region | Shows | Data | Calls |
|---|---|---|---|
| Chat | User messages; the assistant's clarifying questions, with quick-reply chips for fixed choices (cooling) | Local state; `runs/{id}.brief_messages` | `POST /api/brief/turn` per message |
| What we understood | One chip per field: label, value, source tag (from you · you answered · default · fixed). "Required n of 6" counter. Click a chip to edit | `brief`, `field_sources` from the last turn | Same endpoint with an edit |
| Search area | Place search, map with pin and circle, pack boundary, radius slider, "N candidate sites in this area", region pack badge | `anchor`, `region`, `max_distance_km` | `GET /api/regions/{r}/preview` on change (debounced) |
| Actions | Save draft · **Start screening** (disabled until required fields are set and the pin is inside a pack) | | `POST /api/runs/{id}/start`, then go to Pipeline |

**States.**
- Missing required field → the assistant asks for it; the chip shows "missing";
  Start disabled.
- Suggested values (for example a 10 km maximum distance to the grid) are only
  proposals: they become part of the brief, and rule R5, once the user accepts
  them. Nothing is guessed (CLAUDE.md §7).
- Pin outside every pack (D5) → banner "No region pack here yet" with
  **Request this region** (`POST /api/region-requests`) and **Quick look**
  (`GET /api/screen/point?scope=global`, a card of global facts for the pin).
  Start disabled.
- Circle partly outside the pack → note under the count: "n% of the area is
  outside the Maharashtra pack".
- Geocoding finds nothing or several places → the assistant asks which one.

**Not in v1:** dragging the pin (search moves it instead).

---

## 2. Pipeline

**Purpose.** Show the run happening, honestly labelled code / AI / you. The
story's third wow moment, the critic rejecting a claim, happens here.

Feedback on the mockup: too much at once (D17). v1 has two layers:

**Story view (default)**
- Stage strip: Brief · Find candidates · Rules · Measurements · AI review · Your
  decision, each with its kind tag (CODE, AI, YOU), result line and time, from
  `runs/{id}.funnel`, `review_progress`, stage timings.
- Headline feed: events with `level == "headline"` only (verdicts, critic
  objections, failures, stage results), newest first. A critic objection shows
  the claim, the failed check and the revised text.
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

| Region | Shows | Data |
|---|---|---|
| Funnel filter | All candidates · Pass rules · Trade-off set · Shortlist, with counts; AI review progress | `runs/{id}.funnel`, `review_progress` |
| Map (left) | Hex layer: Ruled out · Water · Heat · Floods · Grid, one Today/2050 switch, legend with the data caveat; protected areas and mangrove buffer outlines; search circle and pin; site markers by state (shortlist = verdict colour with id, trade-off = outlined with id, dropped = small ring, excluded = small square with ×). Filter **dims** markers outside the selected stage (D16). Hover shows a card; click pins it with "Open dossier"; Grid layer draws the 10 km ring around the site in focus | `GET /api/regions/{r}/layers/{layer}`; `runs/{id}/sites` |
| List (right) | Grouped: Shortlist · Trade-off set, not reviewed · Dropped at measurements · Excluded by rules. Each row: id, name, area, chip, key facts or the reason (rule and value; or "S-07 is as good or better on every measure"); "Dossier" link. Filter **hides** rows outside the stage. Hover syncs with the map | `runs/{id}/sites` |
| Compare bar | Checkboxes on shortlisted sites with a finished verdict, at most 3; "Compare" when 2–3 are picked | Local state |

**Map behaviour:** fits the circle on open; zoom allowed; panning limited to the
area; "fit to search area" button.

---

## 4. Dossier (popup over Workspace; also a route `/runs/{id}/sites/{sid}`)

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
- How this dossier was made: code / AI / you, critic rounds; link to the trace.
- Screening disclaimer.
- Evidence rail: every `[n]` opens its passage (title, issuer, status, date,
  clause, passage; Marathi original with translation) and the source link.

**Excluded or dropped (short)**
- Every rule with result and measured value (D8); for the deciding rule, its
  legal source and a sketch; "can the brief change this?"; what the site would
  have offered (measured anyway); for dropped sites, the site that beats it on
  every measure.

**Data:** `runs/{id}/sites/{sid}`; sources resolved from the pack's
`sources.yaml`. Optional "Verify live" calls `GET /api/screen/point` and shows
that the live answer matches the stored one.

---

## 5. Decide (Compare and decide)

| Region | Shows | Data / calls |
|---|---|---|
| Tray | Sites in the comparison (≤ 3, removable); shortlisted sites to add (disabled while one is in review or 3 are in) | Local state |
| Radar | Measured factors only, each relative to the trade-off set; one line style per site | `runs/{id}/sites` |
| Columns (one per site) | AI verdict + summary; the five questions in one line each; "best of these on" / "weakest of these on" (computed in the browser from measures); "Why this rank?" (computed by code, explained by Gemini) | `POST /api/runs/{id}/whynot` |
| Your decision | Advance · Conditional · Do not advance. Different from the AI verdict → reason required. Advance or Conditional → "Memo"; Do not advance → recorded, no memo. "Recorded by you, time" | `POST .../decision`, `POST .../memo`; `runs/{id}/decisions` |
| Ask about this run (stretch, drawer) | Questions answered from this run's records with links to them | `POST /api/runs/{id}/ask` |

Memo v1: an HTML page with a print stylesheet; "Download PDF" = the browser's
Save as PDF (D14).
