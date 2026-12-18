import { Box, Button, ButtonBase, Chip, Collapse, Paper, Stack, Typography } from "@mui/material";
import { useState } from "react";
import { duration, localClock, miles } from "../format";
import { levelInfo } from "../risk";
import type { Route } from "../types";
import { CheckpointTable } from "./CheckpointTable";

interface Props {
  route: Route;
  recommended: boolean;
  selected: boolean;
  onSelect: () => void;
}

export function RouteCard({ route, recommended, selected, onSelect }: Props) {
  const [showCheckpoints, setShowCheckpoints] = useState(false);
  const { summary } = route;
  const last = route.checkpoints[route.checkpoints.length - 1]!;
  return (
    <Paper
      variant="outlined"
      sx={{
        overflow: "hidden",
        bgcolor: selected ? "#eef4f3" : "#fffdf9",
        borderColor: selected ? "primary.main" : "#d9ddd8",
        borderWidth: selected ? 2 : 1,
        boxShadow: selected ? "0 5px 18px rgba(11,74,89,.12)" : "none",
        transition: "border-color .15s, box-shadow .15s",
      }}
    >
      <ButtonBase onClick={onSelect} aria-pressed={selected} sx={{ display: "block", width: "100%", textAlign: "left", p: 1.5 }}>
        <Stack direction="row" spacing={1} sx={{ alignItems: "center", justifyContent: "space-between" }}>
          <Typography variant="subtitle2" component="h2">
            Route {route.id}
          </Typography>
          {recommended && <Chip label="Recommended" color="success" size="small" />}
        </Stack>
        <Typography variant="body2" sx={{ my: 0.5 }}>
          <strong>{duration(summary.duration_s)}</strong> · {miles(summary.miles)} · arrives {localClock(summary.arrival)}{" "}
          {last.eta_zone}
        </Typography>
        <Typography variant="caption" color="text.secondary">
          Worst forecast risk: {levelInfo(summary.worst_level).label}
        </Typography>
      </ButtonBase>
      {selected && <Button size="small" fullWidth onClick={() => setShowCheckpoints(!showCheckpoints)} aria-expanded={showCheckpoints}>
        {showCheckpoints ? "Hide checkpoint details" : "View checkpoint details"}
      </Button>}
      <Collapse in={showCheckpoints && selected} unmountOnExit>
        <Box sx={{ px: 1.5 }}>
          <Typography variant="caption" color="text.secondary" component="p">
            Provider road labels: {route.name}. SH means State Highway and NH means National Highway.
          </Typography>
          <RiskBar route={route} />
        </Box>
        <CheckpointTable checkpoints={route.checkpoints} />
      </Collapse>
    </Paper>
  );
}

/** The route from start to finish, coloured by the risk along each stretch. */
function RiskBar({ route }: { route: Route }) {
  const points = route.checkpoints;
  const worst = levelInfo(route.summary.worst_level);
  return (
    <Box
      role="img"
      aria-label={`Risk from start to finish. Worst level: ${worst.label}`}
      sx={{ display: "flex", height: 8, borderRadius: 1, overflow: "hidden", my: 0.75 }}
    >
      {points.map((point, i) => {
        const start = i === 0 ? 0 : (points[i - 1]!.mile + point.mile) / 2;
        const end = i === points.length - 1 ? point.mile : (point.mile + points[i + 1]!.mile) / 2;
        return <Box key={point.index} sx={{ flexGrow: end - start, bgcolor: levelInfo(point.level).color }} />;
      })}
    </Box>
  );
}
