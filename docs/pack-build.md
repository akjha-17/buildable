# Building the pack's data: OpenStreetMap without timeouts, Earth Engine within quota

> How onboarding stages 2, 4, 6, 8, 9 and 10 get their data reliably and cheaply,
> so the whole pack is built at build time and a run makes **zero** Earth Engine
> and **zero** OpenStreetMap calls. Decisions D22, D23 and D27 in
> [decisions.md](decisions.md). Stage list: [onboarding.md](onboarding.md) §4.
> **Written:** 2026-10-07. Replaces the "Overpass tile by tile" and "one batched
> Earth Engine job per parcel" plans of 1 Oct.

---

## 1. The four worries, and the answer to each

| Worry | Answer | Where |
|---|---|---|
| OpenStreetMap times out on a whole state | No Overpass in any stage. One downloaded extract (Geofabrik, updated daily), clipped and filtered on our own machine with `osmium`. Minutes, not hours; no rate limits; one data date for every OSM-derived file | §2 |
| Earth Engine runs out on a noncommercial account | Earth Engine computes about six **region surfaces** in batch, not values per parcel. Each export is measured on a pilot area first, must fit a budget the recipe sets, and is cached by content hash so a re-run costs nothing | §3 |
| Runs still depend on Earth Engine | They don't. Parcel facts are joined to the surfaces locally, in code, at build time. At run time only the quick look for a pin outside every pack touches Earth Engine, and it is rate-limited and cached (D27) | §3.6 |
| The map and the dossier could disagree | Map layers and parcel facts are cut from the same exported surfaces, so a hex and a parcel on top of it can't tell different stories | §3.5 |

```mermaid
flowchart LR
  subgraph OSM["OpenStreetMap · no Overpass"]
    GF["Geofabrik extract<br/>western-zone-latest.osm.pbf"] --> CLIP["osmium extract<br/>clip to boundary"]
    CLIP --> FILT["osmium tags-filter + export<br/>industrial · substations · protected areas · districts"]
  end
  subgraph EE["Earth Engine · batch, measured, cached"]
    PILOT["Pilot on one district<br/>read EECU used"] --> GUARD{"Projected cost<br/>within budget?"}
    GUARD -->|"yes"| EXP["~6 exports to Cloud Storage<br/>water · floods · heat · land cover · WDPA · plants"]
    GUARD -->|"no"| STOP["Stop: awaiting_budget_approval"]
  end
  FILT --> PARCELS["Stage 8 parcels.geojson"]
  FILT --> PA["Stage 4 protected areas<br/>Stage 6 substations"]
  EXP --> CACHE[("gs://…/cache/ee/<br/>keyed by content hash")]
  CACHE --> JOIN["Stage 9b local joins · code<br/>shapely · rasterio"]
  PARCELS --> JOIN
  PA --> JOIN
  JOIN --> FACTS["parcel_facts.json"]
  CACHE --> LAYERS["Stage 10 layers/*.json (H3)"]
```

---

## 2. OpenStreetMap: one extract, filtered locally (D22)

### 2.1 Why not Overpass

Overpass is a shared public service. A statewide `landuse=industrial` query with
geometry is large; public instances cut it off with timeouts and rate limits, and
we have already seen a mirror serve older data than the main server. Tiling the
state into many small queries makes it slower, leaves polygons cut at tile edges,
and gives tiles from different moments if the data changes during the fetch. None
of that is reproducible.

An extract is a file. It has one timestamp, a hash, and it reads the same way
every time.

### 2.2 What we download

| | Value |
|---|---|
| File | `https://download.geofabrik.de/asia/india-latest.osm.pbf` (changed 11 Oct, D32; was the western zone) |
| Size | 1.71 GB (9 Oct 2026 snapshot); about 6 minutes to download. The western zone alone is ~220 MB |
| Freshness | Rebuilt daily; on 7 Oct it held data up to 2026-10-06T20:21Z |
| Coverage check | Two checks. The outline must assemble: every border line of the region's relation is in the file. **Measured 11 Oct:** the western-zone extract lacks 1 of Maharashtra's 1,007 border lines (way 1217684881), which is why the recipe uses the all-India file; the stage's error names the missing lines. Then the outline must lie inside the extract's own `.poly` outline (India: 100%) |
| Licence | ODbL. Derived files stay ODbL; credit "© OpenStreetMap contributors" |
| Where it lives | `gs://<PROJECT>-region-packs/<region>/raw/osm/<snapshot-date>.osm.pbf`, reused by every stage of the run. `--refresh-osm` takes a new one |

