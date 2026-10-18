// deck.gl layers for the map, one builder per kind of data. Colours carry one meaning each:
// water and heat run pale to deep red (more stress), the grid runs teal (closer is better),
// and verdicts use the dossier's teal / amber / red, always beside a text label.

import { H3HexagonLayer } from "@deck.gl/geo-layers";
import { GeoJsonLayer, ScatterplotLayer, TextLayer } from "@deck.gl/layers";
import type { FeatureCollection, FunnelState, LayerData, ParcelProps, Verdict } from "./api";

type Row = (string | number | null)[];
/** An RGB or RGBA colour, 0-255: what deck.gl accessors take. */
export type Rgb = [number, number, number] | [number, number, number, number];

export const RGB = {
  ink: [26, 29, 27] as Rgb,
  teal: [14, 94, 82] as Rgb,
  amber: [176, 108, 16] as Rgb,
  red: [160, 44, 28] as Rgb,
  ai: [58, 79, 160] as Rgb,
  grey: [150, 146, 136] as Rgb,
  paper: [244, 242, 236] as Rgb,
  white: [255, 255, 255] as Rgb,
};

/** Marks at ground level stay visible in front of the 3D columns. */
const ON_TOP = { depthCompare: "always", depthWriteEnabled: false } as const;

export const VERDICT_RGB: Record<Verdict, Rgb> = { advance: RGB.teal, conditional: RGB.amber, do_not_advance: RGB.red };

// Aqueduct's five water-stress categories (withdrawals as a share of available supply).
export const WATER_STEPS = [0.1, 0.2, 0.4, 0.8];
export const WATER_COLOURS: Rgb[] = [
  [236, 226, 196],
  [236, 196, 128],
  [224, 146, 72],
  [194, 78, 42],
  [128, 28, 18],
];
export const HEAT_STEPS = [90, 150, 210, 270, 330];
export const HEAT_COLOURS: Rgb[] = [
  [241, 233, 205],
  [241, 207, 140],
  [233, 164, 92],
  [214, 112, 62],
  [178, 58, 40],
  [120, 24, 20],
];
export const GRID_STEPS = [5, 10, 25, 50];
export const GRID_COLOURS: Rgb[] = [
  [14, 94, 82, 210],
  [44, 128, 112, 170],
  [112, 170, 154, 120],
  [180, 208, 196, 80],
  [220, 230, 224, 30],
];
export const FLOOD_COLOURS: Rgb[] = [
  [0, 0, 0, 0],
  [120, 170, 214, 150],
  [52, 112, 182, 200],
  [22, 62, 132, 230],
];

export function step(value: number, steps: number[], colours: Rgb[]): Rgb {
  let i = 0;
  while (i < steps.length && value >= steps[i]) i++;
  return colours[Math.min(i, colours.length - 1)];
}

export const column = (data: LayerData, name: string) => data.columns.indexOf(name);

const smooth = { duration: 1400, easing: (t: number) => 1 - Math.pow(1 - t, 3) };

/** Water stress as columns: height and colour move together when the period switches (the signature motion). */
export function waterColumns(id: string, data: LayerData, period: "today" | "y2050", opts: { metres: number; opacity?: number; pickable?: boolean; coverage?: number }) {
  const i = column(data, period);
  return new H3HexagonLayer<Row>({
    id,
    data: data.rows,
    getHexagon: (row) => row[0] as string,
    extruded: true,
    coverage: opts.coverage ?? 0.92,
    opacity: opts.opacity ?? 0.85,
    pickable: opts.pickable ?? true,
    getFillColor: (row) => step(Number(row[i] ?? 0), WATER_STEPS, WATER_COLOURS),
    // Square root, capped at 2.5: most of Maharashtra is above 0.8 already, and low basins still need to read.
    getElevation: (row) => Math.sqrt(Math.min(2.5, Math.max(0, Number(row[i] ?? 0))) / 2.5) * opts.metres,
    material: { ambient: 0.55, diffuse: 0.55, shininess: 12, specularColor: [40, 40, 40] },
    updateTriggers: { getFillColor: period, getElevation: period },
    transitions: { getElevation: smooth, getFillColor: { duration: 900 } },
  });
}

