"""Smoke-test a deployed API: every public route answers, and private ones refuse without sign-in.

    python scripts/smoke.py https://siting-api-xxxx.a.run.app
"""

import sys
import time

import httpx


def main(base: str) -> int:
    base = base.rstrip("/")
    checks = [
        ("GET", "/api/health", 200),
        ("GET", "/api/regions", 200),
        ("GET", "/api/regions/maharashtra", 200),
        ("GET", "/api/regions/maharashtra/layers", 200),
        ("GET", "/api/regions/maharashtra/layers/water", 200),
        ("GET", "/api/regions/maharashtra/layers/heat", 200),
        ("GET", "/api/regions/maharashtra/layers/ruled_out", 200),
        ("GET", "/api/regions/maharashtra/build", 200),
        ("GET", "/api/regions/maharashtra/preview?lat=19.03&lon=73.03&max_distance_km=80&min_area_ha=40", 200),
        ("GET", "/api/layers/japac", 200),
        ("GET", "/api/onboarding/stages", 200),
        ("GET", "/api/onboarding/runs", 401),  # the Build screen needs sign-in when deployed (D36)
        ("GET", "/api/runs", 401),
        ("POST", "/api/brief/turn", 401),
        ("GET", "/api/region-requests", 401),
    ]
    failed = 0
    with httpx.Client(timeout=60) as http:
        for method, path, expected in checks:
            started = time.monotonic()
            response = http.request(method, base + path, json={"message": "hi"} if method == "POST" else None)
            ok = response.status_code == expected
            failed += not ok
            note = ""
            if ok and path == "/api/regions":
                note = " · " + ", ".join(f"{r['name']} ({r['status_label']})" for r in response.json())
            elif ok and "preview" in path:
                note = f" · {response.json()['candidates']} candidates"
            print(f"{'ok  ' if ok else 'FAIL'} {response.status_code} {method:4} {path[:70]:<70} {time.monotonic() - started:5.2f}s{note}")
    print("all good" if not failed else f"{failed} failed")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1]))
