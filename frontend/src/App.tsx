import { Alert, Box, Paper, Skeleton, Stack, Typography } from "@mui/material";
import { Suspense, lazy, useEffect, useState } from "react";
import { ErrorCard } from "./components/ErrorCard";
import { RouteList } from "./components/RouteList";
import { SAMPLE_TRIP, TripForm } from "./components/TripForm";
import { checkHealth } from "./api";
import { useTrip } from "./useTrip";

// The map library is most of the download, so the form is usable before it arrives.
const MapPanel = lazy(() => import("./components/MapPanel").then((m) => ({ default: m.MapPanel })));

export function App() {
  const trip = useTrip();
  const [selectedId, setSelectedId] = useState<number | null>(null);
  const [form, setForm] = useState(() => ({ key: 0, initial: SAMPLE_TRIP() }));
  const { plan } = trip;

  const trySample = () => {
    const sample = SAMPLE_TRIP();
    setForm((f) => ({ key: f.key + 1, initial: sample }));
    void trip.submit(sample);
  };

  useEffect(() => setSelectedId(plan ? plan.routes[0]!.id : null), [plan]);

  // The deployed commit, so anyone can tell from the page which release they are looking at.
  const [revision, setRevision] = useState<string | null>(null);
  useEffect(() => {
    const controller = new AbortController();
    checkHealth(controller.signal).then((h) => setRevision(h.revision), () => undefined);
    return () => controller.abort();
  }, []);

  return (
    <Box sx={{ display: "flex", flexDirection: { xs: "column", md: "row" }, height: { md: "100vh" } }}>
      <Paper
        component="aside"
        square
        elevation={0}
        sx={{ width: { md: 400 }, flexShrink: 0, overflowY: "auto", zIndex: 1, bgcolor: "#f8f4ed", borderRight: "1px solid #ded7ca" }}
      >
        <Box sx={{ px: 2.5, pt: 2.5, pb: 2, bgcolor: "#082f3a", color: "#f4f1ea" }}>
          <Typography component="h1" sx={{ fontFamily: "Georgia, serif", fontSize: 34, lineHeight: 1.05, letterSpacing: -1.4 }}>
            Truck route planner
          </Typography>
          <Typography variant="body2" sx={{ mt: 0.75, opacity: 0.8 }}>
            Compare truck routes by the weather you’ll meet along the way.
          </Typography>
        </Box>
        <Stack spacing={2.25} sx={{ p: 2.5 }}>
          <TripForm key={form.key} initial={form.initial} planning={trip.planning} onSubmit={trip.submit} />
          {trip.error && <ErrorCard error={trip.error} onRetry={trip.retry} onSample={trySample} />}
          {trip.planning && <LoadingRoutes waking={trip.waking} hasResult={!!plan} />}
          {plan && (
            // The last good result stays usable, dimmed, while a newer search runs.
            <Box sx={{ opacity: trip.planning ? 0.55 : 1, transition: "opacity .2s" }} aria-busy={trip.planning}>
              <RouteList plan={plan} selectedId={selectedId} onSelect={setSelectedId} />
            </Box>
          )}
        </Stack>
        {revision && (
          <Typography variant="caption" component="p" color="text.secondary" sx={{ px: 2.5, pb: 2 }}>
            Version {revision}
          </Typography>
        )}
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

function LoadingRoutes({ waking, hasResult }: { waking: boolean; hasResult: boolean }) {
  return (
    <Stack spacing={1.5} role="status" aria-label="Planning routes">
      {waking ? (
        <Alert severity="info" variant="outlined">
          Waking up the server. Free hosting sleeps when nobody is using it, so this can take up to a minute.
        </Alert>
      ) : (
        <Typography variant="body2" color="text.secondary">
          Checking routes and the forecast at each checkpoint. This usually takes 5 to 20 seconds.
        </Typography>
      )}
      {!hasResult && [0, 1, 2].map((i) => <Skeleton key={i} variant="rounded" height={96} />)}
    </Stack>
  );
}