export function heatColumns(id: string, data: LayerData, period: "now" | "ssp245" | "ssp585", opts: { metres: number; opacity?: number }) {
  const i = column(data, `days_${period}`);
  return new H3HexagonLayer<Row>({
    id,
    data: data.rows,
    getHexagon: (row) => row[0] as string,
    extruded: true,
    coverage: 0.92,
    opacity: opts.opacity ?? 0.72,
    pickable: true,
    getFillColor: (row) => step(Number(row[i] ?? 0), HEAT_STEPS, HEAT_COLOURS),
    getElevation: (row) => (Math.max(0, Number(row[i] ?? 0)) / 365) * opts.metres,
    material: { ambient: 0.55, diffuse: 0.55, shininess: 12, specularColor: [40, 40, 40] },
    updateTriggers: { getFillColor: period, getElevation: period },
    transitions: { getElevation: smooth, getFillColor: { duration: 900 } },
  });
}

export function floodCells(id: string, data: LayerData) {
  const i = column(data, "events_max");
  return new H3HexagonLayer<Row>({
    id,
    data: data.rows.filter((row) => Number(row[i] ?? 0) > 0),
    getHexagon: (row) => row[0] as string,
    extruded: false,
    stroked: false,
    pickable: true,
    getFillColor: (row) => FLOOD_COLOURS[Math.min(3, Number(row[i] ?? 0))],
  });
}

export function ruledOutCells(id: string, data: LayerData) {
  const i = column(data, "any");
  return new H3HexagonLayer<Row>({
    id,
    data: data.rows.filter((row) => Number(row[i] ?? 0) > 0.02),
    getHexagon: (row) => row[0] as string,
    extruded: false,
    stroked: false,
    pickable: true,
    getFillColor: (row) => [160, 44, 28, Math.round(60 + 170 * Math.min(1, Number(row[i] ?? 0)))] as Rgb,
  });
}

export function gridCells(id: string, data: LayerData) {
  const i = column(data, "nearest_km");
  return new H3HexagonLayer<Row>({
    id,
    data: data.rows,
    getHexagon: (row) => row[0] as string,
    extruded: false,
    stroked: false,
    pickable: true,
    getFillColor: (row) => step(Number(row[i] ?? 999), GRID_STEPS, GRID_COLOURS),
  });
}

export function substationPoints(id: string, data: LayerData) {
  return new ScatterplotLayer({
    id,
    data: data.points ?? [],
    getPosition: (p: NonNullable<LayerData["points"]>[number]) => [p.lon, p.lat],
    getRadius: (p: NonNullable<LayerData["points"]>[number]) => ((p.kv ?? 220) >= 400 ? 5 : 3.5),
    radiusUnits: "pixels",
    getFillColor: RGB.teal,
    getLineColor: RGB.white,
    lineWidthMinPixels: 1,
    stroked: true,
    pickable: true,
    parameters: ON_TOP,
  });
}

export function outlineLayer(id: string, fc: FeatureCollection, colour: Rgb = RGB.ink, width = 1.6) {
  return new GeoJsonLayer({
    id,
    data: fc as never,
    stroked: true,
    filled: false,
    getLineColor: colour,
    lineWidthUnits: "pixels",
    getLineWidth: width,
    pickable: false,
    parameters: ON_TOP,
  });
}

/** Protected areas (green) and eco-sensitive zones (amber): shapes from OpenStreetMap, as mapped (D37). */
export function protectedLayer(id: string, fc: FeatureCollection<{ kind: string; name: string | null }>) {
  return new GeoJsonLayer({
    id,
    data: fc as never,
    stroked: true,
    filled: true,
    getFillColor: (f: { properties: { kind: string } }) => (f.properties.kind === "protected_area" ? [62, 128, 72, 40] : [176, 108, 16, 28]),
    getLineColor: (f: { properties: { kind: string } }) => (f.properties.kind === "protected_area" ? [52, 112, 62, 200] : [160, 98, 14, 200]),
    lineWidthUnits: "pixels",
    getLineWidth: 1,
    pickable: true,
    parameters: ON_TOP,
  });
}

const STATE_FILL: Record<FunnelState, Rgb> = {
  shortlist: [14, 94, 82, 170],
  tradeoff: [58, 79, 160, 140],
  dropped: [120, 116, 108, 110],
  excluded: [160, 44, 28, 110],
};

