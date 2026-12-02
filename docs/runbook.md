# Runbook: rebuild everything from scratch

> Every command that has been run to set this project up, in order, with why.
> If the Google Cloud project, the credits or a laptop disappears, this file plus
> the repo is enough to rebuild. Keep it current: any new setup command goes here.
> **Last updated:** 2026-10-16 · **Current project:** `aibuilder2026`

Commands are PowerShell on Windows unless marked. `<PROJECT>` is the Cloud
project ID and `<NUMBER>` its project number (`gcloud projects describe <PROJECT>
--format="value(projectNumber)"`).

---

## 0. What exists, and where

| Thing | Where it lives | If lost, rebuild from |
|---|---|---|
| Code, region packs, docs | This folder, and GitHub: [github.com/akjha-17/buildable](https://github.com/akjha-17/buildable) (public) | `git clone` |
| Protected-area GeoJSON | `regions/maharashtra/protected_areas.geojson` | `scripts/build_protected_areas.py` (§6) |
| Earth Engine table asset | `projects/<PROJECT>/assets/maharashtra_protected_areas` | The GeoJSON, via `scripts/upload_protected_areas.py` (§6) |
| API | Cloud Run service `siting-api`, region `asia-south1` | `gcloud run deploy` (§4) |
| Container images | Artifact Registry repo `cloud-run-source-deploy` | Rebuilt by every deploy |
| Web page | Firebase Hosting site `<PROJECT>.web.app` | `firebase deploy` (§5) |
| Earth Engine registration | Cloud console, project settings | Re-register (§2) |
| IAM grants | Project IAM policy | §3 and §4 |
| Budget alert | Billing account | §1 |
| Siting runs (run, sites, events) | Firestore `(default)`, asia-south1 | Not rebuilt: runs are history; a new run makes new ones (§3) |
| Geocoding key | Secret Manager `geocoding-key` | A new restricted key (§3) |
| Region documents | Bucket `<PROJECT>-region-packs` (private); Vertex AI Search data store `maharashtra-docs`, search app `maharashtra-search` | `sources.yaml` URLs, via §6c |

Nothing important lives only in the cloud. Everything in the cloud is either
rebuilt by a command from this repo or re-created by a console step below.

---

## 1. Tools and accounts (once per machine / per project)

Install: Google Cloud CLI, Python 3.11+, Node.js, Docker Desktop (optional).

**This laptop's network inspects HTTPS** and re-signs traffic with its own
certificate. Windows trusts it; Node and Python don't by default. Fixes (they
make the tools trust the Windows certificate store; they do not disable checks):

```powershell
# Node (Firebase CLI): permanent for your user; open a new terminal after
[Environment]::SetEnvironmentVariable("NODE_OPTIONS","--use-system-ca","User")
# Python: the `truststore` package (in requirements-dev.txt); scripts call it
```
Never use `NODE_TLS_REJECT_UNAUTHORIZED=0` or `verify=False`: they turn checking off.

