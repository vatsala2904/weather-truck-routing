export interface Place {
  label: string;
  lat: number;
  lon: number;
}

export interface TripRequest {
  origin: Place;
  destination: Place;
  departure: string; // wall-clock time at the origin, e.g. 2026-12-15T08:00
  load_lb: number;
  interval: number;
}

/** 0 Low, 1 Moderate, 2 High, 3 Severe, 4 No Travel */
export type Level = 0 | 1 | 2 | 3 | 4;
export type LevelName = "LOW" | "MODERATE" | "HIGH" | "SEVERE" | "NO_TRAVEL";

export interface Checkpoint {
  index: number;
  mile: number;
  lat: number;
  lon: number;
  eta: string;
  eta_local: string;
  eta_zone: string;
  wind_mph: number;
  gust_mph: number;
  rain_in: number;
  snow_in: number;
  level: Level;
  wind_level: Level;
  rain_level: Level;
  snow_level: Level;
  load_adjusted: boolean;
}

export interface Route {
  id: number;
  name: string;
  summary: {
    miles: number;
    duration_s: number;
    arrival: string;
    average_risk: number;
    worst_level: Level;
    miles_by_level: Record<LevelName, number>;
  };
  checkpoints: Checkpoint[];
  geometry: [number, number][]; // [lon, lat]
}

export interface Plan {
  origin: Place;
  destination: Place;
  departure_utc: string;
  departure_local: string;
  origin_timezone: string;
  load_lb: number;
  interval_miles: number;
  recommended_id: number | null;
  reason: string;
  routing_note: string;
  weather_source: string;
  routes: Route[]; // best first
  corridor: [number, number][];
}

export type Condition = "wind" | "rain" | "snow";
export type HeatmapLayer = Condition | "overall";

export interface HeatmapData {
  bounds: { west: number; east: number; north: number; south: number };
  rows: number;
  cols: number;
  cells: number[]; // grid index (row * cols + col) of each forecast point
  hours: number;
  frames: Record<Condition, number[][]>; // [hour][cell] -> severity, 0 to 5
}