/** The run's candidate parcels, coloured by what became of them; a filter dims, never hides (D16). */
export function parcelLayer(id: string, fc: FeatureCollection<ParcelProps>, opts: { visible: (p: ParcelProps) => boolean; selected: string | null }) {
  return new GeoJsonLayer<ParcelProps>({
    id,
    data: fc as never,
    stroked: true,
    filled: true,
    pickable: true,
    getFillColor: (f: { properties: ParcelProps }) => {
      const p = f.properties;
      const base = (p.funnel_state === "shortlist" && p.verdict ? [...VERDICT_RGB[p.verdict].slice(0, 3), 190] : STATE_FILL[p.funnel_state]) as number[];
      return (opts.visible(p) ? base : [base[0], base[1], base[2], 28]) as Rgb;
    },
    getLineColor: (f: { properties: ParcelProps }) =>
      f.properties.site_id === opts.selected ? RGB.ink : opts.visible(f.properties) ? ([255, 255, 255, 220] as Rgb) : ([255, 255, 255, 40] as Rgb),
    lineWidthUnits: "pixels",
    getLineWidth: (f: { properties: ParcelProps }) => (f.properties.site_id === opts.selected ? 3 : 1),
    updateTriggers: { getFillColor: [opts.visible, opts.selected], getLineColor: [opts.visible, opts.selected], getLineWidth: opts.selected },
    parameters: ON_TOP,
  });
}

export interface Marker {
  id: string;
  lat: number;
  lon: number;
  rank: number | null;
  colour: Rgb;
  selected: boolean;
  dim: boolean;
}

/** Shortlisted sites as numbered pins, so they read at state scale where parcels are specks. */
export function markerLayers(id: string, markers: Marker[]) {
  return [
    new ScatterplotLayer<Marker>({
      id: `${id}-dots`,
      data: markers,
      getPosition: (m) => [m.lon, m.lat],
      getRadius: (m) => (m.selected ? 13 : 10),
      radiusUnits: "pixels",
      getFillColor: (m) => (m.dim ? ([...m.colour.slice(0, 3), 70] as Rgb) : m.colour),
      getLineColor: (m) => (m.selected ? RGB.ink : RGB.white),
      lineWidthMinPixels: 2,
      stroked: true,
      pickable: true,
      updateTriggers: { getRadius: markers.map((m) => m.selected).join(), getFillColor: markers.map((m) => m.dim).join() },
      transitions: { getRadius: 200 },
      parameters: ON_TOP,
    }),
    new TextLayer<Marker>({
      id: `${id}-ranks`,
      data: markers.filter((m) => m.rank !== null),
      getPosition: (m) => [m.lon, m.lat],
      getText: (m) => String(m.rank),
      getSize: 12,
      getColor: RGB.white,
      fontFamily: "IBM Plex Mono, monospace",
      fontWeight: 600,
      getTextAnchor: "middle",
      getAlignmentBaseline: "center",
      pickable: false,
      parameters: ON_TOP,
    }),
  ];
}

/** The brief's search circle and its pin. */
export function circleLayers(id: string, lat: number, lon: number, km: number | null) {
  const layers = [];
  if (km) {
    layers.push(
      new ScatterplotLayer({
        id: `${id}-circle`,
        data: [{ lat, lon, km }],
        getPosition: (d: { lat: number; lon: number }) => [d.lon, d.lat],
        getRadius: (d: { km: number }) => d.km * 1000,
        radiusUnits: "meters",
        stroked: true,
        filled: true,
        getFillColor: [14, 94, 82, 22],
        getLineColor: [14, 94, 82, 220],
        lineWidthMinPixels: 2,
        updateTriggers: { getRadius: km },
        transitions: { getRadius: { duration: 500, easing: (t: number) => 1 - Math.pow(1 - t, 3) } },
        parameters: ON_TOP,
      }),
    );
  }
  layers.push(
    new ScatterplotLayer({
      id: `${id}-pin`,
      data: [{ lat, lon }],
      getPosition: (d: { lat: number; lon: number }) => [d.lon, d.lat],
      getRadius: 8,
      radiusUnits: "pixels",
      getFillColor: RGB.teal,
      getLineColor: RGB.white,
      lineWidthMinPixels: 3,
      stroked: true,
      parameters: ON_TOP,
    }),
  );
  return layers;
}
