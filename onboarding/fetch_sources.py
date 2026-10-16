"""Fetch every document listed in regions/<name>/sources.yaml and record what was fetched.

    python -m onboarding.fetch_sources maharashtra

Each file goes to .build/<name>/documents/ (never committed: these are other
people's documents). Its hash, size, type and the date it was retrieved are
written back into sources.yaml, so a person can see exactly what they approve.
A fetch that fails, or returns something that isn't the document, is reported
and left unrecorded; it never stops the others.
"""

import argparse
import hashlib
import sys
from datetime import date

import yaml

from app.regions import REGIONS_DIR
from app.store import REPO
from onboarding.adapters.osm_extract import use_os_certificates

# Some sites refuse requests without a browser-like agent; we say who we are as well.
AGENT = "Mozilla/5.0 (compatible; SitingUnderConstraint/0.1; hackathon prototype; screening research)"
EXTENSIONS = {"application/pdf": "pdf", "text/html": "html"}


def main(argv: list[str] | None = None) -> int:
    import httpx

    parser = argparse.ArgumentParser(prog="python -m onboarding.fetch_sources")
    parser.add_argument("region")
    args = parser.parse_args(argv)
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    use_os_certificates()

    path = REGIONS_DIR / args.region / "sources.yaml"
    header = path.read_text(encoding="utf-8").split("\n- id:", 1)[0]
    entries = yaml.safe_load(path.read_text(encoding="utf-8"))
    folder = REPO / ".build" / args.region / "documents"
    folder.mkdir(parents=True, exist_ok=True)

    failed = 0
    with httpx.Client(follow_redirects=True, timeout=60, headers={"User-Agent": AGENT}) as http:
        for entry in entries:
            try:
                response = http.get(entry["url"])
                response.raise_for_status()
            except Exception as error:
                failed += 1
                print(f"FAILED  {entry['id']:<36} {type(error).__name__}: {str(error)[:90]}")
                continue
            kind = response.headers.get("content-type", "").split(";")[0].strip()
            body = response.content
            extension = EXTENSIONS.get(kind, "bin")
            if extension == "bin" or len(body) < 2000:
                failed += 1
                print(f"FAILED  {entry['id']:<36} got {kind or 'no type'}, {len(body)} bytes: not the document")
                continue
            target = folder / f"{entry['id']}.{extension}"
            target.write_bytes(body)
            entry.update({
                "retrieved": date.today().isoformat(),
                "sha256": hashlib.sha256(body).hexdigest(),
                "bytes": len(body),
                "mime_type": kind,
                "file": target.name,
                "found_by": "web search by Claude Code for the team",
                "found_on": date.today().isoformat(),
                "licence": "not ours to republish: URL and hash only",
            })
            entry.setdefault("approved", False)
            entry.setdefault("approved_by", None)
            entry.setdefault("approved_on", None)
            print(f"ok      {entry['id']:<36} {extension:<4} {len(body) / 1e6:6.2f} MB")

    body = yaml.safe_dump(entries, sort_keys=False, allow_unicode=True, width=110)
    path.write_text(header.rstrip() + "\n\n" + body, encoding="utf-8")
    print(f"\n{len(entries) - failed} fetched, {failed} failed. Recorded in {path.relative_to(REPO)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
