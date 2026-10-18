"""The plan: every stage of a region build, in order (docs/onboarding.md section 4).

The same list for every region; the recipe decides which sources each stage
reads. A stage with no `run` is in the plan but not built yet, and a build says
so instead of pretending.
"""

from onboarding.stages import (
    cp_pack, cp_recipe, s00_define, s01_scout, s02_boundary, s03_coverage, s04_protected, s06_grid, s07_documents,
    s08_parcels, s09_facts, s10_layers, s11_rules, s12_validate, s13_publish,
)
from onboarding.stages.base import Stage

STAGES: list[Stage] = [
    Stage(
        "s00", "0", "Define", "person",
        "A person names the region: country, languages, a rough bounding box and where the map opens. "
        "Code checks the file is complete.",
        run=s00_define.run,
    ),
    Stage(
        "s01", "1", "Scout", "agent",
        "An agent finds which sources exist in this jurisdiction (boundaries, grid plans, regulators, "
        "policies, water authorities) and drafts the recipe. Every source it proposes is one it fetched.",
        run=s01_scout.run,
        fingerprint=s01_scout.fingerprint,
    ),
    Stage(
        "cpA", "A", "Approve the recipe", "person",
        "Checkpoint. A person reads the recipe and signs it off before anything is downloaded or built. "
        "The job stops here until they do.",
        run=cp_recipe.run,
    ),
    Stage(
        "s02", "2", "Boundary and map snapshot", "code",
        "Takes one snapshot of OpenStreetMap, which every later stage reads, and cuts the region's "
        "outline and districts out of it.",
        run=s02_boundary.run,
        fingerprint=s02_boundary.fingerprint,
        forced_by=("refresh_osm",),
    ),
    Stage(
        "s03", "3", "Global coverage", "code",
        "Checks that the global datasets (water stress, floods, heat, land cover) return values "
        "everywhere inside the outline, and records their versions.",
        run=s03_coverage.run,
        fingerprint=s03_coverage.fingerprint,
    ),
    Stage(
        "s04", "4", "Protected areas", "code",
        "National parks and sanctuaries from the snapshot, plus international designations, each with "
        "its source. A site inside one is ruled out.",
        run=s04_protected.run,
        fingerprint=s04_protected.fingerprint,
    ),
    Stage(
        "s05", "5", "Eco-sensitive zones", "code",
        "Eco-sensitive zone shapes from the snapshot, used as mapped: not checked against the "
        "gazette notices. A site inside one is ruled out at screening.",
        run=s04_protected.run_zones,
        fingerprint=s04_protected.zones_fingerprint,
    ),
    Stage(
        "s06", "6", "Grid", "code",
        "Existing 220 and 400 kV substations from the snapshot, and planned ones from the "
        "transmission plan (not read yet).",
        run=s06_grid.run,
        fingerprint=s06_grid.fingerprint,
    ),
    Stage(
        "s07", "7", "Documents", "agent",
        "An agent collects policy, water and community documents, district by district and language "
        "by language. Nothing it finds is used until a person approves it.",
        run=s07_documents.run,
        fingerprint=s07_documents.fingerprint,
    ),
    Stage(
        "s08", "8", "Parcels", "code",
        "Every industrial parcel in the region from the snapshot: touching plots merged, slivers "
        "dropped, named company projects removed.",
        run=s08_parcels.run,
        fingerprint=s08_parcels.fingerprint,
    ),
    Stage(
        "s09a", "9a", "Parcel facts: Earth Engine", "code",
        "Earth Engine answers, a batch of parcels at a time, what only it holds: water-stress basins, "
        "flood history, mangroves and tree cover, recorded forest land; and heat from six CMIP6 climate "
        "models, today and in 2050. Answers are cached.",
        run=s09_facts.run_surfaces,
        fingerprint=s09_facts.surfaces_fingerprint,
    ),
    Stage(
        "s09b", "9b", "Parcel facts: joins", "code",
        "Code joins each parcel to everything else: protected areas, zones, substations and water "
        "basins, with distances in metres. No thresholds are applied here.",
        run=s09_facts.run_joins,
        fingerprint=s09_facts.joins_fingerprint,
    ),
    Stage(
        "s10", "10", "Map layers", "code",
        "Hexagon layers for the map (ruled out, water, heat, floods, grid), cut from the same data as the "
        "parcel facts. One layer at a time on the map; none is a combined score.",
        run=s10_layers.run,
        fingerprint=s10_layers.fingerprint,
    ),
    Stage(
        "s11", "11", "Rules", "person",
        "A person writes the hard rules and the water-use assumptions, each citing its legal or "
        "technical source. Code checks every rule cites one; a new region starts from a template.",
        run=s11_rules.run,
        fingerprint=s11_rules.fingerprint,
    ),
    Stage(
        "s12", "12", "Validate", "code",
        "Every blocking check, the known-answer tests, the review checklist and the build report "
        "the app shows.",
        run=s12_validate.run,
    ),
    Stage(
        "cpB", "B", "Review the pack", "person",
        "Checkpoint. A person reviews the draft pack against the checklist. Publishing refuses "
        "without it. Here the person also approves the documents that may enter search.",
        run=cp_pack.run,
    ),
    Stage(
        "s13", "13", "Publish", "code",
        "Approved documents go to the search indexes, the pack is marked published and its version "
        "goes up by one (a pack built from the admin view stays a draft, labelled with who approved it).",
        run=s13_publish.run,
        fingerprint=s13_publish.fingerprint,
    ),
]

BY_KEY = {stage.key: stage for stage in STAGES}


def find(name: str, stages: list[Stage] = STAGES) -> Stage:
    """A stage by key ("s02", "cpA") or by its number as printed in the docs ("2", "A", "9a")."""
    for stage in stages:
        if name.lower() in (stage.key.lower(), stage.number.lower()):
            return stage
    raise KeyError(f"No stage '{name}'. Stages: {', '.join(s.number for s in stages)}")
