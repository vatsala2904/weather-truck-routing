import type { HeatmapData, Place, Plan, TripRequest } from "./types";

/** What kind of failure this is, so the page can say what to do next. */
export type ErrorKind = "input" | "no_route" | "forecast_range" | "busy" | "offline" | "server";

export class ApiError extends Error {
  constructor(
    message: string,
    readonly kind: ErrorKind,
  ) {
    super(message);
  }
}

const KINDS: ErrorKind[] = ["input", "no_route", "forecast_range", "busy"];

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`/api/${path}`, init);
  } catch (error) {
    if (error instanceof DOMException && error.name === "AbortError") throw error;
    throw new ApiError("Can't reach the server.", "offline");
  }
  const body = await response.json().catch(() => null);
  if (response.ok) return body as T;
  // No JSON at all: the host answered for us, usually while the server starts or restarts.
  if (!body) throw new ApiError("The server is starting up.", "offline");
  const kind = KINDS.includes(body.code) ? (body.code as ErrorKind) : "server";
  throw new ApiError(body.detail ?? "Something went wrong. Please try again.", kind);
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
