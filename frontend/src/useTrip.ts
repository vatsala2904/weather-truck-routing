import { useCallback, useRef, useState } from "react";
import { ApiError, fetchHeatmap, planTrip } from "./api";
import type { HeatmapData, Plan, TripRequest } from "./types";

interface TripState {
  plan: Plan | null;
  planning: boolean;
  /** Set while the server is waking up and the request is being retried. */
  waking: boolean;
  error: ApiError | null;
  heatmap: HeatmapData | null;
  heatmapError: string | null;
}
const EMPTY: TripState = { plan: null, planning: false, waking: false, error: null, heatmap: null, heatmapError: null };

// Free hosting sleeps when idle and takes up to a minute to wake: keep trying for that long.
const WAKE_DELAYS_MS = [3000, 5000, 8000, 12000, 15000, 20000];
const wait = (ms: number, signal: AbortSignal) =>
  new Promise<void>((resolve) => {
    const timer = setTimeout(resolve, ms);
    signal.addEventListener("abort", () => (clearTimeout(timer), resolve()), { once: true });
  });

const asApiError = (error: unknown) =>
  error instanceof ApiError ? error : new ApiError("Something went wrong. Please try again.", "server");

/** Plans a trip, then loads its heatmap. Routes appear first, and a newer request always wins. */
export function useTrip() {
  const [state, setState] = useState<TripState>(EMPTY);
  const current = useRef<AbortController | null>(null);
  const lastTrip = useRef<TripRequest | null>(null);

  const loadHeatmap = useCallback(async (plan: Plan, controller: AbortController) => {
    setState((s) => ({ ...s, heatmapError: null }));
    try {
      const heatmap = await fetchHeatmap(plan, controller.signal);
      if (!controller.signal.aborted) setState((s) => ({ ...s, heatmap }));
    } catch (error) {
      if (!controller.signal.aborted) setState((s) => ({ ...s, heatmapError: asApiError(error).message }));
    }
  }, []);

  const submit = useCallback(
    async (trip: TripRequest) => {
      current.current?.abort();
      lastTrip.current = trip;
      const controller = (current.current = new AbortController());
      setState({ ...EMPTY, planning: true });
      for (let attempt = 0; ; attempt++) {
        try {
          const plan = await planTrip(trip, controller.signal);
          if (controller.signal.aborted) return;
          setState({ ...EMPTY, plan });
          await loadHeatmap(plan, controller);
          return;
        } catch (error) {
          if (controller.signal.aborted) return;
          const failure = asApiError(error);
          if (failure.kind === "offline" && attempt < WAKE_DELAYS_MS.length) {
            setState({ ...EMPTY, planning: true, waking: true });
            await wait(WAKE_DELAYS_MS[attempt]!, controller.signal);
            if (controller.signal.aborted) return;
            continue;
          }
          setState({ ...EMPTY, error: failure });
          return;
        }
      }
    },
    [loadHeatmap],
  );

  const retryHeatmap = useCallback(() => {
    if (state.plan && current.current) void loadHeatmap(state.plan, current.current);
  }, [state.plan, loadHeatmap]);

  const retry = useCallback(() => {
    if (lastTrip.current) void submit(lastTrip.current);
  }, [submit]);

  return { ...state, submit, retry, retryHeatmap };
}
