"""OpenStreetMap from one downloaded extract, read locally (D22).

An extract is a file: one data date, one hash, the same answer every time it is
read. No stage calls Overpass. The file is read with pyosmium, the Python
binding of the library behind the `osmium` command, so the same code runs on a
Windows laptop and in the Linux image.

Data (c) OpenStreetMap contributors, ODbL.
"""

import hashlib
import json
import os
from collections.abc import Callable, Iterator
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

SNAPSHOT_META = "snapshot.json"


@dataclass(frozen=True)
class Snapshot:
    file: str  # file name inside the osm folder
    url: str  # what the recipe asked for
    resolved_url: str  # the dated file the server sent
    sha256: str
    bytes: int
    data_until: str | None  # the newest edit in the file, from its header
    downloaded_at: str


@dataclass(frozen=True)
class AdminArea:
    osm_id: int  # relation id
    name: str | None
    name_en: str | None
    admin_level: int
    geometry: Any  # shapely polygon or multipolygon, longitude/latitude

    @property
    def label(self) -> str:
        return self.name_en or self.name or f"relation {self.osm_id}"

    @property
    def source_url(self) -> str:
        return f"https://www.openstreetmap.org/relation/{self.osm_id}"


def use_os_certificates() -> None:
    """Trust the operating system's certificate store (needed behind TLS-inspecting networks)."""
    try:
        import truststore

        truststore.inject_into_ssl()
    except ImportError:
        pass


def _osm_path(path: Path) -> str:
    """The path as the OpenStreetMap library can open it.

    On Windows it can't open a path with non-ASCII characters (a user folder
    with an accent or a special space, say); the short 8.3 form of the folder
    has none.
    """
    text = str(path)
    if os.name != "nt" or text.isascii():
        return text
    import ctypes

    buffer = ctypes.create_unicode_buffer(32768)
    if ctypes.windll.kernel32.GetShortPathNameW(str(path.parent), buffer, len(buffer)):
        return str(Path(buffer.value) / path.name)
    return text


def load_snapshot(osm_dir: Path) -> Snapshot | None:
    """The snapshot already downloaded for this region, if its file is still there."""
    meta = osm_dir / SNAPSHOT_META
    if not meta.exists():
        return None
    snapshot = Snapshot(**json.loads(meta.read_text(encoding="utf-8")))
    return snapshot if (osm_dir / snapshot.file).exists() else None


def download_snapshot(
    url: str, osm_dir: Path, on_progress: Callable[[int, int], None] | None = None
) -> Snapshot:
    """Download the extract, hashing it as it arrives, and record what was fetched."""
    import httpx

    use_os_certificates()
    osm_dir.mkdir(parents=True, exist_ok=True)
    part = osm_dir / "download.part"
    digest = hashlib.sha256()
    done = 0
    timeout = httpx.Timeout(30, read=120)
    with httpx.stream("GET", url, follow_redirects=True, timeout=timeout) as response:
        response.raise_for_status()
        # Geofabrik redirects "-latest" to a dated file; the dated name is the snapshot.
        resolved_url = str(response.url)
        total = int(response.headers.get("content-length", 0))
        with part.open("wb") as f:
            for chunk in response.iter_bytes(1 << 20):
                f.write(chunk)
                digest.update(chunk)
                done += len(chunk)
                if on_progress:
                    on_progress(done, total)
    if total and done != total:
        raise OSError(f"Download ended early: {done} of {total} bytes")

    name = resolved_url.rsplit("/", 1)[-1]
    for old in osm_dir.glob("*.osm.pbf"):  # one snapshot per region at a time
        old.unlink()
    part.replace(osm_dir / name)
    snapshot = Snapshot(
        file=name,
        url=url,
        resolved_url=resolved_url,
        sha256=digest.hexdigest(),
        bytes=done,
        data_until=read_data_until(osm_dir / name),
        downloaded_at=datetime.now(timezone.utc).replace(microsecond=0).isoformat(),
    )
    (osm_dir / SNAPSHOT_META).write_text(json.dumps(asdict(snapshot), indent=2), encoding="utf-8")
    return snapshot


def read_data_until(path: Path) -> str | None:
    import osmium

    return osmium.FileProcessor(_osm_path(path)).header.get("osmosis_replication_timestamp") or None


def extract_admin(pbf: Path, out: Path, levels: set[int]) -> int:
    """Copy the boundary relations at these levels, and everything they are made of, to a small file.

    The big extract is only ever streamed past filters, which is fast and needs
    little memory whatever its size. Joining lines into polygons, which needs
    every point's position in memory, then happens on the small file.
    Returns the number of relations copied.
    """
    import osmium

    wanted = [("admin_level", str(level)) for level in levels]
    source = _osm_path(pbf)
    relations = osmium.FileProcessor(source, osmium.osm.RELATION).with_filter(osmium.filter.TagFilter(*wanted))
    count = 0
    # On close, the writer reads the source again to add the lines and points
    # the relations refer to.
    with osmium.BackReferenceWriter(_osm_path(out), ref_src=source, overwrite=True) as writer:
        for relation in relations:
            if relation.tags.get("boundary") == "administrative":
                writer.add(relation)
                count += 1
    return count


def missing_member_ways(path: Path, relation_id: int) -> tuple[int, list[int]] | None:
    """How many border lines a relation lists, and which of them the file lacks.

    None when the relation itself is not in the file.
    """
    import osmium

    source = _osm_path(path)
    members = None
    for relation in osmium.FileProcessor(source, osmium.osm.RELATION).with_filter(osmium.filter.IdFilter([relation_id])):
        members = [m.ref for m in relation.members if m.type == "w"]
    if members is None:
        return None
    ways = osmium.FileProcessor(source, osmium.osm.WAY).with_filter(osmium.filter.IdFilter(members))
    present = {way.id for way in ways}
    return len(members), [ref for ref in members if ref not in present]


