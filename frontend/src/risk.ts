import type { Level, LevelName } from "./types";

export const LEVELS: { level: Level; name: LevelName; label: string; color: string; text: string }[] = [
  { level: 0, name: "LOW", label: "Low", color: "#3a9d6a", text: "#fff" },
  { level: 1, name: "MODERATE", label: "Moderate", color: "#f0c22e", text: "#2b2300" },
  { level: 2, name: "HIGH", label: "High", color: "#ee7a1f", text: "#2b1200" },
  { level: 3, name: "SEVERE", label: "Severe", color: "#cf2f2f", text: "#fff" },
  { level: 4, name: "NO_TRAVEL", label: "No Travel", color: "#5c1a72", text: "#fff" },
];

export const levelInfo = (level: Level) => LEVELS[level]!;
