# Buildable

*Siting under constraints.*

A first-screen siting tool for hyperscale data centres in India. For each candidate
site it answers five questions: is it allowed here, will it stay safe, will there be
water now and in 2050, can it get power, and what would it mean for the community
around it. It returns a shortlist with a verdict per site, cited evidence, and the
commitments a developer would have to make.

> **Prototype.** Built for a hackathon; not a product. Screening, not certification:
> output is a list of sites to investigate, never a substitute for a hydrological,
> environmental or legal study.

Project context, decisions and open questions live in [docs/project.md](docs/project.md).
How it all fits together: [docs/architecture.md](docs/architecture.md).

## How it works, in one paragraph

A **region pack** holds everything region-specific: every industrial parcel with its
measured facts, hexagon map layers, the hard rules, and approved documents. Packs are
built by an **onboarding pipeline** of 17 stages: code for the data (OpenStreetMap,
Earth Engine), two agents for what no API knows (a *scout* that finds the
jurisdiction's institutions, a *document collector* that gathers policy, water and
community documents), and two human checkpoints. A **siting run** then turns a brief
into a shortlist in code (hard rules, then a trade-off comparison with no weighted
score), and five agents review each shortlisted site: water, policy and community
specialists, an adjudicator, and a critic that rejects unsupported claims. A person
makes the final decision, separately from the AI's verdict.

## Status (17 Oct 2026)

| Part | State |
|---|---|
| Region onboarding pipeline | Every stage built: define a region from a state and country, scout, boundary, coverage, protected areas, zones, grid, documents, parcels, Earth Engine facts (heat included), map layers, rules, validation, checkpoints A and B, publish. Runs locally or as a Cloud Run Job |
| Maharashtra pack | 1,392 industrial parcels with facts, five hexagon map layers over 8,828 cells, 52 approved documents (English and Marathi) |
| Siting run | Brief conversation (Gemini), funnel, five-agent review with a critic and a live check, your decision, memo, "why this rank?" |
| Region requests, quick look, daily limits, public sample run | Built |
| Front end | The Build screen (`web/`); the run-time screens are next |

Every agent, at build time and run time: [docs/agents.md](docs/agents.md). Decisions
and their reasons: [docs/decisions.md](docs/decisions.md). New to agents or Google
Cloud: [docs/stack-primer.md](docs/stack-primer.md).

## Data: partial, modelled, and what to trust

- **Protected areas are partial.** The public World Database on Protected Areas
  (WDPA) contains none of India's national parks or wildlife sanctuaries, because
  India restricts them from the public release. We take those from OpenStreetMap,
  which is volunteer-mapped and not survey-grade. Any site flagged inside a
  protected area should be verified with the forest department.
- **Eco-sensitive zones come from OpenStreetMap as mapped.** For the hackathon they
  are used without checking against the gazette notices; several shapes are marked
  "Proposed" and may follow a draft.
- **Water stress is basin-scale.** One value covers a whole river basin, so it can't
  clear an individual parcel.
- **Heat is modelled, not measured.** Days and degree-days above a threshold come
  from six CMIP6 climate models (median, with the range); "today" is the models'
  1995-2014. Earth Engine's copy has no ssp370, so 2050 uses ssp245, which by 2050
  warms almost exactly as much. Heat is shown, never used to rank or exclude a site.
- **Map layers are map grade.** The "ruled out" share of each hexagon is computed at
  100 m pixels; each parcel's own rule results are computed exactly.
- **A region built from the admin view is a draft**, labelled with who approved it
  and "not reviewed by the team"; its rules start from a template.

## Data sources and licences

| Source | Used for | Licence / terms |
|---|---|---|
| [OpenStreetMap](https://www.openstreetmap.org/copyright) | Boundaries, districts, parcels, protected areas, zones, substations | © OpenStreetMap contributors, [ODbL](https://opendatacommons.org/licenses/odbl/). The pack's GeoJSON and CSV files derived from it stay under ODbL |
| [WDPA](https://www.protectedplanet.net/) (UNEP-WCMC and IUCN), via Earth Engine | International designations, recorded forest land, eco-sensitive areas | Non-commercial use only; see the WDPA terms |
| [WRI Aqueduct 4.0](https://www.wri.org/aqueduct), via Earth Engine | Water stress today and 2050 | See WRI's terms of use for Aqueduct data |
| [Global Flood Database](https://global-flood-database.cloudtostreet.ai/), via Earth Engine | Mapped floods 2000-2018 | CC BY-NC 4.0 |
| [ESA WorldCover](https://esa-worldcover.org/) 2021, via Earth Engine | Mangroves, tree cover | CC BY 4.0 |
| [NASA NEX-GDDP-CMIP6](https://www.nccs.nasa.gov/services/data-collections/land-based-products/nex-gddp-cmip6), via Earth Engine | Heat today and 2050 | See NASA's terms; model data under each model's licence |
| [Google Earth Engine](https://earthengine.google.com/) | Spatial computation at build time and the quick look | Registered for noncommercial use |
| Documents in `regions/*/sources.yaml` | What the agents cite | Not ours to republish: the repo holds links and hashes only |

Because WDPA, the flood database and our Earth Engine registration are
non-commercial, this project must not be used commercially as it stands.

## Run it locally

Requires Python 3.11+, Node.js, the Google Cloud CLI, and an Earth Engine-registered
Google Cloud project with Vertex AI, Vertex AI Search and Firestore.

```powershell
python -m venv .venv; .venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt
gcloud auth application-default login
.\scripts\dev.ps1          # the API on :8080 and the web app on :5173
```

A region build and a siting run from the terminal: [docs/runbook.md](docs/runbook.md)
§6b-§6e. The agents in ADK's own trace viewer: `adk web adk_agents`.

## Tests

```bash
python -m pytest                                        # the code, no model calls
KAT_API_URL=https://<service-url> python -m pytest      # known answers against a deployed API
```

Known-answer tests check points whose correct answer is already known, such as
"Kanheri Caves is inside Sanjay Gandhi National Park". The code check that runs
inside the agents' review loop (citations, numbers, framing) is tested without a model.

## Deploy

The API runs on Cloud Run, region builds as a Cloud Run Job from the same image, and
the web app on Firebase Hosting with `/api/**` forwarded to the API. Every command,
with the service accounts and their roles: [docs/runbook.md](docs/runbook.md) §4.

## Layout

```
app/          FastAPI service: runs, regions, requests, onboarding API; app/agents/ the run-time agents;
              app/screening/ is deterministic code (no model calls)
onboarding/   the region pack pipeline: stages/, adapters/, agents/ (scout, document collector), define.py
regions/      region packs in git: regions/maharashtra/
global/       the JAPAC opening-view layer
adk_agents/   the run-time agents for `adk web`
tests/        unit tests, known-answer tests
web/          front end (React + Vite, Firebase Hosting)
docs/         architecture, decisions, agents, pack build, screens, runbook, domain notes
```
