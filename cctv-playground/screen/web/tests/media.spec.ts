/**
 * Addition 1, items 1 to 4: the pictures on a card. No dataset footage: the server's sample has none, so the tests
 * stand in for the session's media facts and answer the media route themselves, with a tiny clip made by ffmpeg
 * under .test-data (never committed) or with bytes that are no picture at all.
 */
import AxeBuilder from "@axe-core/playwright";
import { expect, test, type Page } from "@playwright/test";
import { checkOverlap } from "./overlap";
import { checkScroll } from "./scroll";
import { sizesFrom } from "./sizes";
import { haveFfmpeg, mediaFacts, serveRamp, timeOfGrey } from "./footage";
import { fresh } from "./session";
import { ready } from "./states";

const MISSING = "No image. The video file of this camera is not on this machine. Everything else on the card is from the run files.";
const HIDDEN = "Camera images are hidden. Switch Images on in the header to see them.";
const UNPLAYABLE = "No image. The file is on this machine, but it is outside the project folder or in a format a browser cannot play. Everything else on the card is from the run files.";

const panel = (page: Page) => page.locator("article.detail");

async function go(page: Page, path: string) {
  await fresh(page, { run: new URL(path, "http://x").searchParams.get("run") ?? undefined });
  await page.goto(path);
  await ready(page);
  // a narrow window shows an open card alone on the stage
  await page.waitForSelector(new URL(path, "http://x").searchParams.get("open") ? "article.detail" : "section.board");
}

test.describe("item 4: the placeholder says why", () => {
  test("a file outside the project or in a format a browser cannot play has its own sentence", async ({ page }) => {
    await mediaFacts(page, "A-009", { ok: false, reason: "unplayable" }, { ok: false, reason: "unplayable" });
    await go(page, "/?t=13:59:55&open=A-009#/inbox");
    await expect(panel(page).locator(".figs .ph")).toHaveText([UNPLAYABLE, UNPLAYABLE]);
  });

  test("a file the server sends that the browser cannot show is unplayable; one the server cannot find is missing", async ({ page }) => {
    await mediaFacts(page, "A-009", { ok: true, reason: null }, { ok: false, reason: "missing" });
    await page.route("**/api/media/**", (route) => route.fulfill({ status: 200, contentType: "image/png", body: Buffer.from("not a picture") }));
    await go(page, "/?t=13:59:55&open=A-009#/inbox");
    await expect(panel(page).locator(".figs .ph")).toHaveText([UNPLAYABLE, MISSING]);

    await page.unroute("**/api/media/**");
    await page.route("**/api/media/**", (route) => route.fulfill({ status: 404, json: { reason: "missing" } }));
    await page.reload();
    await ready(page);
    await expect(panel(page).locator(".figs .ph")).toHaveText([MISSING, MISSING]);
  });
});

/** The grey of the middle of what a video or a picture shows now, 0 to 255. */
async function greyOf(page: Page, selector: string): Promise<number> {
  return page.locator(selector).first().evaluate((el: HTMLVideoElement | HTMLImageElement) => {
    const w = el instanceof HTMLVideoElement ? el.videoWidth : el.naturalWidth;
    const h = el instanceof HTMLVideoElement ? el.videoHeight : el.naturalHeight;
    const canvas = document.createElement("canvas");
    canvas.width = w; canvas.height = h;
    const g = canvas.getContext("2d")!;
    g.drawImage(el, 0, 0);
    return g.getImageData(Math.floor(w / 2), Math.floor(h / 2), 1, 1).data[0];
  });
}

/** Waits until the video has a picture to show and is not moving to another. */
async function settled(page: Page, selector: string) {
  await expect.poll(() => page.locator(selector).first().evaluate((v: HTMLVideoElement) => v.readyState >= 2 && !v.seeking)).toBe(true);
}

