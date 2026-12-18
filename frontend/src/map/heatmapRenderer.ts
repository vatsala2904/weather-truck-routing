import { LEVELS } from "../risk";
import type { HeatmapData, HeatmapLayer } from "../types";

const UPSCALE = 8;
const LUT_STEPS = 100; // colour steps per risk level
const CORNERS = 4;

const rgb = (hex: string) => [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16));

/** Severity (0-5) to RGBA. Each band reaches its own legend colour by the middle of the band. */
function buildColours(): Uint8ClampedArray {
  const colours = new Uint8ClampedArray((5 * LUT_STEPS + 1) * 4);
  for (let i = 0; i <= 5 * LUT_STEPS; i++) {
    const severity = i / LUT_STEPS;
    const position = Math.min(Math.max(severity - 0.5, 0), 4);
    const low = Math.min(Math.floor(position), 3);
    const from = rgb(LEVELS[low]!.color);
    const to = rgb(LEVELS[low + 1]!.color);
    for (let c = 0; c < 3; c++) colours[i * 4 + c] = from[c]! + (to[c]! - from[c]!) * (position - low);
    // Calm weather should read as context, not a green rectangle covering the basemap.
    // Dangerous cells become progressively more assertive while Low remains barely visible.
    colours[i * 4 + 3] = 255 * Math.min(0.05 + severity * 0.13, 0.58);
  }
  return colours;
}
const COLOURS = buildColours();

/**
 * Draws the risk grid to a small canvas, which the map stretches over the corridor.
 *
 * Which cells feed each pixel never changes, so those weights are worked out once. A frame is
 * then a weighted sum and a colour lookup per pixel: no network, no allocation, ~1-3 ms.
 */
export class HeatmapRenderer {
  readonly canvas: HTMLCanvasElement;
  private readonly context: CanvasRenderingContext2D;
  private readonly image: ImageData;
  private readonly corners: Int16Array;
  private readonly weights: Float32Array;
  private readonly coverage: Float32Array;
  private readonly severity: Float32Array;

  constructor(private readonly data: HeatmapData) {
    this.canvas = document.createElement("canvas");
    this.canvas.width = data.cols * UPSCALE;
    this.canvas.height = data.rows * UPSCALE;
    this.context = this.canvas.getContext("2d")!;
    this.image = this.context.createImageData(this.canvas.width, this.canvas.height);
    const pixels = this.canvas.width * this.canvas.height;
    this.corners = new Int16Array(pixels * CORNERS);
    this.weights = new Float32Array(pixels * CORNERS);
    this.coverage = new Float32Array(pixels);
    this.severity = new Float32Array(data.cells.length);
    this.precompute();
  }

  /** hour may be fractional: frames are blended so playback is smooth. */
  draw(hour: number, layer: HeatmapLayer): void {
    this.blendHours(hour, layer);
    const { corners, weights, coverage, severity } = this;
    const out = this.image.data;
    for (let pixel = 0, i = 0; pixel < coverage.length; pixel++, i += CORNERS) {
      if (coverage[pixel] === 0) continue;
      const value =
        severity[corners[i]!]! * weights[i]! +
        severity[corners[i + 1]!]! * weights[i + 1]! +
        severity[corners[i + 2]!]! * weights[i + 2]! +
        severity[corners[i + 3]!]! * weights[i + 3]!;
      const colour = Math.min(Math.round(value * LUT_STEPS), 5 * LUT_STEPS) * 4;
      out[i] = COLOURS[colour]!;
      out[i + 1] = COLOURS[colour + 1]!;
      out[i + 2] = COLOURS[colour + 2]!;
      out[i + 3] = COLOURS[colour + 3]! * coverage[pixel]!;
    }
    this.context.putImageData(this.image, 0, 0);
  }

  private blendHours(hour: number, layer: HeatmapLayer): void {
    const { frames, hours } = this.data;
    const before = Math.min(Math.floor(hour), hours);
    const after = Math.min(before + 1, hours);
    const t = hour - before;
    const conditions = layer === "overall" ? (["wind", "rain", "snow"] as const) : ([layer] as const);
    this.severity.fill(0);
    for (const condition of conditions) {
      const a = frames[condition][before]!;
      const b = frames[condition][after]!;
      for (let i = 0; i < a.length; i++) {
        this.severity[i] = Math.max(this.severity[i]!, a[i]! + (b[i]! - a[i]!) * t);
      }
    }
  }

  private precompute(): void {
    const { rows, cols, cells } = this.data;
    const forecastAt = new Int16Array(rows * cols).fill(-1);
    cells.forEach((grid, i) => (forecastAt[grid] = i));
    const smooth = (t: number) => t * t * (3 - 2 * t);
    for (let y = 0; y < this.canvas.height; y++) {
      for (let x = 0; x < this.canvas.width; x++) {
        const pixel = y * this.canvas.width + x;
        const gx = (x + 0.5) / UPSCALE - 0.5;
        const gy = (y + 0.5) / UPSCALE - 0.5;
        const col = Math.floor(gx);
        const row = Math.floor(gy);
        const fx = smooth(gx - col);
        const fy = smooth(gy - row);
        let total = 0;
        for (let k = 0; k < CORNERS; k++) {
          const c = col + (k & 1);
          const r = row + (k >> 1);
          const cell = c < 0 || r < 0 || c >= cols || r >= rows ? -1 : forecastAt[r * cols + c]!;
          if (cell < 0) continue;
          const weight = (k & 1 ? fx : 1 - fx) * (k >> 1 ? fy : 1 - fy);
          this.corners[pixel * CORNERS + k] = cell;
          this.weights[pixel * CORNERS + k] = weight;
          total += weight;
        }
        // Outside the corridor there is no forecast: fade out instead of inventing values.
        this.coverage[pixel] = total;
        if (total > 0) for (let k = 0; k < CORNERS; k++) this.weights[pixel * CORNERS + k]! /= total;
      }
    }
  }
}
