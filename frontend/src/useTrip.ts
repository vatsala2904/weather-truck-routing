import { useCallback, useRef, useState } from "react";
import { ApiError, checkHealth, fetchHeatmap, planTrip } from "./api";
import type { HeatmapData, Plan, TripRequest } from "./types";

interface TripState {
  /** The last good result. It stays on screen while a newer search runs or after one fails. */
  plan: Plan | null;
  planning: boolean;
  /** Set while the server is waking up and the page is waiting for it. */
  waking: boolean;
  error: ApiError | null;
  heatmap: HeatmapData | null;
  heatmapError: string | null;
}
const EMPTY: TripState = { plan: null, planning: false, waking: false, error: null, heatmap: null, heatmapError: null };

// Free hosting sleeps when idle and takes about a minute to wake. One budget covers the whole wait.
const WAKE_BUDGET_MS = 90_000;
const WAKE_POLL_MS = 3_000;

const wait = (ms: number, signal: AbortSignal) =>
  new Promise<void>((resolve) => {
    const timer = setTimeout(resolve, ms);
    signal.addEventListener("abort", () => (clearTimeout(timer), resolve()), { once: true });
  });

const asApiError = (error: unknown) =>
  error instanceof ApiError ? error : new ApiError("Something went wrong. Please try again.", "server");

/** Polls the cheap health check until the server answers, the budget runs out or the search is replaced. */
async function wakeServer(signal: AbortSignal): Promise<boolean> {
  const deadline = Date.now() + WAKE_BUDGET_MS;
  while (Date.now() < deadline && !signal.aborted) {
    try {
      await checkHealth(signal);
      return true;
    } catch {
      await wait(WAKE_POLL_MS, signal);
    }
  }
  return false;
}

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
      const { signal } = controller;
      setState((s) => ({ ...s, planning: true, waking: false, error: null }));

      const fail = (error: unknown) => {
        if (signal.aborted) return;
        // This search cancelled the previous heatmap if it was still loading, so offer to reload it.
        setState((s) => ({
          ...s,
          planning: false,
          waking: false,
          error: asApiError(error),
          heatmapError: s.plan && !s.heatmap ? "The forecast didn't finish loading." : s.heatmapError,
        }));
      };
      let plan: Plan;
      try {
        plan = await planTrip(trip, signal);
      } catch (error) {
        if (signal.aborted || asApiError(error).kind !== "offline") return fail(error);
        // The server may be asleep or restarting: wait for it once, then send the trip once more.
        setState((s) => ({ ...s, waking: true }));
        if (!(await wakeServer(signal))) return fail(error);
        setState((s) => ({ ...s, waking: false }));
        try {
          plan = await planTrip(trip, signal);
        } catch (retryError) {
          return fail(retryError);
        }
      }
      if (signal.aborted) return;
      setState({ ...EMPTY, plan });
      await loadHeatmap(plan, controller);
    },
    [loadHeatmap],
  );

  const retry = useCallback(() => {
    if (lastTrip.current) void submit(lastTrip.current);
  }, [submit]);

  const retryHeatmap = useCallback(() => {
    if (!state.plan || state.planning) return;
    const controller = (current.current = new AbortController());
    void loadHeatmap(state.plan, controller);
  }, [state.plan, state.planning, loadHeatmap]);

  return { ...state, submit, retry, retryHeatmap };
}
