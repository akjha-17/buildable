"""Packs built from the admin view and published before 18 Oct stayed `draft`; publishing now makes them `published`.

    python -m onboarding.promote            every such pack in Cloud Storage
    python -m onboarding.promote johor      one pack

A pack qualifies when its build reached stage 13: version 1 or more, and the approver recorded. Its region.yaml
becomes `status: published` with `published_on`/`published_by` (from `approved_on`/`approved_by`), and the build
records that said "stays draft" say "published as version N". Idempotent: a published pack is left alone.
"""

import argparse
import json
import re
import sys

import yaml

from app import pack_store


def promote(name: str) -> str:
    text = pack_store.read_text(name, "region.yaml")
    config = yaml.safe_load(text) or {}
    if config.get("status") == "published":
        return f"{name}: already published"
    if config.get("origin") != "admin_view" or int(config.get("version") or 0) < 1 or not config.get("approved_by"):
        return f"{name}: not published by a build yet (version {config.get('version')}), left as it is"
    by, on, version = config["approved_by"], config.get("approved_on"), int(config["version"])
    text = re.sub(r"(?m)^status:.*$", "status: published", text)
    text = re.sub(r"(?m)^(approved|published)_(on|by):.*\n?", "", text).rstrip()
    text += f"\npublished_on: '{on}'\npublished_by: {by}\n"
    pack_store.write_text(name, "region.yaml", text)

    standing = f"published as version {version}"
    report = pack_store.read_text(name, "build_report.json", missing_ok=True)
    if report:
        data = json.loads(report)
        if isinstance(data.get("published"), dict):
            data["published"]["standing"] = standing
            pack_store.write_text(name, "build_report.json", json.dumps(data, ensure_ascii=False, indent=1, default=str))
    _records(name, version, standing)
    return f"{name}: published as version {version} (approved by {by})"


def _records(name: str, version: int, standing: str) -> None:
    """The build that published it: its stage 13 record and event say what the pack is now."""
    from app.store import run_store

    store = run_store()
    for run in store.list_runs(name):
        stages = {s.key: s for s in store.list_stages(run.id)}
        s13 = stages.get("s13")
        if not s13 or s13.status != "done" or (s13.facts or {}).get("version") != version:
            continue
        old = s13.facts.get("standing", "")
        result = (s13.result or "").replace(f"the pack {old}", f"the pack {standing}")
        store.put_stage(run.id, s13.model_copy(update={"result": result, "facts": {**s13.facts, "standing": standing}}))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m onboarding.promote", description=__doc__.split("\n\n")[0])
    parser.add_argument("regions", nargs="*")
    args = parser.parse_args(argv)
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    names = args.regions or pack_store.remote_regions()
    for name in names:
        print(promote(name))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
