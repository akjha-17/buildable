import os
import threading

from fastapi import APIRouter, FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware

from app.api import brief, onboarding, regions, requests, runs
from app.regions import DEFAULT_REGION, load_region
from app.screening.ee_client import point_check

app = FastAPI(title="Buildable API: siting under constraints")

if os.environ.get("K_SERVICE"):  # on Cloud Run: a new instance's first call to Model Armor is slow, so make it off the request path
    from app.security.model_armor import keep_warm

    threading.Thread(target=keep_warm, daemon=True, name="model-armor-warm").start()

# The front end is served from Firebase Hosting; allow it to call this API.
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "https://aibuilder2026.web.app",
        "https://aibuilder2026.firebaseapp.com",
        "http://localhost:5000",
        "http://localhost:5173",
    ],
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)
# Layer files are a few hundred kB of numbers; compressed they are a quarter of that.
app.add_middleware(GZipMiddleware, minimum_size=1000)


# Every route lives under /api, the prefix Firebase Hosting forwards to this
# service (D20), so the web app uses the same paths locally and deployed. The
# two oldest routes also keep their original paths, which the deployed landing
# page and the known-answer tests call.
api = APIRouter(prefix="/api")


@app.get("/health")
@api.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


# Points outside the region's bounding box are rejected. This also stops a public
# endpoint from being used to burn Earth Engine quota on arbitrary locations.
@app.get("/screen/point")
@api.get("/screen/point")
def screen_point(
    lat: float = Query(ge=-90, le=90),
    lon: float = Query(ge=-180, le=180),
    region: str = Query(DEFAULT_REGION, pattern="^[a-z_]+$"),
) -> dict:
    try:
        bbox = load_region(region)["bbox"]
    except FileNotFoundError:
        raise HTTPException(404, f"Unknown region: {region}")
    if not (bbox["south"] <= lat <= bbox["north"] and bbox["west"] <= lon <= bbox["east"]):
        raise HTTPException(422, f"Point is outside the {region} region")
    return point_check(lat, lon, region)


api.include_router(onboarding.router)
api.include_router(regions.router)
api.include_router(requests.router)
api.include_router(runs.router)
api.include_router(brief.router)
app.include_router(api)