The snapshot's date and hash go into `region.yaml` → `provenance.osm_snapshot`
and into the build report the app shows (§4).

### 2.3 The commands (adapter `osm_extract`)

**As built (11 Oct, D32):** the adapter uses pyosmium (`pip install osmium`), the
Python binding of the same library, so it runs on Windows and in the image with
no `apt-get`. The steps keep the shape below, with one difference: there is no
clip to the region. The big file is streamed past a tag filter into one small
file per stage (`extract_admin` → `admin.osm.pbf`, 908 relations, 10 MB, about
100 s), polygons are assembled from the small file (about 15 s), and code keeps
what lies inside the outline. The commands, for reference:

```bash
# 1. clip the zone to the region (keep whole multipolygons that cross the border)
osmium extract -p boundary.geojson -s smart western-zone.osm.pbf -o region.osm.pbf

# 2. one filtered file per stage (referenced nodes and ways are kept automatically)
osmium tags-filter region.osm.pbf wr/landuse=industrial -o industrial.osm.pbf
osmium tags-filter region.osm.pbf nwr/power=substation -o substations.osm.pbf
osmium tags-filter region.osm.pbf wr/boundary=protected_area wr/boundary=national_park \
  wr/leisure=nature_reserve -o protected.osm.pbf
osmium tags-filter region.osm.pbf r/boundary=administrative -o admin.osm.pbf

# 3. to GeoJSON lines with OSM ids kept (w123 / r456), read by Python
osmium export industrial.osm.pbf -f geojsonseq --add-unique-id=type_id -o industrial.geojsonseq
```

The boundary itself (stage 2) comes from the same file: the state's
`admin_level=4` relation, exported and validated (one polygon, contains the
camera point). Districts are `admin_level=5`.

### 2.4 What each stage takes from it

| Stage | Input | Rule (code, deterministic) |
|---|---|---|
| 2 Boundary | `admin.osm.pbf` | The relation named in the recipe |
| 4 Protected areas | `protected.osm.pbf` | Same tag rule as today's `scripts/build_protected_areas.py`: national park, IUCN class 1/2/4, or a named sanctuary, national park or tiger reserve; zoos, catchments, corridors, reserved forests and unnamed shapes ignored |
| 5 Zones | `protected.osm.pbf` | The shapes the stage-4 tag rule classes as eco-sensitive zones (the name or title says ESZ or eco-sensitive), used as mapped: not checked against gazette notices (hackathon, D37) |
| 6 Grid | `substations.osm.pbf` | `voltage` tag contains ≥ 220000; points for nodes, centroids for areas; approximate locations marked |
| 8 Parcels | `industrial.osm.pbf`, districts | Merge touching polygons; drop below the recipe's floor; drop any overlapping a `precedents.csv` project; attach district and estate name; stable id |

**Parity test.** The Overpass-built `protected_areas.geojson` (88 features,
21 Sep) is the reference: the extract-built file must contain every one of those
OSM ids still present in OpenStreetMap, and the test prints additions and
removals. After that, Overpass is used only for small interactive checks while
developing, never in a stage.

**Considered and not used:** BigQuery's public OpenStreetMap dataset (inside
Google Cloud, but we could not confirm how current it is: **UNVERIFIED**).

---

## 3. Earth Engine: surfaces, not per-parcel values (D23)

### 3.1 The limits we design against (checked 7 Oct 2026)

| Limit | Value | What it means for us |
|---|---|---|
| Monthly compute, noncommercial | Community 150 EECU-hours; Contributor 1,000 (needs a billing account, not charged); Partner 100,000 | We're registered Contributor (runbook). A budget is a share of 1,000 a month |
| Over the monthly quota | "Restricted mode": requests still run, more slowly | A build can finish late; runs don't care (they make no calls) |
| Batch tasks at once | About 2 running per project; the rest queue (up to 3,000 ready) | The stage runner submits all exports and waits; no point running more in parallel |
| Interactive requests | 40 concurrent per project; each must finish within 5 minutes | Never use `getInfo()` for state-scale work |
| Cost vs time | Google's own example: a 4-minute export used 34.47 EECU-hours | Wall-clock time says nothing about cost. Measure EECU, not minutes |

EECU = Earth Engine compute unit. Quota is per Cloud project, so the build and
the app's quick look draw from the same pool; the quick look is therefore capped
(§3.6).

### 3.2 The idea

