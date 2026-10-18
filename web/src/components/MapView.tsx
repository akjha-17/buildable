import { GoogleMapsOverlay } from "@deck.gl/google-maps";
import type { LayersList, PickingInfo } from "@deck.gl/core";
import { APIProvider, Map, useMap } from "@vis.gl/react-google-maps";
import { useEffect, useMemo, type ReactNode } from "react";

const KEY = import.meta.env.VITE_GOOGLE_MAPS_API_KEY;
const MAP_ID = import.meta.env.VITE_GOOGLE_MAP_ID || "DEMO_MAP_ID";

export interface Camera {
  lat: number;
  lon: number;
  zoom: number;
  tilt?: number;
  heading?: number;
}

/** One Maps JavaScript API loader for the whole app. */
export function MapProvider({ children }: { children: ReactNode }) {
  if (!KEY) return <>{children}</>;
  return (
    <APIProvider apiKey={KEY} libraries={["geometry"]}>
      {children}
    </APIProvider>
  );
}

interface Props {
  camera: Camera;
  layers: LayersList;
  getTooltip?: (info: PickingInfo) => { html: string; className?: string } | string | null;
  onClick?: (info: PickingInfo) => void;
  onMap?: (map: google.maps.Map) => void;
  className?: string;
  children?: ReactNode;
  label: string;
}

/**
 * A Google vector map with deck.gl drawn over it in its own canvas: hexagon columns, parcels and pins.
 */
export function MapView({ camera, layers, getTooltip, onClick, onMap, className, children, label }: Props) {
  if (!KEY) {
    return (
      <div className={`map map-missing ${className ?? ""}`} role="img" aria-label={label}>
        <p>The map needs VITE_GOOGLE_MAPS_API_KEY in web/.env.local.</p>
        {children}
      </div>
    );
  }
  return (
    <div className={`map ${className ?? ""}`} role="region" aria-label={label}>
      <Map
        mapId={MAP_ID}
        renderingType="VECTOR"
        colorScheme="LIGHT"
        defaultCenter={{ lat: camera.lat, lng: camera.lon }}
        defaultZoom={camera.zoom}
        defaultTilt={camera.tilt ?? 0}
        defaultHeading={camera.heading ?? 0}
        gestureHandling="greedy"
        disableDefaultUI
        clickableIcons={false}
        isFractionalZoomEnabled
      >
        <DeckLayers layers={layers} getTooltip={getTooltip} onClick={onClick} />
        <MapReady onMap={onMap} />
      </Map>
      {children}
    </div>
  );
}

function DeckLayers({ layers, getTooltip, onClick }: Pick<Props, "layers" | "getTooltip" | "onClick">) {
  const map = useMap();
  // Overlaid, not interleaved: interleaving shares the map's WebGL context and blanked the whole map in
  // testing (17 Oct); a canvas of deck.gl's own over the map works on vector and raster maps alike.
  const overlay = useMemo(() => new GoogleMapsOverlay({ interleaved: false }), []);
  useEffect(() => {
    if (!map) return;
    overlay.setMap(map);
    return () => overlay.setMap(null);
  }, [map, overlay]);
  useEffect(() => {
    overlay.setProps({ layers, getTooltip: getTooltip as never, onClick: onClick as never });
  }, [overlay, layers, getTooltip, onClick]);
  return null;
}

function MapReady({ onMap }: { onMap?: (map: google.maps.Map) => void }) {
  const map = useMap();
  useEffect(() => {
    if (map && onMap) onMap(map);
  }, [map, onMap]);
  return null;
}

const ease = (t: number) => (t < 0.5 ? 4 * t * t * t : 1 - Math.pow(-2 * t + 2, 3) / 2);

/**
 * A camera flight: centre, zoom, tilt and heading eased together. Long flights rise
 * a little in the middle, so the eye keeps its bearings. Resolves when it lands.
 */
export function flyTo(map: google.maps.Map, to: Camera, ms = 4000, reduced = false): Promise<void> {
  const from = {
    lat: map.getCenter()?.lat() ?? to.lat,
    lon: map.getCenter()?.lng() ?? to.lon,
    zoom: map.getZoom() ?? to.zoom,
    tilt: map.getTilt() ?? 0,
    heading: map.getHeading() ?? 0,
  };
  if (reduced || ms <= 0) {
    map.moveCamera({ center: { lat: to.lat, lng: to.lon }, zoom: to.zoom, tilt: to.tilt ?? 0, heading: to.heading ?? 0 });
    return Promise.resolve();
  }
  const distance = Math.hypot(to.lat - from.lat, to.lon - from.lon);
  const rise = Math.min(2.5, distance / 12); // zoom levels to pull back mid-flight
  const start = performance.now();
  return new Promise((resolve) => {
    const step = (now: number) => {
      const t = Math.min(1, (now - start) / ms);
      const k = ease(t);
      map.moveCamera({
        center: { lat: from.lat + (to.lat - from.lat) * k, lng: from.lon + (to.lon - from.lon) * k },
        zoom: from.zoom + (to.zoom - from.zoom) * k - rise * Math.sin(Math.PI * t) * (to.zoom > from.zoom ? 0.4 : 1),
        tilt: from.tilt + ((to.tilt ?? 0) - from.tilt) * k,
        heading: from.heading + ((to.heading ?? 0) - from.heading) * k,
      });
      if (t < 1) requestAnimationFrame(step);
      else resolve();
    };
    requestAnimationFrame(step);
  });
}