def admin_areas(path: Path, levels: set[int]) -> Iterator[AdminArea]:
    """Administrative boundary relations at the given levels, assembled into polygons.

    A boundary in OpenStreetMap is a relation: a list of border lines that
    together close a ring. pyosmium joins them into one polygon. A relation
    whose ring does not close (a border line cut off by the extract) is not
    returned at all, so a caller must treat "not found" as a real failure.
    """
    import osmium
    from shapely.geometry import shape

    wanted = {str(level) for level in levels}
    processor = (
        osmium.FileProcessor(_osm_path(path))
        .with_areas(osmium.filter.TagFilter(*[("admin_level", level) for level in wanted]))
        .with_filter(osmium.filter.EntityFilter(osmium.osm.AREA))
        .with_filter(osmium.filter.TagFilter(("boundary", "administrative")))
        .with_filter(osmium.filter.GeoInterfaceFilter(tags=["name", "name:en", "admin_level"]))
    )
    for area in processor:
        feature = area.__geo_interface__
        tags = feature["properties"]
        if area.from_way() or tags.get("admin_level") not in wanted:
            continue
        yield AdminArea(
            osm_id=area.orig_id(),
            name=tags.get("name"),
            name_en=tags.get("name:en"),
            admin_level=int(tags["admin_level"]),
            geometry=shape(feature["geometry"]),
        )


@dataclass(frozen=True)
class OsmFeature:
    osm_type: str  # "node", "way" or "relation"
    osm_id: int
    tags: dict[str, str]
    geometry: Any  # shapely point or (multi)polygon, longitude/latitude

    @property
    def ref(self) -> str:
        """The short form used in pack files: n123, w123, r123."""
        return f"{self.osm_type[0]}{self.osm_id}"

    @property
    def source_url(self) -> str:
        return f"https://www.openstreetmap.org/{self.osm_type}/{self.osm_id}"


def tagged_extract(snapshot: Snapshot, osm_dir: Path, name: str, tags: list[tuple[str, str]], nodes: bool = False) -> Path:
    """A small file holding only the objects with any of these tags, made from the snapshot once.

    The copy reads the whole snapshot (about 100 s for India), so it is kept next
    to the snapshot and reused while the snapshot and the tags stay the same.
    """
    import osmium

    out = osm_dir / f"{name}.osm.pbf"
    meta = osm_dir / f"{name}.json"
    wanted = {"snapshot": snapshot.sha256, "tags": [list(t) for t in tags], "nodes": nodes}
    if out.exists() and meta.exists() and json.loads(meta.read_text(encoding="utf-8")) == wanted:
        return out

    source = _osm_path(osm_dir / snapshot.file)
    entities = osmium.osm.ALL if nodes else osmium.osm.WAY | osmium.osm.RELATION
    objects = osmium.FileProcessor(source, entities).with_filter(osmium.filter.TagFilter(*tags))
    with osmium.BackReferenceWriter(_osm_path(out), ref_src=source, overwrite=True) as writer:
        for obj in objects:
            writer.add(obj)
    meta.write_text(json.dumps(wanted), encoding="utf-8")
    return out


def tagged_features(path: Path, tags: list[tuple[str, str]], keep: list[str], points: bool = False) -> Iterator[OsmFeature]:
    """Areas (closed ways and multipolygons) with these tags, and with `points`, tagged nodes too.

    Open lines are skipped: none of the things we read (parks, substations,
    industrial land) is a line.
    """
    import osmium
    from shapely.geometry import shape

    processor = (
        osmium.FileProcessor(_osm_path(path))
        .with_areas(osmium.filter.TagFilter(*tags))
        .with_filter(osmium.filter.TagFilter(*tags))
        .with_filter(osmium.filter.GeoInterfaceFilter(tags=keep))
    )
    for obj in processor:
        if obj.is_area():
            osm_type, osm_id = ("way" if obj.from_way() else "relation"), obj.orig_id()
        elif points and obj.is_node():
            osm_type, osm_id = "node", obj.id
        else:
            continue
        feature = getattr(obj, "__geo_interface__", None)
        if feature is None:  # a broken ring: no geometry can be built
            continue
        geometry = shape(feature["geometry"])
        if not geometry.is_empty:
            yield OsmFeature(osm_type, osm_id, dict(feature["properties"]), geometry)


def zone_outline_url(extract_url: str) -> str | None:
    """Geofabrik publishes each extract's outline next to it as a .poly file."""
    suffix = "-latest.osm.pbf"
    return extract_url[: -len(suffix)] + ".poly" if extract_url.endswith(suffix) else None


def fetch_text(url: str) -> str:
    import httpx

    use_os_certificates()
    response = httpx.get(url, follow_redirects=True, timeout=30)
    response.raise_for_status()
    return response.text


def parse_poly(text: str) -> Any:
    """Read an Osmosis .poly outline into a shapely geometry.

    The format: a name line, then rings. Each ring is a name line (starting with
    "!" for a hole), "lon lat" lines and END; a final END closes the file.
    """
    from shapely.geometry import Polygon
    from shapely.ops import unary_union

    lines = [line.strip() for line in text.splitlines() if line.strip()]
    outers, holes = [], []
    index = 1  # skip the file's name line
    while index < len(lines) and lines[index] != "END":
        is_hole = lines[index].startswith("!")
        index += 1
        ring = []
        while lines[index] != "END":
            lon, lat = lines[index].split()[:2]
            ring.append((float(lon), float(lat)))
            index += 1
        index += 1
        (holes if is_hole else outers).append(Polygon(ring))
    outline = unary_union(outers)
    return outline.difference(unary_union(holes)) if holes else outline
