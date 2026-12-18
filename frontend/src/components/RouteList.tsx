import { Alert, Link, Stack, Typography } from "@mui/material";
import type { Plan } from "../types";
import { RouteCard } from "./RouteCard";

interface Props {
  plan: Plan;
  selectedId: number | null;
  onSelect: (id: number) => void;
}

const WEATHER_LINKS: Record<string, string> = {
  "Open-Meteo": "https://open-meteo.com/",
  "MET Norway": "https://api.met.no/",
};

export function RouteList({ plan, selectedId, onSelect }: Props) {
  const recommended = plan.routes.find((route) => route.id === plan.recommended_id);
  return (
    <Stack spacing={1.5}>
      <Alert severity={recommended ? "success" : "error"} variant="outlined">
        <Typography variant="subtitle2">{recommended ? `Route ${recommended.id} recommended` : "No route recommended"}</Typography>
        {plan.reason}
      </Alert>
      {plan.routes.map((route) => (
        <RouteCard
          key={route.id}
          route={route}
          recommended={route.id === plan.recommended_id}
          selected={route.id === selectedId}
          onSelect={() => onSelect(route.id)}
        />
      ))}
      <Typography variant="caption" color="text.secondary">
        {plan.routing_note} Driving time only: breaks and traffic aren't included. Wind in mph, rain and snow in inches per hour.
        Weather data by{" "}
        {plan.weather_source.split(" and ").map((name, i) => (
          <span key={name}>
            {i > 0 && " and "}
            <Link href={WEATHER_LINKS[name]} target="_blank" rel="noreferrer">
              {name}
            </Link>
          </span>
        ))}
        .
      </Typography>
    </Stack>
  );
}
