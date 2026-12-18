import { useCallback, useRef, useState } from "react";
import { fetchHeatmap, planTrip } from "./api";
import type { HeatmapData, Plan, TripRequest } from "./types";

interface TripState {
  plan: Plan | null;
  planning: boolean;
  error: string | null;
  heatmap: HeatmapData | null;
  heatmapError: string | null;
}
const EMPTY: TripState = { plan: null, planning: false, error: null, heatmap: null, heatmapError: null };

/** Plans a trip, then loads its heatmap. Routes appear first, and a newer request always wins. */
export function useTrip() {
  const [state, setState] = useState<TripState>(EMPTY);
  const current = useRef<AbortController | null>(null);

  const loadHeatmap = useCallback(async (plan: Plan, controller: AbortController) => {
    setState((s) => ({ ...s, heatmapError: null }));
    try {
      const heatmap = await fetchHeatmap(plan, controller.signal);
      if (!controller.signal.aborted) setState((s) => ({ ...s, heatmap }));
    } catch (error) {
      if (!controller.signal.aborted) setState((s) => ({ ...s, heatmapError: (error as Error).message }));
    }
  }, []);

  const submit = useCallback(
    async (trip: TripRequest) => {
      current.current?.abort();
      const controller = (current.current = new AbortController());
      setState({ ...EMPTY, planning: true });
      try {
        const plan = await planTrip(trip, controller.signal);
        if (controller.signal.aborted) return;
        setState({ ...EMPTY, plan });
        await loadHeatmap(plan, controller);
      } catch (error) {
        if (!controller.signal.aborted) setState({ ...EMPTY, error: (error as Error).message });
      }
    },
    [loadHeatmap],
  );

  const retryHeatmap = useCallback(() => {
    if (state.plan && current.current) void loadHeatmap(state.plan, current.current);
  }, [state.plan, loadHeatmap]);

  return { ...state, submit, retryHeatmap };
}
