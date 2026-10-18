# Stack primer — agents and the Google stack, in plain words

> For anyone new to agents or to Google Cloud. Each idea is explained in general
> terms first, then as the Google product we use, then how it shows up in our
> code. Deeper explanations are in [concepts.md](concepts.md); how the pieces fit
> together is in [architecture.md](architecture.md).
> **Last updated:** 2026-10-01

---

## 1. The map: general idea → Google product → our use

| General idea | In one line | Google product | Where it is in our system | Equivalent elsewhere |
|---|---|---|---|---|
| Large language model | Predicts text; can return JSON and ask for tools | **Gemini** (on Vertex AI) | Every model call; Flash for most, Pro for the critic and memo | GPT and others |
| Structured output | Make the model return JSON matching a schema | Gemini `response_schema` | Brief parsing; the `*_format` steps | JSON mode |
| Tool (function) calling | The model asks *your code* to run a function and gets the result back | Gemini function calling | Every number the agents use | Same idea in every LLM API |
| Agent framework | Code that runs the model ↔ tool loop and wires agents together | **ADK** (Agent Development Kit) | `app/agents/` | LangGraph, OpenAI Agents SDK, CrewAI |
| Workflow agents | Fixed order: in sequence, in parallel, in a loop | ADK `SequentialAgent`, `ParallelAgent`, `LoopAgent` | The site pipeline | LangGraph graphs |
| Retrieval (RAG) | Find the right passages before the model answers | **Vertex AI Search** (API name: Discovery Engine) | Policy, water and community search tools | pgvector, Pinecone, Elasticsearch |
| Tool protocol | A standard way to expose tools to any AI client | **MCP** (open standard, not Google's) | `siting-geo` | Same everywhere |
| Serverless container | Give it a container, get an HTTPS URL; scales to zero | **Cloud Run** service | `siting-api`, `siting-geo` | AWS Fargate/App Runner, Azure Container Apps |
| Batch container | Runs to completion, no URL, can run for hours | **Cloud Run Job** | `onboard` | AWS Batch, Kubernetes Job |
| Static hosting + CDN | Serves the built web app worldwide | **Firebase Hosting** | `web/dist` | Netlify, Vercel |
| Sign-in | Let users log in with Google | **Firebase Authentication** | Google sign-in | Auth0, Cognito |
| Realtime document database | Store JSON documents; clients get changes pushed live | **Firestore** with `onSnapshot` | Runs, sites, events, decisions | Supabase realtime, DynamoDB Streams + WebSockets |
| Object storage | Files of any size | **Cloud Storage** | Raw documents, onboarding drafts | S3 |
| Planetary geospatial compute | Run raster and vector analysis next to huge public datasets | **Earth Engine** | Build-time surfaces for parcel facts and map layers; the quick look (`/screen/point`) | Planetary Computer, local rasterio/xarray |
| Web map | Interactive base map | **Maps JavaScript API** (vector map, Map ID) + deck.gl | Workspace and Brief maps | Mapbox GL, MapLibre |
| Geocoding | Place name → coordinates | **Geocoding API** | Brief pin | Nominatim |
| Secrets | Keep keys out of code | **Secret Manager** | Geocoding key | Vault, AWS Secrets Manager |
| Identity for software | Software gets an identity with only the permissions it needs | **Service accounts + IAM** | One per service | AWS IAM roles |
| Build and deploy | Turn the repo into a container and ship it | **Cloud Build** + **Artifact Registry** via `gcloud run deploy --source .` | Every deploy | GitHub Actions + Docker Hub |
| Logs and traces | See what happened | **Cloud Logging**, **Cloud Trace** | Structured logs; optional ADK traces | Datadog, Grafana |

---

## 2. Agents, from zero

**A model call** sends text in and gets text out. Nothing more.

**Tool calling** adds one trick: you describe functions to the model (name,
description, parameters). Instead of answering, the model can reply "please call
`water_stress(site_id='S-07')`". *Your* code runs it and sends the result back.
The model continues, maybe calls another tool, and finally answers. The model
never runs code; it only asks.

```
you → model:   instructions + question + tool descriptions
model → you:   call water_stress("S-07")
you:           run it → {"today": 0.34, "y2050": 0.58}
you → model:   here is the result
model → you:   final answer (or another tool call)
```

**An agent** is that loop wrapped up: a model, an instruction, and a set of
tools, left to decide which tools to call and when to stop. Our water agent
decides how many searches to run and what to search for.

**A workflow** is the opposite: a fixed order you wrote. Most real systems are
workflows with a few agentic steps, and saying which is which is a sign of
maturity. Ours:

| Part | Workflow or agent? |
|---|---|
| Find → rules → measurements | Workflow (plain code) |
| Water, policy, community specialists | Agents (each chooses its tool calls) |
| Specialists, then adjudicator, then critic | Workflow (order fixed by us) |
| The critic deciding to stop the loop | Agentic |

**Why several agents and not one big one?** Each specialist has a narrow job, its
own documents and tools, and a small context, so errors are easy to locate and
each one can be tested on its own. The test we apply: if an agent could be merged
into another with no loss, merge it.

---

## 3. ADK vocabulary

| Term | What it means | In our code |
|---|---|---|
| `LlmAgent` (also `Agent`) | A model + instruction + tools; runs the tool loop | water, policy, community, adjudicator, critic |
| Tool | A Python function with a good docstring, given to an agent | `site_facts`, `search_water_docs`, ... |
| `SequentialAgent` | Runs sub-agents one after another | `water_step` = water → water_format; the whole site pipeline |
| `ParallelAgent` | Runs sub-agents at the same time | water ∥ policy ∥ community |
| `LoopAgent` | Repeats sub-agents until one signals stop or a max is hit | adjudicator ⇄ critic, max 3 |
| Session | One conversation's events and a **state** dictionary | One per site per run |
| State | Shared key → value store for a session | `water_findings`, `draft`, `critic_objections` |
| `output_key` | Saves an agent's final answer into state under that key | `output_key="water_findings"` |
| `{placeholder}` in an instruction | Filled from state before the model sees it | `"Revise to answer {critic_objections}"` |
| `escalate` | A tool sets `tool_context.actions.escalate = True` to end a loop | The critic's `approve()` |
| Runner | Runs an agent for a session and streams **events** | `app/runs/orchestrator.py` |
| Event | One step: a model turn, a tool call, a tool result; has author and token usage | Mapped to our Firestore events |
| Callbacks | Hooks before/after model and tool calls | Guardrails only |
| `adk web` | Local UI that shows every step, tool call and state change | Debugging; deck screenshots |
| `output_schema` | Forces structured output; don't combine with tools | Only on `*_format` agents |

---

## 4. Vertex AI Search vocabulary

| Term | Meaning | Ours |
|---|---|---|
| Data store | One searchable collection of documents | Three per region: `maharashtra-policy`, `-water`, `-community` |
| Unstructured documents with metadata | PDFs/HTML plus a JSON record of fields | Fields from `sources.yaml`: issuer, date, status, language, district |
| Import | Load documents from Cloud Storage | Onboarding publish step, approved documents only |
| Search app / serving config | The endpoint you query | One per data store |
| Filter | Restrict results by metadata | `district: ANY("Raigad", "statewide")` |
| Snippets / extractive segments | The passage text returned with each hit | What the agents cite |

It does the RAG plumbing for us: chunking, embeddings, keyword + vector (hybrid)
search and re-ranking.

---

## 5. Cloud Run vocabulary

| Term | Meaning | Ours |
|---|---|---|
| Service | Container + URL, scales with requests | `siting-api`, `siting-geo` |
| Job | Container that runs to completion, no URL | `onboard` |
| Revision | An immutable deploy of a service; you can roll back | Every `gcloud run deploy` |
| Min instances | Keep N warm to avoid cold starts | 1 for `siting-api` during judging |
| CPU always allocated ("instance-based billing") | CPU isn't throttled after a response is sent | Needed for background review (D11) |
| Request timeout | Max time per request | 900 s on `siting-api` |
| Invoker | The IAM role allowed to call a service | Public for `siting-api` (Hosting calls it); only the API's account for `siting-geo` |

---

## 6. Firebase, inside the same Google Cloud project

Firebase is Google's app-developer layer on top of Google Cloud. The same
project ID appears in both consoles.

| Piece | What it gives us |
|---|---|
| Hosting | Serves the React build; rewrites `/api/**` to Cloud Run so everything is one origin |
| Authentication | Google sign-in in the browser; the API verifies the ID token |
| Firestore (shared with Google Cloud) | The browser subscribes with `onSnapshot`; security rules decide what it may read |

---

## 7. Identity and credentials, the short version

- **People** sign in with Google (Firebase Auth) to use the app, and with
  `gcloud auth login` to run commands.
- **Code on your laptop** uses Application Default Credentials (`gcloud auth
  application-default login`).
- **Code on Cloud Run** runs as a **service account**; client libraries pick it
  up automatically. No key files anywhere.
- **Service to service** (API → geo server): the caller asks Google for a signed
  ID token for the callee's URL and sends it; Cloud Run checks the caller has the
  Invoker role.
- **Browser keys** (Maps) aren't secret but are restricted to our domains.
  **Server keys** (Geocoding) live in Secret Manager.

---

## 8. One run, naming every product it touches

1. The browser loads the app from **Firebase Hosting** and signs in with
   **Firebase Auth**.
2. The brief goes to `siting-api` on **Cloud Run** (through the Hosting
   rewrite), which asks **Gemini** to parse it and the **Geocoding API** for the
   pin, and saves a draft in **Firestore**.
3. Start: the API runs the funnel in plain Python over the region pack (built
   earlier with **Earth Engine** and OpenStreetMap), writes sites to
   **Firestore**, and answers at once.
4. In the background, **ADK** runs the agents per site; they call **Gemini**,
   search documents in **Vertex AI Search**, and call geo tools (later over
   **MCP** on a second **Cloud Run** service). Every step is written to
   **Firestore**.
5. The browser, subscribed with `onSnapshot`, shows it live on a **Maps
   JavaScript API** map with deck.gl layers.
6. The decision goes back through the API into **Firestore**; the memo is one
   **Gemini Pro** call.