test.describe("item 1: a clip shows a real picture before Play", () => {
  test.skip(!haveFfmpeg(), "ffmpeg makes the test clip");
  // A-009: the camera flagged at 13:58:50 (530 s into the run)
  const FLAGGED = 530;

  test("the picture of the alert's moment, paused", async ({ page }) => {
    await mediaFacts(page, "A-009", { ok: false, reason: "missing" }, { ok: true, reason: null, start: FLAGGED - 20 });
    await serveRamp(page, 60);
    await go(page, "/?t=13:59:55&open=A-009#/inbox");
    const video = "article.detail .figs video";
    await expect(page.locator(video)).toHaveAttribute("preload", "metadata");
    await settled(page, video);
    const state = await page.locator(video).evaluate((v: HTMLVideoElement) => ({ t: v.currentTime, paused: v.paused, muted: v.muted }));
    expect(state.t).toBeCloseTo(20, 1);
    expect(state.paused).toBe(true);
    expect(state.muted).toBe(true);
    expect(timeOfGrey(await greyOf(page, video))).toBeGreaterThan(18.5);
    expect(timeOfGrey(await greyOf(page, video))).toBeLessThan(21.5);
    // nothing plays by itself
    await page.waitForTimeout(600);
    expect(await page.locator(video).evaluate((v: HTMLVideoElement) => v.paused && Math.abs(v.currentTime - 20) < 0.05)).toBe(true);
  });

  test("the first picture when the moment is not inside the clip", async ({ page }) => {
    // the clip begins 5 s after the moment
    await mediaFacts(page, "A-009", { ok: false, reason: "missing" }, { ok: true, reason: null, start: FLAGGED + 5 });
    await serveRamp(page, 60);
    await go(page, "/?t=13:59:55&open=A-009#/inbox");
    const video = "article.detail .figs video";
    await settled(page, video);
    expect(await page.locator(video).evaluate((v: HTMLVideoElement) => v.currentTime)).toBe(0);
    expect(timeOfGrey(await greyOf(page, video))).toBeLessThan(1.5);
  });

  test("the first picture when the moment is after the clip's end", async ({ page }) => {
    await mediaFacts(page, "A-009", { ok: false, reason: "missing" }, { ok: true, reason: null, start: FLAGGED - 90 });
    await serveRamp(page, 60);
    await go(page, "/?t=13:59:55&open=A-009#/inbox");
    const video = "article.detail .figs video";
    await settled(page, video);
    expect(await page.locator(video).evaluate((v: HTMLVideoElement) => v.currentTime)).toBe(0);
  });
});

test.describe("item 2: no still, a clip: a frame of the clip takes the still's place", () => {
  test.skip(!haveFfmpeg(), "ffmpeg makes the test clip");
  const FLAGGED = 530;   // A-009: 13:58:50
  const still = "article.detail .figs figure:first-child";

  test("the frame at the time the camera flagged, with a line that says so", async ({ page }) => {
    await mediaFacts(page, "A-009", { ok: false, reason: "missing" }, { ok: true, reason: null, start: FLAGGED - 20 });
    await serveRamp(page, 60);
    await go(page, "/?t=13:59:55&open=A-009#/inbox");
    const img = page.locator(`${still} img`);
    await expect(img).toHaveAttribute("alt", "CAM-05 at 13:58:50, the place the camera flagged, a frame from the clip");
    await expect(img).toHaveAttribute("src", /^blob:/);
    await expect(page.locator(`${still} .frame-note`)).toHaveText("A frame from the clip at 13:58:50.");
    await expect.poll(() => img.evaluate((el: HTMLImageElement) => el.naturalWidth)).toBe(160);
    const t = timeOfGrey(await greyOf(page, `${still} img`));
    expect(t).toBeGreaterThan(18.5);
    expect(t).toBeLessThan(21.5);
    await expect(page.locator(`${still} .ph`)).toHaveCount(0);
    await expect(page.locator(`${still} figcaption`)).toHaveText(/^The camera saw \(object hint\)\./);
  });

  test("the clip's first picture when it starts after that time, and the line says which", async ({ page }) => {
    await mediaFacts(page, "A-009", { ok: false, reason: "missing" }, { ok: true, reason: null, start: FLAGGED + 5 });
    await serveRamp(page, 60);
    await go(page, "/?t=13:59:55&open=A-009#/inbox");
    await expect(page.locator(`${still} .frame-note`)).toHaveText("A frame from the clip at 13:58:55, its first picture.");
    await expect(page.locator(`${still} img`)).toHaveAttribute("alt", "A frame from the clip at 13:58:55, its first picture.");
    expect(timeOfGrey(await greyOf(page, `${still} img`))).toBeLessThan(1.5);
  });

  test("a clip that cannot be played leaves the still's own words", async ({ page }) => {
    await mediaFacts(page, "A-009", { ok: false, reason: "missing" }, { ok: true, reason: null, start: FLAGGED - 20 });
    await page.route("**/api/media/**", (route) => route.fulfill({ status: 200, contentType: "video/mp4", body: Buffer.from("not a clip") }));
    await go(page, "/?t=13:59:55&open=A-009#/inbox");
    await expect(page.locator(`${still} .ph`)).toHaveText(MISSING);
    await expect(page.locator("article.detail .figs figure:last-child .ph")).toHaveText(UNPLAYABLE);
  });

  test("with Images off nothing is taken and nothing is asked", async ({ page }) => {
    const asked: string[] = [];
    page.on("request", (r) => { if (r.url().includes("/api/media")) asked.push(r.url()); });
    await mediaFacts(page, "A-009", { ok: false, reason: "missing" }, { ok: true, reason: null, start: FLAGGED - 20 });
    await serveRamp(page, 60);
    await page.addInitScript(() => localStorage.setItem("gs.images", "off"));
    await go(page, "/?t=13:59:55&open=A-009#/inbox");
    await expect(page.locator("article.detail .figs .ph")).toHaveText([HIDDEN, HIDDEN]);
    await page.waitForTimeout(300);
    expect(asked).toEqual([]);
  });
});

