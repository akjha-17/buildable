"""The rules inside stages 4 to 9, on hand-made shapes: no snapshot, no Earth Engine."""

import pytest
from shapely.geometry import MultiPolygon, Point, box
from shapely.strtree import STRtree

from onboarding import geo
from onboarding.stages.s04_protected import classify
from onboarding.stages.s06_grid import voltages_kv
from onboarding.stages.s08_parcels import merge
from onboarding.stages.s09_facts import _basin_value, _overlaps_and_nearest

CRS = "EPSG:32643"  # UTM 43N, Maharashtra's metric grid
D = 0.001  # about 105 m of longitude, 111 m of latitude, near 19°N


def square(x0: float, y0: float, size: float = 5) -> box:
    """A square `size` steps of D on a side, south-west corner at (73 + x0*D, 19 + y0*D)."""
    return box(73 + x0 * D, 19 + y0 * D, 73 + (x0 + size) * D, 19 + (y0 + size) * D)


@pytest.mark.parametrize(
    "tag, expected",
    [
        ("400000;220000;33000", [400, 220, 33]),
        ("220000", [220]),
        ("220 kV", [220]),
        ("132000,33000", [132, 33]),
        ("", []),
        (None, []),
    ],
)
def test_voltages_are_read_in_kv(tag, expected):
    assert voltages_kv(tag) == expected


@pytest.mark.parametrize(
    "tags, expected",
    [
        ({"boundary": "national_park", "name": "Sanjay Gandhi National Park"}, "protected_area"),
        ({"boundary": "protected_area", "protect_class": "4", "name": "Tansa"}, "protected_area"),
        ({"leisure": "nature_reserve", "name": "Karnala Bird Sanctuary"}, "protected_area"),
        ({"boundary": "protected_area", "name": "Thane Creek Flamingo Sanctuary ESZ (Proposed)"}, "esz"),
        ({"boundary": "protected_area", "name": "Tadoba-Andhari Tiger Corridor"}, None),
        ({"boundary": "protected_area"}, None),  # unnamed shapes never count
        ({"leisure": "nature_reserve", "name": "City garden"}, None),
    ],
)
def test_tag_rule(tags, expected):
    assert classify(tags) == expected


def test_touching_plots_merge_and_slivers_drop():
    plots = [
        {"ref": "w1", "name": "Estate A", "url": "u1", "geometry": square(0, 0)},
        {"ref": "w2", "name": None, "url": "u2", "geometry": square(5, 0)},  # touches w1
        {"ref": "w3", "name": "Tiny", "url": "u3", "geometry": square(20, 20, size=1)},  # about 1 ha
    ]
    parcels, slivers = merge(plots, CRS, min_area_ha=5)
    assert slivers == 1
    assert len(parcels) == 1
    parcel = parcels[0]
    assert parcel["osm_ids"] == ["w1", "w2"]
    assert parcel["estate"] == "Estate A"
    assert 50 < parcel["area_ha"] < 65  # two squares of about 29 ha each


def test_one_shape_in_two_pieces_gives_two_parcels_with_different_ids():
    two_pieces = MultiPolygon([square(0, 0), square(30, 30)])
    parcels, _ = merge([{"ref": "r9", "name": None, "url": "u", "geometry": two_pieces}], CRS, min_area_ha=5)
    assert len(parcels) == 2
    assert parcels[0]["id"] != parcels[1]["id"]
    # And the ids are the same in the next build.
    again, _ = merge([{"ref": "r9", "name": None, "url": "u", "geometry": two_pieces}], CRS, min_area_ha=5)
    assert sorted(p["id"] for p in again) == sorted(p["id"] for p in parcels)


def test_no_data_basins_are_skipped():
    real = {"properties": {"basin": 454036, "value": 0.096, "label": "Low"}, "geometry": square(0, 0, 50)}
    no_data = {"properties": {"basin": -9999, "value": -9999, "label": "No Data"}, "geometry": square(0, 0, 50)}
    rows = [no_data, real]
    tree = STRtree([r["geometry"] for r in rows])
    assert _basin_value(square(10, 10, 1).centroid, tree, rows)["value"] == 0.096
    assert _basin_value(Point(80, 25), tree, rows) is None


def test_overlap_share_and_nearest_distance():
    parcel = geo.to_metres(square(0, 0, 10), CRS)
    park = {"properties": {"name": "Park", "category": "national park", "source": "OpenStreetMap"}, "geometry": square(5, 0, 10)}
    far = {"properties": {"name": "Far", "category": "wildlife sanctuary", "source": "OpenStreetMap"}, "geometry": square(100, 0, 5)}
    features = [park, far]
    metric = [geo.to_metres(f["geometry"], CRS) for f in features]
    result = _overlaps_and_nearest(parcel, features, metric, STRtree(metric))
    assert [x["name"] for x in result["inside"]] == ["Park"]
    assert result["inside"][0]["share"] == pytest.approx(0.5, abs=0.01)
    assert result["nearest"]["name"] == "Park" and result["nearest"]["km"] == 0
