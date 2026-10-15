# Runbook: rebuild everything from scratch

> Every command that has been run to set this project up, in order, with why.
> If the Google Cloud project, the credits or a laptop disappears, this file plus
> the repo is enough to rebuild. Keep it current: any new setup command goes here.
> **Last updated:** 2026-10-11 · **Current project:** `aibuilder2026`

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

# Teammate as Owner (they may need to accept an emailed invitation)
gcloud projects add-iam-policy-binding <PROJECT> --member="user:kaus.bann@gmail.com" --role="roles/owner"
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
  `--refresh-osm`. Stage 2 then takes about 2 minutes.
- Draft pack files land in `.build/maharashtra/draft/`, run records in `.runs/`.
  Both are ignored by git and safe to delete; deleting `.build` means the next
  build downloads the extract again.
- The front end is no longer plain files in `web/`: `npm run build` writes
  `web/dist`, which is what `firebase deploy --only hosting` now publishes. The
  old landing page is kept at `web/public/legacy/landing.html`. **Don't deploy
  Hosting yet**: the `/api/**` rewrite in `firebase.json` needs the API
  redeployed first, and the Build screen must be behind Google sign-in before it
  is public (D34, D36).

---

## 7. Verify (after every deploy and every data change)

```powershell
python -m pytest                                                             # local code, your login
$env:KAT_API_URL="https://<service-url>"; python -m pytest                   # the deployed API
```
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
CLAUDE.md §5:
- WDPA property names; India has only international designations in public WDPA.
- Aqueduct future columns: `bau50_ws_x_r` etc.; baseline `bws_raw`.
- OpenStreetMap tag mix in Maharashtra, used to write the rule in
  `scripts/build_protected_areas.py`.
