import { Alert, AlertTitle, Button, Stack } from "@mui/material";
import type { ApiError, ErrorKind } from "../api";

interface Props {
  error: ApiError;
  onRetry: () => void;
  onSample: () => void;
}

/** Each kind of failure gets a title, a reason and the next step that actually helps. */
const COPY: Record<ErrorKind, { title: string; hint: string; retry: boolean; sample: boolean }> = {
  input: { title: "Please check the trip details", hint: "Fix the field above and search again.", retry: false, sample: false },
  no_route: {
    title: "No road route between these places",
    hint: "They may be separated by sea, or one point may be off the road network. Try nearby towns.",
    retry: false,
    sample: true,
  },
  forecast_range: {
    title: "This trip runs past the forecast",
    hint: "Forecasts reach about 10 days ahead. Choose an earlier departure or a shorter trip.",
    retry: false,
    sample: false,
  },
  busy: {
    title: "A free data service is busy",
    hint: "Routes and forecasts come from free public services that limit how often they answer.",
    retry: true,
    sample: true,
  },
  offline: {
    title: "Can't reach the server",
    hint: "It may be restarting. Check your connection, then try again.",
    retry: true,
    sample: false,
  },
  server: { title: "Something went wrong", hint: "Please try again.", retry: true, sample: true },
};

export function ErrorCard({ error, onRetry, onSample }: Props) {
  const copy = COPY[error.kind];
  return (
    <Alert severity={error.kind === "input" ? "warning" : "error"} variant="outlined" role="alert">
      <AlertTitle>{copy.title}</AlertTitle>
      {error.message} {copy.hint}
      {(copy.retry || copy.sample) && (
        <Stack direction="row" spacing={1} sx={{ mt: 1.25 }}>
          {copy.retry && (
            <Button size="small" variant="contained" onClick={onRetry}>
              Try again
            </Button>
          )}
          {copy.sample && (
            <Button size="small" variant="outlined" onClick={onSample}>
              Try a sample trip
            </Button>
          )}
        </Stack>
      )}
    </Alert>
  );
}
