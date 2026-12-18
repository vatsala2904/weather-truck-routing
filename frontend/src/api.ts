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

/** How long each kind of request may take before the page gives up on it. */
export const TIMEOUT_MS = { health: 8_000, places: 10_000, plan: 100_000, heatmap: 100_000 } as const;

async function request<T>(path: string, timeoutMs: number, init: RequestInit = {}): Promise<T> {
  // One controller stops the request when the caller cancels it or when it runs out of time.
  const caller = init.signal ?? undefined;
  const controller = new AbortController();
  let timedOut = false;
  const timer = setTimeout(() => ((timedOut = true), controller.abort()), timeoutMs);
  const cancel = () => controller.abort();
  caller?.addEventListener("abort", cancel, { once: true });
  let response: Response;
  let body: { code?: string; detail?: string } | null;
  try {
    response = await fetch(`/api/${path}`, { ...init, signal: controller.signal });
    // Only JSON counts as an answer from the app; HTML or an empty body comes from the host.
    const isJson = response.headers.get("content-type")?.includes("application/json");
    body = isJson ? await response.json().catch(() => null) : null;
  } catch (error) {
    if (caller?.aborted) throw error;
    if (timedOut) throw new ApiError("The server took too long to answer.", "offline");
    throw new ApiError("Can't reach the server.", "offline");
  } finally {
    clearTimeout(timer);
    caller?.removeEventListener("abort", cancel);
  }
  if (!body) throw new ApiError("The server is starting up.", "offline");
  if (response.ok) return body as T;
  const kind = KINDS.includes(body.code as ErrorKind) ? (body.code as ErrorKind) : "server";
  throw new ApiError(body.detail ?? "Something went wrong. Please try again.", kind);
}

const post = <T>(path: string, data: unknown, timeoutMs: number, signal?: AbortSignal) =>
  request<T>(path, timeoutMs, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(data),
    signal,
  });

export interface Health {
  status: string;
  revision: string;
}

export const checkHealth = (signal?: AbortSignal) => request<Health>("health", TIMEOUT_MS.health, { signal });

export const searchPlaces = (query: string, signal?: AbortSignal) =>
  request<Place[]>(`geocode?q=${encodeURIComponent(query)}`, TIMEOUT_MS.places, { signal });

export const planTrip = (trip: TripRequest, signal?: AbortSignal) => post<Plan>("plan", trip, TIMEOUT_MS.plan, signal);

export const fetchHeatmap = (plan: Plan, signal?: AbortSignal) =>
  post<HeatmapData>(
    "heatmap",
    { corridor: plan.corridor, departure_utc: plan.departure_utc, load_lb: plan.load_lb },
    TIMEOUT_MS.heatmap,
    signal,
  );