The expensive part of Earth Engine is reading pixels: area × resolution × time
steps. The number of parcels doesn't need to enter into it. So Earth Engine
computes each dataset **once, over the region, at the dataset's own
resolution**, and exports the result to Cloud Storage. Code then reads those few
files and computes every parcel's facts locally. Ten thousand parcels or ten,
Earth Engine does the same work.

The one exception is 10 m land cover, which is too big to export for a whole
state. That export is limited to the parcels' own footprints (§3.3, E4), and the
total parcel area is small.

### 3.3 The exports (stage 9a)

| Id | Dataset | What is exported | Resolution | Area | Feeds |
|---|---|---|---|---|---|
| E1 | `WRI/Aqueduct_Water_Risk/V4` baseline and future | Table: basin id and the raw stress columns (`bws_raw`, `bau30_ws_x_r`, `bau50_ws_x_r`, `pes50_ws_x_r`, `opt50_ws_x_r`) | Basins (vector) | Boundary | Water today and 2050 |
| E2 | `GLOBAL_FLOOD_DB/MODIS_EVENTS/V1` + JRC permanent water | Image: number of events each pixel flooded, permanent water masked | 250 m | Boundary | Flood rule, Floods layer |
| E3 | `NASA/GDDP-CMIP6` `tasmax` | Image, one band per period × threshold × metric: days above and degree-days above each threshold in `assumptions.yaml`, for 1995–2014 (historical) and 2045–2055 (ssp370); median, min and max across the chosen models | ~25 km (native) | Boundary + 30 km | Heat measure, Heat layer |
| E4 | `ESA/WorldCover/v200` | Table, one row per parcel: nearest mangrove pixel in metres (capped at 2.5 km), tree-cover share, built-up share | 10 m | Parcels + 50 m only | Mangrove rule, tree-cover flag |
| E5 | `WCMC/WDPA/current/polygons` and `points` | Table: real statuses (`Designated`, `Established`, `Inscribed`) | Vector | Boundary + flag distance | International designations; "nearby, boundary unknown" flags |
| E6 | `WRI/GPPD/power_plants` | Table: plants with fuel and MW | Points | Boundary + 50 km | Shown-not-scored facts |

