import type { HeatmapData, Place, Plan, TripRequest } from "./types";

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`/api/${path}`, init);
  } catch (error) {
    if (error instanceof DOMException && error.name === "AbortError") throw error;
    throw new Error("Can't reach the server. Check your connection and try again.");
  }
  const body = await response.json().catch(() => null);
  if (!response.ok) throw new Error(body?.detail ?? "Something went wrong. Please try again.");
  return body as T;
}

const post = <T>(path: string, data: unknown, signal?: AbortSignal) =>
  request<T>(path, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(data),
    signal,
  });

export const searchPlaces = (query: string, signal?: AbortSignal) =>
  request<Place[]>(`geocode?q=${encodeURIComponent(query)}`, { signal });

export const planTrip = (trip: TripRequest, signal?: AbortSignal) => post<Plan>("plan", trip, signal);

export const fetchHeatmap = (plan: Plan, signal?: AbortSignal) =>
  post<HeatmapData>("heatmap", { corridor: plan.corridor, departure_utc: plan.departure_utc, load_lb: plan.load_lb }, signal);
