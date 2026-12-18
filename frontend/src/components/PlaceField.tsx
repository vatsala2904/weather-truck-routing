import { Autocomplete, TextField } from "@mui/material";
import { useEffect, useState } from "react";
import { searchPlaces } from "../api";
import type { Place } from "../types";

interface Props {
  label: string;
  value: Place | null;
  onChange: (place: Place | null) => void;
}

const DEBOUNCE_MS = 250;

export function PlaceField({ label, value, onChange }: Props) {
  const [input, setInput] = useState(value?.label ?? "");
  const [options, setOptions] = useState<Place[]>([]);
  const [status, setStatus] = useState<"idle" | "loading" | "failed">("idle");

  useEffect(() => {
    const query = input.trim();
    if (query.length < 2 || query === value?.label) {
      setOptions([]);
      setStatus("idle");
      return;
    }
    const controller = new AbortController();
    setStatus("loading");
    const timer = setTimeout(() => {
      searchPlaces(query, controller.signal)
        .then((places) => {
          setOptions(places);
          setStatus("idle");
        })
        .catch(() => {
          if (!controller.signal.aborted) setStatus("failed");
        });
    }, DEBOUNCE_MS);
    return () => {
      clearTimeout(timer);
      controller.abort();
    };
  }, [input, value]);

  return (
    <Autocomplete
      options={options}
      value={value}
      inputValue={input}
      onChange={(_, place) => onChange(place)}
      onInputChange={(_, text) => setInput(text)}
      getOptionLabel={(place) => place.label}
      isOptionEqualToValue={(a, b) => a.label === b.label}
      filterOptions={(all) => all}
      loading={status === "loading"}
      noOptionsText={
        status === "failed"
          ? "Place search isn't responding. Try again."
          : input.trim().length < 2
            ? "Type a city or address"
            : "No places found"
      }
      size="small"
      renderInput={(params) => <TextField {...params} label={label} required placeholder="City or address" />}
    />
  );
}