test("a panel with a frame of the clip and the clip: no overlap, no empty scroll, the accessibility check passes", async ({ page }) => {
  test.skip(!haveFfmpeg(), "ffmpeg makes the test clip");
  test.setTimeout(120_000);
  await mediaFacts(page, "A-009", { ok: false, reason: "missing" }, { ok: true, reason: null, start: 510 });
  await serveRamp(page, 60);
  const faults: string[] = [];
  for (const theme of ["light", "dark"]) {
    for (const { width, height, name } of sizesFrom("fast")) {
      await page.setViewportSize({ width, height });
      await go(page, `/?t=13:59:55&open=A-009&theme=${theme}#/inbox`);
      await expect(page.locator("article.detail .figs .frame-note")).toHaveText("A frame from the clip at 13:58:50.");
      const res = await checkOverlap(page);
      for (const item of [...res.overlaps, ...res.clipped, ...res.off]) faults.push(`${theme} ${name}: ${item}`);
      if (res.pageScrollX) faults.push(`${theme} ${name}: the page scrolls sideways`);
      const scroll = await checkScroll(page);
      for (const item of [...scroll.emptyEnds, ...scroll.nested]) faults.push(`${theme} ${name}: ${item}`);
    }
    const axe = await new AxeBuilder({ page }).analyze();
    for (const v of axe.violations) faults.push(`${theme}: ${v.id}: ${v.nodes.map((n) => n.target.join(" ")).join(", ")}`);
  }
  expect(faults).toEqual([]);
});

test.describe("item 3: neither still nor clip: the camera's own recording at the alert's time", () => {
  test.skip(!haveFfmpeg(), "ffmpeg makes the test clip");

  test("the fight of the never-seen run shows a frame and the clip of the camera's recording at 12:00:20", async ({ page }) => {
    // as after item 5: the camera's own recording, converted, starts with the run at 12:00:00
    await mediaFacts(page, "A-001", { ok: false, reason: "missing" }, { ok: true, reason: null, start: 0, own: true });
    await serveRamp(page, 60);
    await go(page, "/?run=20261204-141838&t=12:03:30&open=A-001#/inbox");
    const still = "article.detail .figs figure:first-child";
    await expect(page.locator(`${still} .frame-note`)).toHaveText("A frame from the camera's own recording at 12:00:20.");
    await expect(page.locator(`${still} img`)).toHaveAttribute("alt", "NS-125 at 12:00:20, the place the camera flagged, a frame from the camera's own recording");
    const t = timeOfGrey(await greyOf(page, `${still} img`));
    expect(t).toBeGreaterThan(18.5);
    expect(t).toBeLessThan(21.5);
    const video = "article.detail .figs video";
    await settled(page, video);
    expect(await page.locator(video).evaluate((v: HTMLVideoElement) => v.currentTime)).toBeCloseTo(20, 1);
    await expect(page.locator("article.detail .figs figure:last-child figcaption strong")).toHaveText("The camera's own recording.");
    await expect(page.locator("article.detail .fine.flush").last()).toHaveText("Footage: ABODA dataset, github.com/kevinlin311tw/ABODA, shown for research use.");
  });

  test("before it is converted, the fight's places say the video cannot be played", async ({ page }) => {
    await mediaFacts(page, "A-001", { ok: false, reason: "missing" }, { ok: false, reason: "unplayable" });
    await go(page, "/?run=20261204-141838&t=12:03:30&open=A-001#/inbox");
    await expect(page.locator("article.detail .figs .ph")).toHaveText([MISSING, UNPLAYABLE]);
  });
});