Console steps (no command exists, or it's safer by hand):
1. **Create the project** at console.cloud.google.com (a fresh one: the
   competition needs a new project). **Link billing.**
2. **Budget alert:** Billing → Budgets & alerts → Create budget. Scope to this
   project only; thresholds 50/90/100 % actual plus 100 % forecasted. It only
   emails; it never stops spending.

Log in:
```powershell
gcloud auth login                                   # you, for gcloud commands
gcloud auth application-default login               # you, for code (ADC: Python libraries)
gcloud config set project <PROJECT>
gcloud auth application-default set-quota-project <PROJECT>
npm i -g firebase-tools
firebase login --no-localhost
```
Why two logins: `gcloud auth login` authorises the `gcloud` tool itself;
Application Default Credentials (ADC) are what libraries such as `earthengine-api`
pick up automatically when your code runs locally.

---

## 2. Earth Engine

1. code.earthengine.google.com/register → **noncommercial** → "Individual research
   or noncommercial use" (only if true) → pick the existing project → questionnaire
   → **Contributor tier** (needs billing, not charged). Approval was immediate.
2. Open the Code Editor, select the project, open the **Assets** tab once. This
   creates the project's asset root; without it, uploads fail with
   "Asset 'projects/<PROJECT>/assets' does not exist".
   Use **Cloud assets** (`projects/<PROJECT>/assets/...`), not the legacy "Home
   folder": cloud assets follow project IAM, so teammates and Cloud Run can read them.

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt
python -c "import ee; ee.Initialize(project='<PROJECT>'); print(ee.Number(1).getInfo())"   # prints 1
```

---

## 3. APIs and people

```powershell
gcloud services enable aiplatform.googleapis.com run.googleapis.com artifactregistry.googleapis.com cloudbuild.googleapis.com firestore.googleapis.com storage.googleapis.com secretmanager.googleapis.com discoveryengine.googleapis.com earthengine.googleapis.com maps-backend.googleapis.com

# Firestore: one database, created 15 Oct 2026. The location can never be changed.
gcloud firestore databases create --location=asia-south1 --type=firestore-native --project <PROJECT>

# Geocoding (15 Oct 2026): a server key that can call only the Geocoding API, kept in Secret Manager.
# The key string is piped straight into the secret, so it never appears on screen or in a file.
gcloud services enable geocoding-backend.googleapis.com apikeys.googleapis.com --project <PROJECT>
gcloud services api-keys create --project <PROJECT> --display-name="Geocoding (server, siting-api)" --api-target=service=geocoding-backend.googleapis.com
gcloud services api-keys get-key-string <KEY_RESOURCE_NAME> --format="value(keyString)" | gcloud secrets create geocoding-key --project <PROJECT> --replication-policy=automatic --data-file=-

# Teammate as Owner (they may need to accept an emailed invitation)
gcloud projects add-iam-policy-binding <PROJECT> --member="user:<TEAMMATE_EMAIL>" --role="roles/owner"
```
Billing access is separate: Billing → Account management → Add principal.

---

## 4. API on Cloud Run

**Service-account grants.** Cloud Run and Cloud Build run as the project's default
Compute Engine service account `<NUMBER>-compute@developer.gserviceaccount.com`.
On new projects it has no roles, so grant exactly what's needed:

```powershell
$SA = "serviceAccount:<NUMBER>-compute@developer.gserviceaccount.com"
# Build: read uploaded source, push the image, write logs
gcloud projects add-iam-policy-binding <PROJECT> --member=$SA --role="roles/cloudbuild.builds.builder"
# Runtime: use the project's APIs, and read Earth Engine data and assets
gcloud projects add-iam-policy-binding <PROJECT> --member=$SA --role="roles/serviceusage.serviceUsageConsumer"
gcloud projects add-iam-policy-binding <PROJECT> --member=$SA --role="roles/earthengine.viewer"
```
Symptoms if missing: deploy fails with `storage.objects.get` denied (build role);
`/screen/point` returns 500 and the logs say "Caller does not have required
permission to use project" (runtime roles). Local runs work anyway, because they
run as you.

**Deploy** (from the repo root; Cloud Build builds the Dockerfile in the cloud):
```powershell
gcloud run deploy siting-api --source . --project <PROJECT> --region asia-south1
# First time only: make it public (anyone may call it; nobody may change it)
gcloud run services add-iam-policy-binding siting-api --region asia-south1 --project <PROJECT> --member=allUsers --role=roles/run.invoker
```
Useful:
```powershell
gcloud run services logs read siting-api --region asia-south1 --limit 50   # what the app printed
gcloud run revisions list --service siting-api --region asia-south1        # every deploy
gcloud run services proxy siting-api --region asia-south1                  # test a private service at localhost:8080
```
Rollback: Cloud Run console → service → Revisions → send 100 % traffic to an older one.

### 4b. The API and the onboarding job, with their own identities (17 Oct 2026)

Each gets its own service account because they need different rights (project.md §6):
the API reads, signs checkpoints and starts builds; the job builds packs and loads
search indexes.

```bash
P=aibuilder2026; R=asia-south1; BUCKET=$P-region-packs
gcloud iam service-accounts create siting-api --project $P --display-name "siting-api (Cloud Run service)"
gcloud iam service-accounts create onboard-job --project $P --display-name "onboard (Cloud Run Job)"
API=serviceAccount:siting-api@$P.iam.gserviceaccount.com
JOB=serviceAccount:onboard-job@$P.iam.gserviceaccount.com
for role in aiplatform.user discoveryengine.viewer datastore.user earthengine.viewer serviceusage.serviceUsageConsumer; do
  gcloud projects add-iam-policy-binding $P --member=$API --role=roles/$role --condition=None -q >/dev/null; done
for role in aiplatform.user discoveryengine.editor datastore.user earthengine.viewer serviceusage.serviceUsageConsumer; do
  gcloud projects add-iam-policy-binding $P --member=$JOB --role=roles/$role --condition=None -q >/dev/null; done
gcloud secrets add-iam-policy-binding geocoding-key --project $P --member=$API --role=roles/secretmanager.secretAccessor
gcloud storage buckets add-iam-policy-binding gs://$BUCKET --member=$API --role=roles/storage.objectAdmin
gcloud storage buckets add-iam-policy-binding gs://$BUCKET --member=$JOB --role=roles/storage.admin
```

Deploy the API (Cloud Build builds the Dockerfile), then create the job from the
same image:
```bash
gcloud run deploy siting-api --source . --project $P --region $R --service-account siting-api@$P.iam.gserviceaccount.com \
  --no-cpu-throttling --min-instances 1 --timeout 900 --memory 2Gi --cpu 2 \
  --set-env-vars GOOGLE_CLOUD_PROJECT=$P,SITING_RUN_STORE=firestore,SITING_PACK_BUCKET=$BUCKET,ONBOARDING_JOB=onboard,ONBOARDING_JOB_REGION=$R,SITING_REQUIRE_SIGNIN=1 \
  --set-secrets GEOCODING_API_KEY=geocoding-key:latest
IMAGE=$(gcloud run services describe siting-api --project $P --region $R --format='value(spec.template.spec.containers[0].image)')
gcloud run jobs create onboard --image $IMAGE --project $P --region $R --service-account onboard-job@$P.iam.gserviceaccount.com \
  --command python,-m,onboarding.run --args maharashtra --memory 16Gi --cpu 4 --task-timeout 6h --max-retries 0 \
  --set-env-vars GOOGLE_CLOUD_PROJECT=$P,SITING_RUN_STORE=firestore,SITING_PACK_BUCKET=$BUCKET
# The API starts executions with its own arguments: it needs to run the job with overrides.
gcloud run jobs add-iam-policy-binding onboard --project $P --region $R --member=$API --role=roles/run.developer
```
- After each later `gcloud run deploy`, update the job to the new image:
  `gcloud run jobs update onboard --image $IMAGE --project $P --region $R`.
- `--min-instances 1` with CPU always allocated keeps one instance warm: about
  $1.90 a day. The job costs only while a build runs.
- `SITING_REQUIRE_SIGNIN=1` puts the Build screen's reads behind Google sign-in (D36);
  the sample run stays public (D21).

### 4c. Model Armor (22 Nov 2026, D49)

Model Armor screens text before a model reads it and before a person sees a model's
reply. Its templates (saved sets of filters) live in `asia-south1`, next to Cloud Run.
```bash
gcloud services enable modelarmor.googleapis.com --project $P
python -m scripts.setup_model_armor          # creates or updates the templates; safe to run again
for who in $API $JOB; do
  gcloud projects add-iam-policy-binding $P --member=$who --role=roles/modelarmor.user --condition=None -q >/dev/null; done
```
- `MODEL_ARMOR=off` skips screening (the tests set it). A check that fails or takes over
  `MODEL_ARMOR_WAIT_S` (4) seconds lets the text through, logged; `MODEL_ARMOR_FAIL_CLOSED=1`
  blocks instead.
- Model Armor's own screening log is **off** (`log_sanitize_operations=False`): its
  entries keep the screened text (`sanitizationInput.text`), so a password someone pasted
  would land in Cloud Logging. The API logs which filters matched, never the text:
  `gcloud logging read 'textPayload:"withheld"' --project $P --limit 5`. Changes to a
  template are logged (`log_template_operations`).
- **Deployed 2 Dec 2026** as `siting-api-00021-fet`, built on the previous live image
  (`siting-api@sha256:3c5325347a0b…`) plus `app/` and `google-cloud-modelarmor==0.7.5`, so no
  other library changed. Tested first with no traffic (`--no-traffic --tag armor`). The
  `onboard` job still runs the previous image.
- **Traffic is pinned to that revision:** a later `gcloud run deploy` serves nobody until
  `gcloud run services update-traffic` moves traffic to it.
- **Fallbacks** (the API and page work in any old/new combination):
  ```bash
  # API: back to the 18 Oct version
  gcloud run services update-traffic siting-api --region $R --project $P --to-revisions siting-api-00020-pzk=100
  # API: forward again
  gcloud run services update-traffic siting-api --region $R --project $P --to-revisions siting-api-00021-fet=100
  # Page: back to the 18 Oct page (channel `backup` expires 1 Jan 2027)
  firebase hosting:clone $P:backup $P:live --project $P
  ```

---

## 5. Web page on Firebase Hosting

```powershell
firebase projects:addfirebase <PROJECT>    # once: turns the Cloud project into a Firebase project
firebase deploy --only hosting             # publishes web/
firebase emulators:start --only hosting    # local preview at localhost:5000
```
Local page against a local API: run `uvicorn app.main:app --port 8080`, then open
`http://localhost:5000/?api=http://localhost:8080`.

---

## 6. Region pack data (per region)

```powershell
python scripts/build_protected_areas.py maharashtra    # OpenStreetMap -> regions/maharashtra/protected_areas.geojson
python scripts/upload_protected_areas.py maharashtra   # GeoJSON -> Earth Engine table asset (a batch task)
```
- The build reads the bounding box from `regions/<region>/region.yaml`.
- Review the printed kept/ignored lists before committing the output.
- **Planned (build plan step 1b):** these two scripts move into the onboarding
  pipeline (`python -m onboarding.run <region> ...`, later a Cloud Run Job). The
  commands here will be replaced by those when it exists; see
  [onboarding.md](onboarding.md) §8.
- It uses the main Overpass server only; if it keeps failing, retry later.
  `--mirror` works but returned months-old data when tried.
- The API uses the asset when it exists, and silently falls back to sending the
  GeoJSON with each request (slow, ~20 s per lookup) when it doesn't.

---

## 6b. Run the app and a region build on this machine

```powershell
pip install -r requirements-dev.txt          # once, and after requirements change
cd web; npm install; cd ..                   # once
.\scripts\dev.ps1                            # API on :8080, web app on :5173, each in its own window
```
Open `http://localhost:5173/build`. The script sets `SITING_LOCAL_ADMIN=1`, which
turns on the screen's Start, Continue and Approve buttons; never set it on Cloud
Run. Why two servers: the API is Python, the web app is served by Vite, and Vite
forwards `/api/**` to the API exactly as Firebase Hosting will when deployed.

The same build from a terminal, without the screen:
```powershell
python -m onboarding.run maharashtra                          # stops at checkpoint A
python -m onboarding.approve maharashtra recipe --by "Name"   # after reading regions/maharashtra/recipe.yaml
python -m onboarding.run maharashtra --resume
```
- First build: downloads the all-India OpenStreetMap extract (1.7 GB, about
  6 minutes) into `.build/maharashtra/osm/`; later builds reuse it until
  `--refresh-osm`. Stage 2 then takes about 2 minutes, stages 4 to 9b about 3 more
  (the first time each copies its features out of the snapshot, about 40 s each).
- Stages 4 and 9a call Earth Engine as you (Application Default Credentials,
  §1). Their answers are cached in `.build/maharashtra/cache/ee/`.
- When the build looks right: `python -m onboarding.pull maharashtra` copies the
  draft pack files into `regions/maharashtra/`; review with `git diff`, then
  commit. Editing `recipe.yaml` voids its approval: approve it again before a
  full build.
- Draft pack files land in `.build/maharashtra/draft/`, run records in `.runs/`.
  Both are ignored by git and safe to delete; deleting `.build` means the next
  build downloads the extract again.
- The front end is no longer plain files in `web/`: `npm run build` writes
  `web/dist`, which is what `firebase deploy --only hosting` now publishes. The
  old landing page is kept at `web/public/legacy/landing.html` and is not
  published (`firebase.json` ignores `legacy/**`). Deployed 17 Oct to
  https://aibuilder2026.web.app: `cd web && npm run build`, then
  `firebase deploy --only hosting --project aibuilder2026`. Deploy the API first
  when its routes change: Hosting forwards `/api/**` to `siting-api`. The admin
  view is behind Google sign-in (D47).

---

## 6c. The region's documents in Vertex AI Search (15 Oct 2026)

```powershell
python -m onboarding.fetch_sources maharashtra   # fetch every listed document; hash, size and date go into sources.yaml
python -m onboarding.corpus maharashtra          # approved ones -> private bucket -> data store, schema, search app, import
```
- Only entries with `approved: true` in `sources.yaml` are loaded. The files stay
  in `.build/<region>/documents/` and in `gs://<PROJECT>-region-packs/<region>/raw/`
  (private, public access prevented): they are not ours to republish.
- `corpus` creates, if missing: the bucket (asia-south1), the data store
  `<region>-docs` (layout parser, passages of about 500 tokens), its metadata
  schema (corpus, district, status, ... filterable) and the search app
  `<region>-search` on the **Enterprise** edition, which is what returns passages.
  Safe to run again: the import replaces the corpus with exactly the approved documents.
- The import takes a few minutes after the command returns; until then searches
  return nothing.
- Cost: storage of a few MB is inside the free 10 GiB; the first 10,000 queries a
  month are free, then $4 per 1,000.

## 6d. A siting run on this machine (no front end yet)

```powershell
$env:SITING_LOCAL_ADMIN="1"; $env:SITING_ALLOW_DRAFT_PACKS="1"   # local user; read the draft pack
uvicorn app.main:app --port 8080
# in another window: one brief turn, then start the run (review in the background)
curl.exe -s -X POST localhost:8080/api/brief/turn -H "Content-Type: application/json" -d '{\"message\": \"200 MW within 80 km of Navi Mumbai, online 2029, 40 ha, hybrid cooling\"}'
curl.exe -s -X POST "localhost:8080/api/runs/<RUN_ID>/start"
curl.exe -s "localhost:8080/api/runs/<RUN_ID>?after=0"     # stages, funnel, events so far
```
- Models are called on Vertex AI as you (ADC, §1): no API key. The geocoding key
  is read from Secret Manager (§3).
- Runs are written to Firestore; `$env:SITING_STORE="memory"` keeps them in memory
  instead (tests do this).
- A review of 5 sites takes about 13 minutes and costs about $3.20 (measured
  16 Oct; see architecture §13).

**Play with the agents in ADK's own UI** (a sandbox: nothing is written back):
```powershell
adk web adk_agents     # open http://localhost:8000, pick "siting", type e.g. "20261015-e6e013 S-64"
```
The message names a run and one of its shortlisted sites; the site, brief and pack
load from Firestore as in a real review, then ADK's trace shows every agent, tool
call, state change and model call. Each message is a full review: a few minutes,
about $0.65. Its sessions are kept in `adk_agents/siting/.adk/` (ignored by git).
If `adk web` fails with `cannot import name '_ExtendedAttributes'`, the
OpenTelemetry packages drifted apart (packages installed one at a time): run
`pip install -r requirements.txt "opentelemetry-api<=1.42.1"`, which is the set a
fresh install picks for ADK 2.12.

---

## 6e. Region builds, both agents included (17 Oct 2026)

```powershell
python -m onboarding.run maharashtra                       # every stage; stops at checkpoint B for a person
python -m onboarding.approve maharashtra pack --by "Name" --documents all     # or: --documents id1,id2 (the rest rejected)
python -m onboarding.run maharashtra --resume              # stage 13: approved documents into search, published
python -m onboarding.pull maharashtra                      # draft files -> regions/maharashtra/ (layers, build report)
python -m onboarding.records copy <build id>               # its run records to Firestore, for the deployed Build screen

python -m onboarding.define "Johor" "Malaysia"             # a new region from a place name, into .packs/johor (D35)
python -m onboarding.run johor                             # define check, the scout; stops at checkpoint A
python -m onboarding.global_layers                         # the JAPAC opening-view layer (global/japac_water.json)
python -m app.runs.sample <run id>                         # make a finished siting run the public sample (D21)
```
- Read `REVIEW.md` before approving the pack: it lists every draft document the
  collector found, with the support check's verdict, the named projects and the gaps.
- The collector costs about $1.30 for Maharashtra (17 cells, Gemini Flash); the scout
  a little more (Gemini Pro), and only for a region whose recipe is not approved yet.

---

## 7. Verify (after every deploy and every data change)

```powershell
python -m pytest                                                             # local code, your login
python scripts/smoke.py https://<service-url>                                # every public route answers; private ones refuse
$env:KAT_API_URL="https://<service-url>"; python -m pytest                   # known answers against the deployed API
python scripts/cloud_test.py siting                                          # signed-in paths: brief, review on Cloud Run, decision, memo
python scripts/cloud_test.py build "Penang" "Malaysia"                       # a judge's build in the Cloud Run Job, both checkpoints
```
The cloud test signs in as a test user with a Firebase custom token, so it needs, for
the test only: `gcloud iam service-accounts add-iam-policy-binding
firebase-adminsdk-fbsvc@<PROJECT>.iam.gserviceaccount.com --member=user:<you>
--role=roles/iam.serviceAccountTokenCreator` (remove it afterwards). First run, 17 Oct:
both paths passed once the image carried libexpat (pyosmium needs it in the container).
Known-answer points live in `tests/known_answers.yaml`. Check each expected
answer on a real map (Code Editor, Satellite view) before setting `map_checked: true`.

---

## 8. Moving to a new project (credits run out, project lost)

Do §1–§5 with the new ID, then change the hard-coded values:

| File | Value |
|---|---|
| `.firebaserc` | `"default": "<PROJECT>"` |
| `regions/maharashtra/region.yaml` | `ee_asset: projects/<PROJECT>/assets/...` |
| `app/screening/ee_client.py` | default `PROJECT` (or set env `GOOGLE_CLOUD_PROJECT` on Cloud Run) |
| `app/main.py` | CORS origins `https://<PROJECT>.web.app`, `.firebaseapp.com` |
| `web/index.html` | the `API` URL (new Cloud Run URL) |
| `tests/test_known_answers.py` | example URL in the docstring |

Then §6 upload (the GeoJSON is in the repo, so no OpenStreetMap query is needed),
§4 deploy, §5 deploy, §7 verify. About an hour, plus Earth Engine registration.

---

## 9. Single points of failure right now

1. **One Google account owns billing.** Add the teammate to the billing account.
2. **Public Overpass servers** are only needed to *rebuild* the GeoJSON, which is
   committed, so an outage doesn't stop anything.

---

## 10. What the one-off exploration scripts found

Run from a scratch folder, not kept in the repo; their findings are recorded in
project.md §5:
- WDPA property names; India has only international designations in public WDPA.
- Aqueduct future columns: `bau50_ws_x_r` etc.; baseline `bws_raw`.
- OpenStreetMap tag mix in Maharashtra, used to write the rule in
  `scripts/build_protected_areas.py`.
