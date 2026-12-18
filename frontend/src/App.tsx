import { Alert, Box, Paper, Skeleton, Stack, Typography } from "@mui/material";
import { Suspense, lazy, useEffect, useState } from "react";
import { RouteList } from "./components/RouteList";
import { TripForm } from "./components/TripForm";
import { useTrip } from "./useTrip";

// The map library is most of the download, so the form is usable before it arrives.
const MapPanel = lazy(() => import("./components/MapPanel").then((m) => ({ default: m.MapPanel })));

export function App() {
  const trip = useTrip();
  const [selectedId, setSelectedId] = useState<number | null>(null);
  const { plan } = trip;

  useEffect(() => setSelectedId(plan ? plan.routes[0]!.id : null), [plan]);

  return (
    <Box sx={{ display: "flex", flexDirection: { xs: "column", md: "row" }, height: { md: "100vh" } }}>
      <Paper
        component="aside"
        square
        elevation={0}
        sx={{ width: { md: 400 }, flexShrink: 0, overflowY: "auto", zIndex: 1, bgcolor: "#f8f4ed", borderRight: "1px solid #ded7ca" }}
      >
        <Box sx={{ px: 2.5, pt: 2.5, pb: 2, bgcolor: "#661d36", color: "#fff5ec", borderBottom: "4px solid #c97956" }}>
          <Typography component="h1" sx={{ fontFamily: "Georgia, serif", fontSize: 34, lineHeight: 1.05, letterSpacing: -1.4 }}>
            Truck route planner
          </Typography>
          <Typography variant="body2" color="text.secondary" sx={{ mt: 0.75 }}>
            Compare truck routes by the weather you’ll meet along the way.
          </Typography>
        </Box>
        <Stack spacing={2.25} sx={{ p: 2.5 }}>
          <TripForm planning={trip.planning} onSubmit={trip.submit} />
          {trip.error && <Alert severity="error">{trip.error}</Alert>}
          {trip.planning && <LoadingRoutes />}
          {plan && <RouteList plan={plan} selectedId={selectedId} onSelect={setSelectedId} />}
        </Stack>
      </Paper>
      <Box component="main" sx={{ flex: { xs: "0 0 auto", md: 1 }, minWidth: 0, height: { xs: "85svh", md: "100%" }, minHeight: { xs: 400, md: 0 } }}>
        <Suspense fallback={<Skeleton variant="rectangular" height="100%" />}>
          <MapPanel
            plan={plan}
            selectedId={selectedId}
            onSelect={setSelectedId}
            heatmap={trip.heatmap}
            heatmapError={trip.heatmapError}
            onRetryHeatmap={trip.retryHeatmap}
          />
        </Suspense>
      </Box>
    </Box>
  );
}

function LoadingRoutes() {
  return (
    <Stack spacing={1.5} role="status" aria-label="Planning routes">
      <Typography variant="body2" color="text.secondary">
        Checking routes and arrival forecasts. A fresh search can take up to a minute.
      </Typography>
      {[0, 1, 2].map((i) => (
        <Skeleton key={i} variant="rounded" height={96} />
      ))}
    </Stack>
  );
}
