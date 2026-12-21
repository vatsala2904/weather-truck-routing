import { Box } from "@mui/material";
import {
  LngLatBounds,
  Map as MapLibreMap,
  Marker,
  NavigationControl,
  Popup,
  type CanvasSource,
  type ExpressionSpecification,
  type GeoJSONSource,
  setWorkerUrl,
} from "maplibre-gl";
import workerUrl from "maplibre-gl/dist/maplibre-gl-worker.mjs?worker&url";
import type { Feature } from "geojson";
import { useEffect, useRef, useState } from "react";
import { duration, localClock, miles } from "../format";
import { HeatmapRenderer } from "../map/heatmapRenderer";
import { toLineProgress, truckPosition } from "../map/track";
import { LEVELS, levelInfo } from "../risk";
import type { Checkpoint, HeatmapData, HeatmapLayer, Plan, Route } from "../types";

setWorkerUrl(workerUrl);

const STYLE = "https://tiles.openfreemap.org/styles/positron";
const EMPTY = { type: "FeatureCollection" as const, features: [] };
const HOUR_MS = 3_600_000;

interface Props {
  plan: Plan | null;
  selectedId: number | null;
  onSelect: (id: number) => void;
  heatmap: HeatmapData | null;
  hour: number;
  layer: HeatmapLayer;
}

export function MapView({ plan, selectedId, onSelect, heatmap, hour, layer }: Props) {
  const container = useRef<HTMLDivElement>(null);
  const [map, setMap] = useState<MapLibreMap | null>(null);
  const renderer = useRef<HeatmapRenderer | null>(null);
  const truck = useRef<Marker | null>(null);
  const select = useRef(onSelect);
  select.current = onSelect;

  useEffect(() => {
    const instance = new MapLibreMap({ container: container.current!, style: STYLE, center: [-85.4, 42], zoom: 5.5 });
    instance.addControl(new NavigationControl({ showCompass: false }), "top-right");
    instance.on("load", () => {
      addRouteLayers(instance, (id) => select.current(id));
      setMap(instance);
    });
    return () => {
      setMap(null);
      instance.remove();
    };
  }, []);

  // Routes: draw them all, then fit the map to them.
  useEffect(() => {
    if (!map) return;
    setData(map, "routes", plan ? plan.routes.map((r) => routeFeature(r, plan.recommended_id)) : []);
    if (!plan) return;
    const bounds = new LngLatBounds();
    plan.routes.forEach((r) => r.geometry.forEach((p) => bounds.extend(p)));
    map.fitBounds(bounds, { padding: { top: 50, left: 50, right: 60, bottom: 190 }, duration: 800 });
    const ends = [plan.origin, plan.destination].map((place, i) =>
      new Marker({ element: endpointMarker(i === 0 ? "A" : "B", i === 0 ? "Origin" : "Destination") })
        .setLngLat([place.lon, place.lat])
        .setPopup(new Popup().setText(place.label))
        .addTo(map),
    );
    return () => ends.forEach((marker) => marker.remove());
  }, [map, plan]);

  // Selected route: full colour by risk. The others stay grey behind it.
  useEffect(() => {
    if (!map) return;
    const route = plan?.routes.find((r) => r.id === selectedId);
    const others = plan ? plan.routes.filter((candidate) => candidate.id !== selectedId) : [];
    setData(map, "routes", others.map((r) => routeFeature(r, plan!.recommended_id)));
    setData(map, "selected", route ? [routeFeature(route, plan!.recommended_id)] : []);
    // Checkpoints are evidence for the route being inspected. Showing all three sets at once
    // obscures both the roads and the heatmap.
    setData(map, "checkpoints", route ? route.checkpoints.map((point) => checkpointFeature(route, point)) : []);
    if (route) map.setPaintProperty("selected-line", "line-gradient", riskGradient(route));
  }, [map, plan, selectedId]);

  // Heatmap image: created once per trip.
  useEffect(() => {
    if (!map || !heatmap) return;
    const drawing = new HeatmapRenderer(heatmap);
    renderer.current = drawing;
    const { west, east, north, south } = heatmap.bounds;
    map.addSource("heatmap", {
      type: "canvas",
      canvas: drawing.canvas,
      animate: false,
      coordinates: [
        [west, north],
        [east, north],
        [east, south],
        [west, south],
      ],
    });
    map.addLayer(
      {
        id: "heatmap",
        type: "raster",
        source: "heatmap",
        paint: { "raster-fade-duration": 0, "raster-opacity": 0.42, "raster-resampling": "linear" },
      },
      "routes-casing",
    );
    return () => {
      renderer.current = null;
      if (!map.style) return; // the map itself was removed first
      map.removeLayer("heatmap");
      map.removeSource("heatmap");
    };
  }, [map, heatmap]);

  // Slider: repaint the canvas and upload it once. No network and no source rebuild.
  useEffect(() => {
    if (!map || !heatmap || !renderer.current) return;
    renderer.current.draw(hour, layer);
    const source = map.getSource<CanvasSource>("heatmap");
    source?.play();
    source?.pause(); // pause() uploads the current canvas to the GPU, then stops
    map.triggerRepaint();
  }, [map, heatmap, hour, layer]);

  // Truck: where it will be on the selected route at the slider's time.
  useEffect(() => {
    if (!map) return;
    const route = plan?.routes.find((r) => r.id === selectedId);
    const position = plan && route ? truckPosition(route, Date.parse(plan.departure_utc) + hour * HOUR_MS) : null;
    if (!position) {
      truck.current?.remove();
      truck.current = null;
      return;
    }
    truck.current ??= createTruck(map, position);
    truck.current.setLngLat(position);
  }, [map, plan, selectedId, hour]);

  // Taps pass through a checkpoint card, so it never blocks the dots underneath it.
  const sx = { height: "100%", "& .checkpoint-card .maplibregl-popup-content": { pointerEvents: "none" } };
  return <Box ref={container} sx={sx} role="region" aria-label="Route map" />;
}