E4 needs the parcels inside Earth Engine. Preferred: upload `parcels.geojson` as a
table asset in one ingestion task. If the asset root still fails (open question
#3), send the parcels inline in chunks of a few hundred simplified polygons, one
export per chunk, run one after another. Same cost either way.

Sketch of E3, the heaviest (check names against the catalogue):

```python
def heat_surface(region, period, thresholds_c, models):
    scen, start, end = PERIODS[period]            # ("historical", "1995-01-01", "2015-01-01") etc.
    n_years = (int(end[:4]) - int(start[:4]))
    def per_model(m):
        daily = (ee.ImageCollection("NASA/GDDP-CMIP6")
                   .filter(ee.Filter.eq("scenario", scen)).filter(ee.Filter.eq("model", m))
                   .filterDate(start, end).filterBounds(region).select("tasmax")
                   .map(lambda img: img.subtract(273.15)))
        bands = []
        for t in thresholds_c:
            tag = str(t).replace(".", "p")              # 29.4 -> "29p4": no dots in band names
            bands.append(daily.map(lambda d: d.gt(t)).sum().divide(n_years).rename(f"days_gt_{tag}"))
            bands.append(daily.map(lambda d: d.subtract(t).max(0)).sum().divide(n_years).rename(f"dd_gt_{tag}"))
        return ee.Image.cat(bands)
    stack = ee.ImageCollection([per_model(m) for m in models])
    return ee.Image.cat(stack.median(), stack.min(), stack.max())   # rename bands *_med, *_min, *_max

task = ee.batch.Export.image.toCloudStorage(
    image=heat_surface(region, "y2050", [27, 29.4, 32], MODELS).clip(region),
    description=f"heat-y2050-{key[:8]}", bucket=BUCKET, fileNamePrefix=f"{region_name}/cache/ee/{key}",
    region=region, scale=27_830, maxPixels=1e9, fileFormat="GeoTIFF",
    formatOptions={"cloudOptimized": True})
task.start()
```

### 3.4 Measure, then spend: the budget guard

Every export goes through the same three steps in `onboarding/adapters/ee_export.py`:

1. **Cache check.** The key is a hash of: dataset id and version, the region
   boundary's hash, the parameters (thresholds, models, periods, scale), and the
   code version of the export function. If `gs://…/cache/ee/<key>.*` exists, use
   it. Re-running onboarding after new documents or a parcel refresh costs 0 EECU
   for E1–E3, E5 and E6.
2. **Pilot.** Run the same export over a pilot area set in the recipe (one
   district, e.g. Raigad). Read the EECU it used from the task (the Tasks page
   shows it; the operation's metadata carries it as `batchEecuUsageSeconds`:
   check the field name). Scale by area (by parcel area for E4) to a projection.
3. **Guard.** If the projection fits the recipe's `ee_budget_eecu_hours`, start
   the full export. If not, the stage stops with status
   `awaiting_budget_approval` and a message ("E3 heat projects 41 EECU-h against
   a 20 budget: use 3 models instead of 5, or approve"). A person decides.

Budget caps for Maharashtra (caps, not estimates: fill in the measured column
from the pilot and keep it in the build report):

| Export | Cap (EECU-h) | Measured pilot | Projected | Actual |
|---|---|---|---|---|
| E1 water | 1 | *fill in* | | |
| E2 floods | 5 | | | |
| E3 heat | 20 | | | |
| E4 land cover | 10 | | | |
| E5 WDPA | 1 | | | |
| E6 power plants | 0.5 | | | |
| **Total** | **~40** | | | |

40 EECU-hours is 4% of the Contributor tier's monthly 1,000 (27% of the
Community tier's 150). A full rebuild of Maharashtra could run every week and
stay well inside quota; a cached re-run costs nearly nothing.

**Watching it.** The stage runner adds each task's EECU to
`onboarding_runs/{runId}.ee_eecu_hours`, with a line per export. Tag requests
with a workload tag per export (`ee.data.setWorkloadTag`; check the call) so the
Cloud Monitoring metric for completed EECU-seconds splits by export. A budget
alert on the project's billing account catches anything else.

**If Earth Engine is unavailable.** Runs are unaffected. For the build, most
inputs have a direct download (Aqueduct 4.0 from WRI, WorldCover tiles from ESA,
GPPD from WRI, NEX-GDDP-CMIP6 from its public bucket); an adapter per dataset can
be added if ever needed. Not built now.

### 3.5 Local joins (stage 9b) and layers (stage 10)

All code, no network. `onboarding/stages/s09_parcel_facts.py`:

| Fact | How | Raw value stored |
|---|---|---|
| Water today, 2050 | Basin containing the parcel centroid (E1); if the parcel crosses basins, the higher value and `crosses_basins: true` | `bws_raw`, `bau50_ws_x_r`, `pes50_ws_x_r`, basin id |
| Floods | Max of E2 over pixels touching the parcel; share of the parcel ever flooded | `flood_events_max`, `flooded_share` |
| Heat | E3 at the centroid's cell, every band | `days_gt_<t>_<period>_{med,min,max}`, `dd_gt_…` |
| Mangroves, tree cover | E4 row | `nearest_mangrove_m` (null = more than 2.5 km), `tree_share` |
| Protected areas | Shapely over OSM areas + E5 polygons; distances in the region's metric CRS (`crs_m` in `region.yaml`) | `pa_overlap` (name, source, share), `pa_nearest_km`, `wdpa_points_within_km` |
| Eco-sensitive zones | Shapely over `esz/*.geojson`: OpenStreetMap shapes, as mapped (D37) | `esz_inside` (name, notice id), `near_pa_without_esz_km` |
| Grid | Distances to `substations.csv`; planned ones within 10 km with their target year | `ehv_nearest_km`, `ehv_within_10km`, `planned_ehv: [{id, km, year, approx}]` |
| Shown, not scored | Cable landings, coast, E6 plants within 50 km by fuel | `cable_landing_km`, `generation_mw_50km` |

Every fact carries a provenance pointer `{export: E3, key, dataset_version}` or
`{file: substations.csv, osm_snapshot}`, so the dossier can say where each number
came from. No thresholds are applied here (D2).

Stage 10 builds the H3 layers from the **same** E1–E3 files and the same
protected-area, zone and mangrove inputs. The "Ruled out" layer uses the region's
default thresholds from `rules.yaml` and says so in its legend.

### 3.5b As built (15 Oct)

Stage 9a asks Earth Engine **interactive** questions, a batch of 200 parcels per
request and four requests at a time, instead of the batch exports and pilot
budget guard described above. For Maharashtra that is 23 requests: water basins
(2), floods (7), land cover (7) and WDPA overlaps (7), about 340 s of Earth Engine
time and under 2 minutes on the clock. Every answer is cached by what was asked
(`.build/<region>/cache/ee/`), so a rerun with the same parcels costs nothing.
Interactive requests report time, not compute units, so the EECU budget in §3.4
is not measured yet; the Build screen shows requests, cache hits and seconds per
dataset (D38).

**Heat, built 17 Oct.** Stage 9a asks one more question per climate model and
period: days and degree-days a year above 27, 29.4 and 32 °C, as the region's
0.25° cells returned as arrays (`sampleRectangle`), not an export. Six models x
(modelled 1995-2014, 2045-2055 under ssp245 and ssp585) = 18 requests, 20-60 s
each, cached; the result is `heat_grid.json`, which stage 9b samples for every
parcel and stage 10 for every hexagon. Earth Engine has no ssp370 (D46).

**Map layers, built 17 Oct (stage 10).** 8,828 hexagons of H3 resolution 6 over
Maharashtra. Water and heat are read locally from the same basins and heat grid
as the parcels; floods and the "ruled out" share come from 23 Earth Engine
requests of 400 cells (about 440 s, cached) at 100 m pixels: map grade. Grid is
the substations plus each cell's distance to the nearest. The opening view's JAPAC
layer is `python -m onboarding.global_layers`: Aqueduct today and 2050 on a 0.25°
grid, binned into 2,947 hexagons of resolution 3.

### 3.6 Earth Engine at run time (D27)

- **Inside a published pack: none.** Not for the funnel, not for agents, not for
  the dossier. The 1 Oct "verify live" button on the dossier is dropped: it
  compared a point query with a parcel-polygon fact, spent quota and added no
  information.
- **Outside every pack: the quick look only** (D5). One request per pin, Google
  sign-in required, at most 20 per user per day and a project-wide daily cap
  (both in config), cached per H3 cell (resolution 7) in Firestore
  `quicklook_cache/{h3}` for 30 days. Over the cap: "Quick look is resting for
  today; request the region instead."

---

## 4. What the app shows about this

The build's numbers are part of the product, not hidden in a log: stage 12 writes
`regions/<r>/build_report.json` (OSM snapshot date, dataset versions, EECU per
export, parcel counts, agent statistics, checkpoints), and the app's "How this
region was built" drawer reads it (D24, [screens.md](screens.md) §1). A judge who
asks "how fresh is this?" or "what did that cost?" gets the answer on screen.

---

## 5. Prompts for the coding agent

Run them in this order, one per session, plan mode first.

**P1 · OSM extract adapter and stages 2, 4, 6, 8**
> Read docs/pack-build.md §2 and docs/onboarding.md §4. Add `osmium-tool` to the
> Dockerfile. Implement onboarding/adapters/osm_extract.py: download the extract
> named in recipe.yaml to the run's Cloud Storage folder (or a local cache dir
> when run locally), record its URL, sha256 and replication timestamp, check that
> boundary.geojson lies inside the zone's .poly (fall back to the URL in
> `fallback_url`), clip with `osmium extract -s smart`, and expose a function per
> filter (industrial, substations, protected, admin) returning GeoJSON features
> with OSM ids. Port scripts/build_protected_areas.py's tag rule unchanged into
> stage 4 and add the parity test against the current protected_areas.geojson.
> Rewrite onboarding/stages/s08_parcels.py to read from the adapter. No Overpass
> in any stage. Tests with a small .osm.pbf fixture.

**P2 · Earth Engine exports with pilot, guard and cache**
> Read docs/pack-build.md §3.1–§3.4. Implement onboarding/adapters/ee_export.py:
> `run_export(spec, pilot_region, budget)` with the content-hash cache in Cloud
> Storage, the pilot run, EECU read from the finished task, area-scaled
> projection, and the guard that raises AwaitingBudgetApproval with a readable
> message. Then implement E1–E6 as specs in onboarding/stages/s09a_surfaces.py.
> Record EECU per export in Firestore onboarding_runs/{runId}. Never call
> getInfo() on state-scale data. Check every dataset's band and column names in
> the catalogue and write them into the spec, not into code paths.

**P3 · Local joins and layers**
> Read docs/pack-build.md §3.5 and docs/architecture.md §8.1. Implement
> onboarding/stages/s09b_parcel_facts.py with shapely, pyproj and rasterio
> (all_touched for floods), writing parcel_facts.json with a provenance pointer per
> fact and no thresholds. Update s10_layers.py to read the same exported files.
> Add a test that a parcel's facts equal the layer value of the hex at its
> centroid for water and heat.
</content>
</invoke>
