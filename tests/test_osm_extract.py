"""The OpenStreetMap adapter, on a hand-written map of two squares.

"Northland" is a relation of two border lines that close a ring. "Cutland" lists
a border line the file does not contain, which is what an extract that cuts a
region's border looks like.
"""

from pathlib import Path

import pytest

from onboarding.adapters import osm_extract

OSM_XML = """<?xml version="1.0" encoding="UTF-8"?>
<osm version="0.6" generator="test">
  <node id="1" version="1" lat="0.0" lon="0.0"/>
  <node id="2" version="1" lat="0.0" lon="1.0"/>
  <node id="3" version="1" lat="1.0" lon="1.0"/>
  <node id="4" version="1" lat="1.0" lon="0.0"/>
  <node id="5" version="1" lat="5.0" lon="5.0"/>
  <node id="6" version="1" lat="5.0" lon="6.0"/>
  <way id="10" version="1"><nd ref="1"/><nd ref="2"/><nd ref="3"/></way>
  <way id="11" version="1"><nd ref="3"/><nd ref="4"/><nd ref="1"/></way>
  <way id="12" version="1"><nd ref="5"/><nd ref="6"/></way>
  <way id="13" version="1"><nd ref="1"/><nd ref="3"/><tag k="highway" v="track"/></way>
  <relation id="100" version="1">
    <member type="way" ref="10" role="outer"/>
    <member type="way" ref="11" role="outer"/>
    <tag k="type" v="boundary"/><tag k="boundary" v="administrative"/>
    <tag k="admin_level" v="4"/><tag k="name" v="Nordland"/><tag k="name:en" v="Northland"/>
  </relation>
  <relation id="200" version="1">
    <member type="way" ref="12" role="outer"/>
    <member type="way" ref="99" role="outer"/>
    <tag k="type" v="boundary"/><tag k="boundary" v="administrative"/>
    <tag k="admin_level" v="4"/><tag k="name" v="Cutland"/>
  </relation>
  <relation id="300" version="1">
    <member type="way" ref="10" role="outer"/>
    <member type="way" ref="11" role="outer"/>
    <tag k="type" v="boundary"/><tag k="boundary" v="administrative"/>
    <tag k="admin_level" v="8"/><tag k="name" v="A village"/>
  </relation>
</osm>
"""


@pytest.fixture
def admin_file(tmp_path: Path) -> Path:
    source = tmp_path / "map.osm"
    source.write_text(OSM_XML, encoding="utf-8")
    out = tmp_path / "admin.osm.pbf"
    assert osm_extract.extract_admin(source, out, {4}) == 2  # level 8 is left behind
    return out


def test_boundary_relation_becomes_one_polygon(admin_file: Path):
    areas = list(osm_extract.admin_areas(admin_file, {4}))

    assert [a.osm_id for a in areas] == [100]  # Cutland has no closed ring, so it is absent
    northland = areas[0]
    assert northland.label == "Northland" and northland.name == "Nordland"
    assert northland.source_url == "https://www.openstreetmap.org/relation/100"
    assert northland.geometry.is_valid
    assert northland.geometry.area == pytest.approx(1.0)


def test_missing_border_lines_are_named(admin_file: Path):
    assert osm_extract.missing_member_ways(admin_file, 100) == (2, [])
    assert osm_extract.missing_member_ways(admin_file, 200) == (2, [99])
    assert osm_extract.missing_member_ways(admin_file, 999) is None


def test_parse_poly_outline():
    text = "zone\n1\n   0.0   0.0\n   4.0   0.0\n   4.0   4.0\n   0.0   4.0\nEND\n!2\n   1.0 1.0\n   2.0 1.0\n   2.0 2.0\n   1.0 2.0\nEND\nEND\n"
    outline = osm_extract.parse_poly(text)
    assert outline.area == pytest.approx(15.0)  # a 4 x 4 square with a 1 x 1 hole


def test_zone_outline_url():
    url = "https://download.geofabrik.de/asia/india-latest.osm.pbf"
    assert osm_extract.zone_outline_url(url) == "https://download.geofabrik.de/asia/india.poly"
    assert osm_extract.zone_outline_url("https://example.org/custom.osm.pbf") is None