function createTruck(map: MapLibreMap, position: [number, number]) {
  const element = document.createElement("div");
  element.innerHTML = '<span aria-hidden="true">●</span>';
  element.setAttribute("aria-label", "Truck position at the selected time");
  element.style.cssText =
    "font-size:13px;line-height:20px;width:20px;text-align:center;color:#fff;background:#0b4a59;border:2px solid #fff;border-radius:50%;box-shadow:0 2px 8px #001b2480;pointer-events:none;z-index:2";
  return new Marker({ element }).setLngLat(position).addTo(map);
}

function endpointMarker(label: string, title: string) {
  const element = document.createElement("div");
  element.textContent = label;
  element.setAttribute("aria-label", title);
  element.style.cssText =
    "display:grid;place-items:center;width:30px;height:30px;border-radius:50%;background:#0b4a59;color:#fff;border:3px solid #fff;box-shadow:0 3px 12px #001b2466;font:700 12px system-ui";
  return element;
}

function addRouteLayers(map: MapLibreMap, onSelect: (id: number) => void) {
  map.addSource("routes", { type: "geojson", data: EMPTY });
  map.addSource("selected", { type: "geojson", data: EMPTY, lineMetrics: true });
  map.addSource("checkpoints", { type: "geojson", data: EMPTY });
  const layout = { "line-cap": "round", "line-join": "round" } as const;
  map.addLayer({ id: "routes-casing", type: "line", source: "routes", layout, paint: { "line-color": "#fff", "line-width": 7 } });
  map.addLayer({
    id: "routes-line",
    type: "line",
    source: "routes",
    layout,
    paint: {
      "line-color": ["match", ["get", "route"], 1, "#405d76", 2, "#627883", 3, "#7d7368", "#405d76"],
      "line-width": 3.5,
      "line-opacity": 0.9,
      "line-dasharray": [1.2, 1.2],
    },
  });
  map.addLayer({
    id: "selected-casing",
    type: "line",
    source: "selected",
    layout,
    paint: { "line-color": "#fff", "line-width": 9, "line-opacity": 0.96 },
  });
  map.addLayer({
    id: "selected-line",
    type: "line",
    source: "selected",
    layout,
    paint: { "line-color": "#3a9d6a", "line-width": 5 },
  });
  const colours = LEVELS.slice(1).flatMap(({ level, color }) => [level, color]);
  map.addLayer({
    id: "checkpoints",
    type: "circle",
    source: "checkpoints",
    layout: {
      "circle-sort-key": ["get", "level"],
    },
    paint: {
      "circle-radius": ["interpolate", ["linear"], ["zoom"], 3, 2, 11, 4],
      "circle-color": ["step", ["get", "level"], "#2d6f58", ...colours] as unknown as ExpressionSpecification,
      "circle-stroke-color": "#fff",
      "circle-stroke-width": 1,
    },
  });

  // closeOnClick is off because a tap also sends a mousemove: the card would open on the move and
  // close on the click. Clicking anywhere else on the map closes it below.
  const popup = new Popup({ closeButton: false, closeOnClick: false, offset: 10, maxWidth: "260px", className: "checkpoint-card" });
  map.on("click", (event) => {
    const point = checkpointNear(map, event.point);
    if (point) popup.setLngLat([point.lon, point.lat]).setDOMContent(checkpointCard(point)).addTo(map);
    else popup.remove();
  });
  map.on("mousemove", "checkpoints", (event) => {
    const feature = event.features?.[0];
    if (!feature) return;
    map.getCanvas().style.cursor = "pointer";
    popup
      .setLngLat(event.lngLat)
      .setDOMContent(checkpointCard(JSON.parse(feature.properties.data as string)))
      .addTo(map);
  });
  map.on("mouseleave", "checkpoints", () => {
    map.getCanvas().style.cursor = "";
    popup.remove();
  });
  // Click or tap a route: select it and show its summary on the map. A checkpoint under the
  // pointer wins, since its own card is more specific.
  const summary = new Popup({ closeButton: true, offset: 6, maxWidth: "280px" });
  for (const id of ["routes-casing", "selected-casing"]) {
    map.on("click", id, (event) => {
      const feature = event.features?.[0];
      if (!feature || checkpointNear(map, event.point)) return;
      onSelect(feature.properties.route as number);
      summary.setLngLat(event.lngLat).setDOMContent(routeCard(JSON.parse(feature.properties.data as string))).addTo(map);
    });
    map.on("mouseenter", id, () => (map.getCanvas().style.cursor = "pointer"));
    map.on("mouseleave", id, () => (map.getCanvas().style.cursor = ""));
  }
}

