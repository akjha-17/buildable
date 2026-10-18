"""A pin outside every region pack (D5): request the region, or take a quick look with global data.

A user can only request a region; an admin starts its build (D34). The admin
view lists every request, newest first, with any build started from it.
"""

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field

from app.auth import User, current_user, google_user
from app.docs_store import DocStore, LimitReached, get_docs
from app.models import now

router = APIRouter(tags=["region requests"])

QUICK_LOOKS_PER_USER = 20  # a day (D27)


class RegionRequest(BaseModel):
    place: str = Field(min_length=2, max_length=200)  # what the user typed, e.g. "Johor, Malaysia"
    lat: float | None = Field(None, ge=-90, le=90)
    lon: float | None = Field(None, ge=-180, le=180)
    note: str | None = Field(None, max_length=1000)


@router.post("/region-requests", status_code=201)
def request_region(body: RegionRequest, user: User = Depends(current_user), docs: DocStore = Depends(get_docs)) -> dict:
    """Ask for a region that has no pack. Code finds it on the map; nobody types coordinates (docs/project.md §2)."""
    from app.geocode import geocode

    found = geocode(body.place, region=None) or []
    best = found[0] if found else {}
    request = {
        "place": body.place,
        "label": best.get("label") or body.place,
        "lat": body.lat if body.lat is not None else best.get("lat"),
        "lon": body.lon if body.lon is not None else best.get("lon"),
        "country": best.get("country"),
        "admin_area": best.get("admin_area"),
        "note": body.note,
        "requested_by": user.uid,
        "requested_by_name": user.name or user.email,
        "created_at": now().isoformat(),
        "status": "open",
        "build_run_id": None,
        "region": None,
    }
    request["id"] = docs.add("region_requests", request)
    return request


@router.get("/region-requests")
def list_requests(user: User = Depends(current_user), docs: DocStore = Depends(get_docs)) -> list[dict]:
    """Every request, newest first: what the admin view shows (D5, D34)."""
    return docs.list("region_requests")


class Rejection(BaseModel):
    reason: str | None = Field(None, max_length=500)


@router.post("/region-requests/{request_id}/reject")
def reject_request(request_id: str, body: Rejection, user: User = Depends(google_user), docs: DocStore = Depends(get_docs)) -> dict:
    """An admin declines a request; it stays listed, marked rejected, with who and why."""
    request = docs.get("region_requests", request_id)
    if request is None:
        raise HTTPException(404, "No such region request")
    if request.get("status") in ("building", "defined"):
        raise HTTPException(409, "A build was already started from this request")
    fields = {"status": "rejected", "rejected_by": user.name or user.email or user.uid, "rejected_on": now().isoformat(),
              "rejected_reason": body.reason}
    docs.update("region_requests", request_id, fields)
    return {**request, **fields, "id": request_id}


@router.get("/quick-look")
def quick(lat: float = Query(ge=-90, le=90), lon: float = Query(ge=-180, le=180),
          user: User = Depends(current_user), docs: DocStore = Depends(get_docs)) -> dict:
    """Global facts for a point outside every pack (D27): limited per user per day, cached per small hexagon."""
    from app.screening.quick_look import cached_quick_look

    try:
        docs.consume([(f"{user.uid}:{now():%Y-%m-%d}", "quick_looks", QUICK_LOOKS_PER_USER)])
    except LimitReached as error:
        raise HTTPException(429, error.message)
    except Exception:
        pass  # the local admin has no limit store issues to report
    try:
        answer, cached = cached_quick_look(docs, lat, lon)
    except Exception as error:
        raise HTTPException(502, f"Earth Engine did not answer: {str(error)[:200]}")
    return {**answer, "from_cache": cached}
