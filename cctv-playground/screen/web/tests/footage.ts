/**
 * Footage for the browser tests, with no dataset video: the server's sample has none, so a test stands in for the
 * media facts of the session and answers the media route itself. The clip it serves is made by ffmpeg under
 * .test-data (git-ignored, never committed): a grey ramp whose brightness gives its own time.
 */
import { execFileSync } from "node:child_process";
import { existsSync, mkdirSync, readFileSync } from "node:fs";
import path from "node:path";
import type { Page } from "@playwright/test";

export type Facts = { ok: boolean; reason: string | null; start?: number | null; own?: boolean };

/** The session's model says what the card's still and clip are; everything else comes from the server. */
export async function mediaFacts(page: Page, card: string, still: Facts, clip: Facts & { from?: number; to?: number | null }) {
  await page.route("**/api/session**", async (route) => {
    if (route.request().method() !== "GET") return route.fallback();
    const response = await route.fetch();
    const body = await response.json();
    const c = body.model.cards.find((x: { id: string }) => x.id === card);
    Object.assign(c.media.still, still);
    Object.assign(c.media.clip, clip);
    await route.fulfill({ response, json: body });
  });
}

const FOLDER = path.resolve(import.meta.dirname, "../.test-data/video");

/** True when ffmpeg can be run here. The tests that need a clip that really plays are skipped without it. */
export function haveFfmpeg(): boolean {
  try { execFileSync("ffmpeg", ["-version"], { stdio: "ignore" }); return true; } catch { return false; }
}

/**
 * A grey clip of `seconds` at 10 pictures a second, 160x90, h264, a key picture every second. Its brightness rises
 * by 3 steps a second (Y = 16 + 3t), so the time of a picture can be read back from it: see `timeOfGrey`.
 */
export function rampClip(seconds = 60): Buffer {
  const file = path.join(FOLDER, `ramp-${seconds}.mp4`);
  if (!existsSync(file)) {
    mkdirSync(FOLDER, { recursive: true });
    execFileSync("ffmpeg", [
      "-hide_banner", "-loglevel", "error", "-y",
      "-f", "lavfi", "-i", `color=c=black:s=160x90:r=10:d=${seconds}`,
      "-vf", "geq=lum='16+3*T':cb=128:cr=128",
      "-c:v", "libx264", "-pix_fmt", "yuv420p", "-g", "10", "-movflags", "+faststart", file,
    ], { stdio: "ignore" });
  }
  return readFileSync(file);
}

/** The clip time of a picture of the ramp, from the grey of its middle (0 to 255). */
export const timeOfGrey = (grey: number) => ((grey * 219) / 255) / 3;

/** Answer the media route with the ramp, in ranges as the real server does. */
export async function serveRamp(page: Page, seconds = 60, only: (url: string) => boolean = () => true) {
  const clip = rampClip(seconds);
  await page.route("**/api/media/**", async (route) => {
    if (!only(route.request().url())) return route.fallback();
    const range = route.request().headers()["range"];
    const match = range ? /bytes=(\d+)-(\d*)/.exec(range) : null;
    if (!match) return route.fulfill({ status: 200, contentType: "video/mp4", headers: { "accept-ranges": "bytes" }, body: clip });
    const from = Number(match[1]);
    const to = match[2] ? Math.min(Number(match[2]), clip.length - 1) : clip.length - 1;
    await route.fulfill({
      status: 206, contentType: "video/mp4", body: clip.subarray(from, to + 1),
      headers: { "accept-ranges": "bytes", "content-range": `bytes ${from}-${to}/${clip.length}` },
    });
  });
}