/** The checkpoint closest to a click. The dots are a few pixels wide, so a finger gets more slack. */
function checkpointNear(map: MapLibreMap, { x, y }: { x: number; y: number }): Checkpoint | null {
  const reach = window.matchMedia("(pointer: coarse)").matches ? 9 : 3;
  const found = map.queryRenderedFeatures([[x - reach, y - reach], [x + reach, y + reach]], { layers: ["checkpoints"] });
  const distance = (point: Checkpoint) => {
    const at = map.project([point.lon, point.lat]);
    return Math.hypot(at.x - x, at.y - y);
  };
  const points = found.map((feature) => JSON.parse(feature.properties.data as string) as Checkpoint);
  return points.sort((a, b) => distance(a) - distance(b))[0] ?? null;
}

function setData(map: MapLibreMap, source: string, features: Feature[]) {
  map.getSource<GeoJSONSource>(source)?.setData({ type: "FeatureCollection", features });
}

interface RouteSummaryCard {
  id: number;
  recommended: boolean;
  zone: string;
  summary: Route["summary"];
}

const routeFeature = (route: Route, recommendedId: number | null): Feature => ({
  type: "Feature",
  properties: {
    route: route.id,
    data: JSON.stringify({
      id: route.id,
      recommended: route.id === recommendedId,
      zone: route.checkpoints[route.checkpoints.length - 1]!.eta_zone,
      summary: route.summary,
    } satisfies RouteSummaryCard),
  },
  geometry: { type: "LineString", coordinates: route.geometry },
});

