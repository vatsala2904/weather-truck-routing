import { Button, FormLabel, InputAdornment, Stack, TextField, ToggleButton, ToggleButtonGroup } from "@mui/material";
import { useState, type FormEvent } from "react";
import { tomorrowMorning } from "../format";
import type { Place, TripRequest } from "../types";
import { PlaceField } from "./PlaceField";

const MAX_LOAD_LB = 48_000;
const INTERVALS = [10, 25, 50];

interface Props {
  planning: boolean;
  onSubmit: (trip: TripRequest) => void;
}

export function TripForm({ planning, onSubmit }: Props) {
  const [origin, setOrigin] = useState<Place | null>({ label: "Chicago, Illinois, US", lat: 41.8756, lon: -87.6244 });
  const [destination, setDestination] = useState<Place | null>({ label: "Detroit, Michigan, US", lat: 42.3314, lon: -83.0458 });
  const [departure, setDeparture] = useState(tomorrowMorning);
  const [load, setLoad] = useState("42000");
  const [interval, setInterval] = useState(10);

  const loadLb = Number(load);
  const loadValid = load !== "" && Number.isInteger(loadLb) && loadLb >= 0 && loadLb <= MAX_LOAD_LB;
  const ready = origin && destination && departure && loadValid;

  const submit = (event: FormEvent) => {
    event.preventDefault();
    if (ready) onSubmit({ origin, destination, departure, load_lb: loadLb, interval });
  };

  return (
    <Stack component="form" spacing={2} onSubmit={submit} noValidate>
      <PlaceField label="Origin" value={origin} onChange={setOrigin} />
      <PlaceField label="Destination" value={destination} onChange={setDestination} />
      <TextField
        label="Departure"
        type="datetime-local"
        size="small"
        required
        value={departure}
        onChange={(e) => setDeparture(e.target.value)}
        helperText="Local time at the origin, up to 10 days ahead"
        slotProps={{ inputLabel: { shrink: true } }}
      />
      <TextField
        label="Load weight"
        type="number"
        size="small"
        required
        value={load}
        onChange={(e) => setLoad(e.target.value)}
        error={!loadValid}
        helperText={loadValid ? "Over 30,000 lb and 40,000 lb, wind limits get stricter" : "Enter 0 to 48,000 lb"}
        slotProps={{
          input: { endAdornment: <InputAdornment position="end">lb</InputAdornment> },
          htmlInput: { min: 0, max: MAX_LOAD_LB, step: 1000 },
        }}
      />
      <Stack direction="row" sx={{ alignItems: "center", justifyContent: "space-between" }}>
        <FormLabel id="interval-label">Check weather every</FormLabel>
        <ToggleButtonGroup
          exclusive
          size="small"
          color="primary"
          value={interval}
          aria-labelledby="interval-label"
          onChange={(_, value: number | null) => value && setInterval(value)}
        >
          {INTERVALS.map((miles) => (
            <ToggleButton key={miles} value={miles} sx={{ px: 1.5 }}>
              {miles} miles
            </ToggleButton>
          ))}
        </ToggleButtonGroup>
      </Stack>
      <Button type="submit" variant="contained" size="large" disabled={!ready || planning} loading={planning}>
        Find safest route
      </Button>
    </Stack>
  );
}
