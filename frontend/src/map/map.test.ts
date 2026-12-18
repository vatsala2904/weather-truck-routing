import { describe, expect, it } from "vitest";
import { localClock } from "../format";
import type { Route } from "../types";
import { pointAtShare, toLineProgress, truckPosition } from "./track";

const route = {
  geometry: [
    [-100, 40],
    [-98, 40],
  ],
  summary: { miles: 100 },
  checkpoints: [
    { mile: 0, eta: "2026-12-15T08:00:00+00:00" },
    { mile: 50, eta: "2026-12-15T09:00:00+00:00" },
    { mile: 100, eta: "2026-12-15T09:30:00+00:00" },
  ],
} as unknown as Route;

describe("truckPosition", () => {
  const at = (time: string) => truckPosition(route, Date.parse(`2026-12-15T${time}:00Z`));
  it("follows checkpoint ETAs, not an average speed", () => {
    expect(at("09:00")![0]).toBeCloseTo(-99);
    expect(at("09:15")![0]).toBeCloseTo(-98.5);
  });
  it("is hidden outside the trip", () => {
    expect(at("07:59")).toBeNull();
    expect(at("09:31")).toBeNull();
  });
});

describe("line helpers", () => {
  it("finds a point by share of distance", () =>
    expect(
      pointAtShare(
        [
          [0, 0],
          [0, 1],
          [0, 4],
        ],
        0.5,
      )[1],
    ).toBeCloseTo(2));
  it("allows for Mercator stretching northern miles", () => {
    expect(
      toLineProgress(
        [
          [0, 0],
          [0, 30],
          [0, 60],
        ],
        [0.5],
      )[0],
    ).toBeLessThan(0.5);
  });
});

describe("localClock", () => {
  it("shows the clock at the checkpoint, whatever the viewer's time zone", () => {
    expect(localClock("2026-12-15T16:18:33-06:00")).toBe("Tue 4:18 PM");
  });
});
