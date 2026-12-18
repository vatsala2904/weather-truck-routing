import PauseIcon from "@mui/icons-material/Pause";
import PlayArrowIcon from "@mui/icons-material/PlayArrow";
import {
  Box,
  IconButton,
  LinearProgress,
  Paper,
  Slider,
  Stack,
  ToggleButton,
  ToggleButtonGroup,
  Typography,
} from "@mui/material";
import { useEffect, useRef, useState } from "react";
import { clockInZone } from "../format";
import { LEVELS } from "../risk";
import type { HeatmapLayer, Plan } from "../types";

const MAX_HOUR = 48;
const HOURS_PER_SECOND = 4;
const LAYERS: { value: HeatmapLayer; label: string }[] = [
  { value: "overall", label: "Overall" },
  { value: "wind", label: "Wind" },
  { value: "rain", label: "Rain" },
  { value: "snow", label: "Snow" },
];

interface Props {
  plan: Plan;
  loading: boolean;
  hour: number;
  onHour: (hour: number) => void;
  layer: HeatmapLayer;
  onLayer: (layer: HeatmapLayer) => void;
  layerNote?: string;
}

export function ForecastBar({ plan, loading, hour, onHour, layer, onLayer, layerNote }: Props) {
  const [playing, setPlaying] = useState(false);
  const hourRef = useRef(hour);
  hourRef.current = hour;

  useEffect(() => {
    if (!playing) return;
    let previous = performance.now();
    let frame = requestAnimationFrame(function step(now) {
      const next = hourRef.current + ((now - previous) / 1000) * HOURS_PER_SECOND;
      previous = now;
      onHour(Math.min(next, MAX_HOUR));
      if (next >= MAX_HOUR) setPlaying(false);
      else frame = requestAnimationFrame(step);
    });
    return () => cancelAnimationFrame(frame);
  }, [playing, onHour]);

  useEffect(() => setPlaying(false), [plan]);

  const toggle = () => {
    if (!playing && hour >= MAX_HOUR) onHour(0);
    setPlaying(!playing);
  };
  const clock = clockInZone(Date.parse(plan.departure_utc) + hour * 3_600_000, plan.origin_timezone, plan.routes[0]?.checkpoints[0]?.eta_zone);

  return (
    <Paper elevation={4} sx={{ overflow: "hidden" }}>
      {loading && <LinearProgress aria-label="Loading the weather heatmap" />}
      <Box sx={{ px: 2, pt: 1.25, pb: 1 }}>
        <Stack direction="row" sx={{ alignItems: "center", justifyContent: "space-between", flexWrap: "wrap", gap: 1 }}>
          <Typography variant="body2" sx={{ fontVariantNumeric: "tabular-nums" }}>
            <strong>{clock}</strong> · {Math.floor(hour)} h after departure
          </Typography>
          <ToggleButtonGroup
            exclusive
            size="small"
            color="primary"
            value={layer}
            disabled={loading}
            aria-label="Heatmap layer"
            onChange={(_, value: HeatmapLayer | null) => value && onLayer(value)}
          >
            {LAYERS.map(({ value, label }) => (
              <ToggleButton key={value} value={value} sx={{ py: 0.25, px: 1.25 }}>
                {label}
              </ToggleButton>
            ))}
          </ToggleButtonGroup>
        </Stack>
        <Stack direction="row" spacing={2} sx={{ alignItems: "flex-start", pr: 1.5, "& > button": { mt: -0.5 } }}>
          <IconButton
            onClick={toggle}
            disabled={loading}
            color="primary"
            aria-label={playing ? "Pause forecast" : "Play forecast"}
          >
            {playing ? <PauseIcon /> : <PlayArrowIcon />}
          </IconButton>
          <Slider
            min={0}
            max={MAX_HOUR}
            step={0.25}
            value={hour}
            disabled={loading}
            aria-label="Forecast hour"
            size="small"
            sx={{
              mb: 2.5,
              "& .MuiSlider-markLabel": { fontSize: 12, top: 22 },
              "& .MuiSlider-thumb, & .MuiSlider-track": { transition: "none" },
            }}
            getAriaValueText={() => clock}
            marks={[0, 12, 24, 36, 48].map((value) => ({ value, label: `${value}h` }))}
            onChange={(_, value) => {
              setPlaying(false);
              onHour(value as number);
            }}
          />
        </Stack>
        {layerNote && <Typography variant="caption" color="text.secondary" component="p">{layerNote}</Typography>}
        <Stack direction="row" sx={{ flexWrap: "wrap", columnGap: 1.5 }} aria-label="Risk legend">
          {LEVELS.map(({ level, label, color }) => (
            <Stack key={level} direction="row" spacing={0.5} sx={{ alignItems: "center" }}>
              <Box sx={{ width: 10, height: 10, borderRadius: "2px", bgcolor: color }} />
              <Typography variant="caption">{label}</Typography>
            </Stack>
          ))}
        </Stack>
      </Box>
    </Paper>
  );
}
