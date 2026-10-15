"""Sign-offs by people, kept in regions/<name>/approvals.yaml.

An approval records who, when and the hash of the file as it was approved. If
the file changes afterwards the hashes differ and the approval no longer counts,
so nobody can approve one recipe and run another.
"""

import hashlib
from pathlib import Path

import yaml

from app.models import Approval, now

# What can be approved, and the file each one signs.
APPROVABLE = {"recipe": "recipe.yaml"}

HEADER = "# Sign-offs by people. Written by `python -m onboarding.approve`; do not edit by hand.\n"


def text_sha256(path: Path) -> str:
    # Line endings are normalised so a Windows and a Linux checkout hash the same.
    text = path.read_text(encoding="utf-8").replace("\r\n", "\n")
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def approval_for(pack_dir: Path, what: str) -> Approval | None:
    """The approval for a file, or None when there is none or the file changed since."""
    entry = _load(pack_dir).get(what)
    if not entry:
        return None
    approval = Approval.model_validate(entry)
    target = pack_dir / APPROVABLE[what]
    if not target.exists() or text_sha256(target) != approval.sha256:
        return None
    return approval


def approve(pack_dir: Path, what: str, by: str) -> Approval:
    by = " ".join(by.split())
    if not by:
        raise ValueError("An approval needs the approver's name")
    target = pack_dir / APPROVABLE[what]
    if not target.exists():
        raise FileNotFoundError(f"{target} does not exist, so there is nothing to approve")
    approval = Approval(by=by, on=now().replace(microsecond=0), sha256=text_sha256(target))
    approvals = _load(pack_dir)
    approvals[what] = approval.model_dump(mode="json")
    path = pack_dir / "approvals.yaml"
    path.write_text(HEADER + yaml.safe_dump(approvals, sort_keys=True), encoding="utf-8")
    return approval


def _load(pack_dir: Path) -> dict:
    path = pack_dir / "approvals.yaml"
    return (yaml.safe_load(path.read_text(encoding="utf-8")) or {}) if path.exists() else {}
