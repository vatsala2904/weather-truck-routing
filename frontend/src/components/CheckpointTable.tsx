import { Box, Table, TableBody, TableCell, TableContainer, TableHead, TableRow } from "@mui/material";
import { localClock } from "../format";
import { levelInfo } from "../risk";
import type { Checkpoint, Level } from "../types";

export function CheckpointTable({ checkpoints }: { checkpoints: Checkpoint[] }) {
  return (
    <TableContainer sx={{ maxHeight: 300, borderTop: 1, borderColor: "divider" }}>
      <Table
        size="small"
        stickyHeader
        aria-label="Checkpoints"
        sx={{ "& td, & th": { px: { xs: 0.4, sm: 0.75 }, fontSize: { xs: 11.5, sm: 12.5 }, whiteSpace: "nowrap" } }}
      >
        <TableHead>
          <TableRow>
            <TableCell>Mile</TableCell>
            <TableCell>ETA</TableCell>
            <TableCell align="right">Wind</TableCell>
            <TableCell align="right">Rain</TableCell>
            <TableCell align="right">Snow</TableCell>
            <TableCell>Risk</TableCell>
          </TableRow>
        </TableHead>
        <TableBody>
          {checkpoints.map((point) => (
            <TableRow key={point.index}>
              <TableCell>{Math.round(point.mile)}</TableCell>
              <TableCell>
                {localClock(point.eta_local)} {point.eta_zone}
              </TableCell>
              <TableCell align="right">{Math.round(point.wind_mph)}</TableCell>
              <TableCell align="right">{point.rain_in.toFixed(2)}</TableCell>
              <TableCell align="right">{point.snow_in.toFixed(1)}</TableCell>
              <TableCell>
                <RiskBadge level={point.level} />
              </TableCell>
            </TableRow>
          ))}
        </TableBody>
      </Table>
    </TableContainer>
  );
}

export function RiskBadge({ level }: { level: Level }) {
  const { label, color, text } = levelInfo(level);
  return (
    <Box
      component="span"
      sx={{ bgcolor: color, color: text, borderRadius: 1, px: 0.75, py: 0.25, fontSize: 12, fontWeight: 600 }}
    >
      {label}
    </Box>
  );
}
