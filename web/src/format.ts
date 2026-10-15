export function clock(iso: string): string {
  return new Date(iso).toLocaleTimeString("en-GB", { hour12: false });
}

export function day(iso: string): string {
  return new Date(iso).toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric" });
}

/** 0.4 → "0.4 s", 64 → "1 min 4 s", 3700 → "1 h 1 min". */
export function duration(seconds: number): string {
  if (seconds < 10) return `${seconds.toFixed(1)} s`;
  const whole = Math.round(seconds);
  if (whole < 60) return `${whole} s`;
  if (whole < 3600) return `${Math.floor(whole / 60)} min ${whole % 60} s`;
  return `${Math.floor(whole / 3600)} h ${Math.floor((whole % 3600) / 60)} min`;
}

export function secondsBetween(fromIso: string, to: number | string): number {
  const end = typeof to === "number" ? to : new Date(to).getTime();
  return Math.max(0, (end - new Date(fromIso).getTime()) / 1000);
}

export function fileSize(bytes: number): string {
  if (bytes >= 1e9) return `${(bytes / 1e9).toFixed(2)} GB`;
  if (bytes >= 1e6) return `${(bytes / 1e6).toFixed(1)} MB`;
  if (bytes >= 1e3) return `${Math.round(bytes / 1e3)} kB`;
  return `${bytes} B`;
}

/** A data timestamp in its own time zone (UTC), so a data date reads the same for every viewer. */
export function utcStamp(iso: string): string {
  const date = new Date(iso);
  const dayPart = date.toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric", timeZone: "UTC" });
  const timePart = date.toLocaleTimeString("en-GB", { hour: "2-digit", minute: "2-digit", hour12: false, timeZone: "UTC" });
  return `${dayPart}, ${timePart} UTC`;
}

const LABELS: Record<string, string> = {
  url: "URL",
  resolved_url: "Dated file",
  source_url: "Source",
  outline_url: "Extract outline",
  sha256: "SHA-256",
  recipe_sha256: "Recipe SHA-256",
  bytes: "Size",
  osm_relation: "OpenStreetMap relation",
  area_km2: "Area, km²",
  bbox: "Bounding box",
  crs_m: "Metric grid",
  extract_covers_region: "Does the extract cover the region?",
};

/** A field name as words: "data_until" → "Data until". */
export function label(key: string): string {
  if (LABELS[key]) return LABELS[key];
  const words = key.replace(/_/g, " ");
  return words.charAt(0).toUpperCase() + words.slice(1);
}

export function titleCase(name: string): string {
  return name.replace(/_/g, " ").replace(/\b\w/g, (letter) => letter.toUpperCase());
}
