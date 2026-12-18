import type { Route } from "../types";

/** Where the truck is at a given time, or null before departure / after arrival. */
export function truckPosition(route: Route, epochMs: number): [number, number] | null {
  const points = route.checkpoints;
  const next = points.findIndex((p) => Date.parse(p.eta) >= epochMs);
  if (next < 0) return null;
  if (next === 0) return Date.parse(points[0]!.eta) === epochMs ? route.geometry[0]! : null;
  const a = points[next - 1]!;
  const b = points[next]!;
  const t = (epochMs - Date.parse(a.eta)) / (Date.parse(b.eta) - Date.parse(a.eta));
  return pointAtShare(route.geometry, (a.mile + (b.mile - a.mile) * t) / route.summary.miles);
}

/** Lengths in Web Mercator, matching how MapLibre measures line-progress. */
function mercator([lon, lat]: [number, number]): [number, number] {
  return [lon, (Math.log(Math.tan(Math.PI / 4 + (lat * Math.PI) / 360)) * 180) / Math.PI];
}

/** The point a given share (0-1) of the way along a line, by real distance. */
export function pointAtShare(line: [number, number][], share: number): [number, number] {
  const lengths = line.slice(1).map((p, i) => distance(line[i]!, p));
  let remaining = lengths.reduce((a, b) => a + b, 0) * Math.min(Math.max(share, 0), 1);
  for (let i = 0; i < lengths.length; i++) {
    if (remaining <= lengths[i]! && lengths[i]! > 0) {
      const t = remaining / lengths[i]!;
      const [a, b] = [line[i]!, line[i + 1]!];
      return [a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t];
    }
    remaining -= lengths[i]!;
  }
  return line[line.length - 1]!;
}

function distance(a: [number, number], b: [number, number]): number {
  const squeeze = Math.cos(((a[1] + b[1]) * Math.PI) / 360);
  return Math.hypot((b[0] - a[0]) * squeeze, b[1] - a[1]);
}

/** Convert shares of real distance into shares of on-screen (Mercator) length. */
export function toLineProgress(line: [number, number][], shares: number[]): number[] {
  const real = [0];
  const drawn = [0];
  for (let i = 1; i < line.length; i++) {
    const [a, b] = [line[i - 1]!, line[i]!];
    const [ma, mb] = [mercator(a), mercator(b)];
    real.push(real[i - 1]! + distance(a, b));
    drawn.push(drawn[i - 1]! + Math.hypot(mb[0] - ma[0], mb[1] - ma[1]));
  }
  const last = line.length - 1;
  return shares.map((share) => {
    const target = share * real[last]!;
    const i = Math.max(
      1,
      real.findIndex((length) => length >= target),
    );
    const span = real[i]! - real[i - 1]!;
    const t = span ? (target - real[i - 1]!) / span : 0;
    return (drawn[i - 1]! + (drawn[i]! - drawn[i - 1]!) * t) / drawn[last]!;
  });
}