const checkpointFeature = (route: Route, point: Checkpoint): Feature => ({
  type: "Feature",
  properties: { route: route.id, level: point.level, data: JSON.stringify(point) },
  geometry: { type: "Point", coordinates: [point.lon, point.lat] },
});

/** Hard colour steps halfway between checkpoints: the same stretches the risk miles count. */
function riskGradient(route: Route): ExpressionSpecification {
  const points = route.checkpoints;
  const changes = points
    .slice(1)
    .flatMap((point, i) =>
      point.level === points[i]!.level
        ? []
        : [{ share: (points[i]!.mile + point.mile) / 2 / route.summary.miles, color: levelInfo(point.level).color }],
    );
  const first = levelInfo(points[0]!.level).color;
  if (!changes.length) return ["step", ["line-progress"], first, 1, first];
  const progress = toLineProgress(
    route.geometry,
    changes.map((c) => c.share),
  );
  return [
    "step",
    ["line-progress"],
    first,
    ...changes.flatMap((c, i) => [progress[i]!, c.color]),
  ] as unknown as ExpressionSpecification;
}

function routeCard({ id, recommended, zone, summary }: RouteSummaryCard): HTMLElement {
  const card = document.createElement("div");
  const line = (content: string, style = "") => {
    const row = document.createElement("div");
    row.textContent = content;
    row.style.cssText = style;
    card.append(row);
  };
  line(`Route ${id}${recommended ? " · Recommended" : ""}`, "font-weight:700");
  line(`${duration(summary.duration_s)} · ${miles(summary.miles)}`, "margin-top:2px");
  line(`Arrives ${localClock(summary.arrival)} ${zone}`);
  const worst = levelInfo(summary.worst_level);
  line(`Worst risk: ${worst.label}`, `display:inline-block;margin:4px 0;background:${worst.color};color:${worst.text};border-radius:4px;padding:1px 6px;font-weight:600`);
  const byLevel = LEVELS.filter(({ name }) => summary.miles_by_level[name] >= 0.5)
    .map(({ name, label }) => `${label} ${Math.round(summary.miles_by_level[name])}`)
    .join(" · ");
  line(`Miles by risk: ${byLevel}`, "font-size:12px");
  return card;
}

function checkpointCard(point: Checkpoint): HTMLElement {
  const { label, color, text } = levelInfo(point.level);
  const card = document.createElement("div");
  const line = (content: string, style = "") => {
    const row = document.createElement("div");
    row.textContent = content;
    row.style.cssText = style;
    card.append(row);
  };
  line(label, `display:inline-block;background:${color};color:${text};border-radius:4px;padding:1px 6px;font-weight:600`);
  line(`Mile ${Math.round(point.mile)} · ${localClock(point.eta_local)} ${point.eta_zone}`, "font-weight:600;margin:4px 0");
  line(`Wind ${Math.round(point.wind_mph)} mph (gusts ${Math.round(point.gust_mph)}) · ${levelInfo(point.wind_level).label}`);
  line(`Rain ${point.rain_in.toFixed(2)} in/hr · ${levelInfo(point.rain_level).label}`);
  line(`Snow ${point.snow_in.toFixed(1)} in/hr · ${levelInfo(point.snow_level).label}`);
  if (point.load_adjusted) line("Wind risk raised because of your load weight", "margin-top:4px;font-style:italic");
  if (point.gust_mph >= 55) line("Strong gusts forecast. Risk rating uses sustained wind.", "margin-top:4px;font-weight:600");
  return card;
}
