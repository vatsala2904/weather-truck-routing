export function duration(seconds: number): string {
  const minutes = Math.round(seconds / 60);
  const hours = Math.floor(minutes / 60);
  return hours ? `${hours} h ${minutes % 60} min` : `${minutes} min`;
}

export function miles(value: number): string {
  const rounded = Math.round(value);
  return `${rounded.toLocaleString("en-US")} ${rounded === 1 ? "mile" : "miles"}`;
}

const CLOCK: Intl.DateTimeFormatOptions = { weekday: "short", hour: "numeric", minute: "2-digit" };

/** Format an ISO time by the clock at that place ("2026-12-15T16:18:00-06:00" -> "Tue 4:18 PM"),
 *  never by the viewer's own time zone. */
export function localClock(iso: string): string {
  return new Date(`${iso.slice(0, 19)}Z`).toLocaleString("en-US", { ...CLOCK, timeZone: "UTC" });
}

/** Clock at a place. Browsers write some zones as "GMT+5:30"; `zoneName` ("IST") replaces that. */
export const clockInZone = (epochMs: number, timeZone: string, zoneName?: string) => {
  const text = new Date(epochMs).toLocaleString("en-US", { ...CLOCK, timeZone, timeZoneName: "short" });
  return zoneName ? text.replace(/GMT[+-][\d:]+$/, zoneName) : text;
};

export function tomorrowMorning(): string {
  const date = new Date(Date.now() + 24 * 3600 * 1000);
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}T08:00`;
}
