import { Alert, Box, Button } from "@mui/material";
import { useEffect, useState } from "react";
import type { HeatmapData, HeatmapLayer, Plan } from "../types";
import { ForecastBar } from "./ForecastBar";
import { MapView } from "./MapView";

interface Props {
  plan: Plan | null;
  selectedId: number | null;
  onSelect: (id: number) => void;
  heatmap: HeatmapData | null;
  heatmapError: string | null;
  onRetryHeatmap: () => void;
}

/** Owns the slider hour, so dragging it re-renders only the map area and not the route list. */
export function MapPanel({ plan, selectedId, onSelect, heatmap, heatmapError, onRetryHeatmap }: Props) {
  const [hour, setHour] = useState(0);
  const [layer, setLayer] = useState<HeatmapLayer>("overall");
  useEffect(() => setHour(0), [plan]);
  const frame = heatmap && layer !== "overall" ? heatmap.frames[layer] : null;
  const before = Math.floor(hour);
  const fraction = hour - before;
  const lowOnly = frame?.[before]?.every((value, index) =>
    value * (1 - fraction) + (frame[before + 1]?.[index] ?? value) * fraction < 1,
  );
  const layerNote = lowOnly ? `Low ${layer} risk throughout the corridor at this time.` : undefined;

  return (
    <Box sx={{ position: "relative", height: "100%" }}>
      <MapView plan={plan} selectedId={selectedId} onSelect={onSelect} heatmap={heatmap} hour={hour} layer={layer} />
      {plan && (
        // On narrow screens the map credits wrap to two lines, so the bar sits higher to clear them.
        <Box sx={{ position: "absolute", left: 12, right: 12, bottom: { xs: 60, md: 32 }, mx: "auto", maxWidth: 760 }}>
          {heatmapError ? (
            <Alert
              severity="warning"
              action={
                <Button color="inherit" size="small" onClick={onRetryHeatmap}>
                  Retry forecast
                </Button>
              }
            >
              The forecast map didn't load. {heatmapError} The route comparison is still usable.
            </Alert>
          ) : (
            <ForecastBar plan={plan} loading={!heatmap} hour={hour} onHour={setHour} layer={layer} onLayer={setLayer} layerNote={layerNote} />
          )}
        </Box>
      )}
    </Box>
  );
}
