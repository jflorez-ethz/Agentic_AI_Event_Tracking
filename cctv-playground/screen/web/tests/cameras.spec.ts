/**
 * Addition 1, item 6: the Cameras view. No dataset footage: the sample has none, so the tests that need a playing video
 * stand in for each camera's facts and answer the media route with the grey ramp of footage.ts (made by ffmpeg under
 * .test-data, never committed). Its brightness gives the time of the picture shown.
 */
import AxeBuilder from "@axe-core/playwright";
import { expect, test, type Page } from "@playwright/test";
import { haveFfmpeg, serveRamp } from "./footage";
import { checkOverlap } from "./overlap";
import { checkScroll } from "./scroll";
import { fresh } from "./session";
import { LAPTOPS, sizesFrom } from "./sizes";
import { ready } from "./states";

const MISSING = "No image. The video file of this camera is not on this machine.";
const UNPLAYABLE = "No image. The file is on this machine, but it is outside the project folder or in a format a browser cannot play.";
const SOURCE_OFF = "No image. The footage source of this camera is switched off in the settings file.";
const HIDDEN = "Camera images are hidden. Switch Images on in the header to see them.";
const NEVER_SEEN = "20261204-141838";
const RAMP = 240;

const tile = (page: Page, id: string) =>
  page.locator(".tile").filter({ has: page.locator(".thead strong", { hasText: new RegExp(`^${id}$`) }) });

type Video = { ok: boolean; reason: string | null; start: number | null; duration: number | null };

/** The session's model says what each camera's own recording is; everything else comes from the server. */
async function cameraFacts(page: Page, of: (camera: string) => Video) {
  await page.route("**/api/session**", async (route) => {
    if (route.request().method() !== "GET") return route.fallback();
    const response = await route.fetch();
    const body = await response.json();
    for (const c of body.model.cameras) c.video = of(c.id);
    await route.fulfill({ response, json: body });
  });
}
const playing = (start = 0): Video => ({ ok: true, reason: null, start, duration: RAMP });

async function go(page: Page, path: string, front?: string) {
  const run = new URL(path, "http://x").searchParams.get("run") ?? undefined;
  await fresh(page, { run, front });
  await page.goto(path);
  await ready(page);
  await page.waitForSelector("main.cams");
}

/** For every tile's video: how far its picture is from the replay clock, in seconds, and whether it is paused. */
async function offsets(page: Page, starts: Record<string, number> = {}) {
  return page.evaluate((s) => {
    const clock = (window as unknown as { __guardScreenClock: () => number }).__guardScreenClock();
    return Array.from(document.querySelectorAll<HTMLLIElement>(".tile")).flatMap((li) => {
      const v = li.querySelector("video");
      if (!v) return [];
      const id = li.querySelector(".thead strong")!.textContent!;
      return [{ id, off: v.currentTime - (clock - (s[id] ?? 0)), paused: v.paused, rate: v.playbackRate, muted: v.muted,
        note: Array.from(li.querySelectorAll(".tnote")).map((n) => n.textContent).join(" ") }];
    });
  }, starts);
}

async function allLoaded(page: Page) {
  await expect.poll(() => page.evaluate(() => Array.from(document.querySelectorAll("video")).every((v) => v.readyState >= 2 && !v.seeking)),
    { timeout: 15_000 }).toBe(true);
}

/** Waits until every tile is within `most` seconds of the clock; fails with the offsets when they never get there. */
async function within(page: Page, most: number, starts: Record<string, number> = {}, steps = false) {
  await expect.poll(async () => {
    const list = await offsets(page, starts);
    return list.filter((x) => Math.abs(x.off) > most && !(steps && x.note.includes("in steps"))).map((x) => `${x.id} ${x.off.toFixed(2)}`);
  }, { timeout: 5_000 }).toEqual([]);
}

test.describe("the view", () => {
  test("comes after Site rules, opens from the keyboard, and has a tile per camera with its area, time and credit", async ({ page }) => {
    await fresh(page);
    await page.goto("/?t=13:59:55#/inbox");
    await ready(page);
    const nav = page.getByRole("navigation", { name: "Views" }).locator("a");
    await expect(nav).toHaveText([/^Inbox/, "Shift log", "Site rules", "Cameras"]);
    await page.getByRole("link", { name: "Cameras" }).focus();
    await page.keyboard.press("Enter");
    await page.waitForSelector("main.cams");
    expect(new URL(page.url()).hash).toBe("#/cameras");
    await expect(page.getByRole("link", { name: "Cameras" })).toHaveAttribute("aria-current", "page");
    await expect(page.locator("main h1")).toHaveText("Cameras");
    await expect(page.locator(".tile .thead strong")).toHaveText(["CAM-01", "CAM-02", "CAM-03", "CAM-04", "CAM-05", "CAM-06", "CAM-07"]);
    await expect(tile(page, "CAM-01").locator(".tarea")).toHaveText("Drop-off loop");
    await expect(page.locator(".tile .tclock")).toHaveText(Array(7).fill("13:59:55"));
    await expect(tile(page, "CAM-04").locator(".tcredit")).toHaveText("Footage: CAUCAFall dataset, Universidad del Cauca, Mendeley Data, doi:10.17632/7w7fccy7ky, CC BY 4.0.");
    await expect(tile(page, "CAM-05").locator(".tcredit")).toHaveText("Footage: MEVA dataset, Kitware Inc. and IARPA, mevadata.org, CC BY 4.0.");
  });

  test("the sample has no footage: every tile says so, and the rest still works", async ({ page }) => {
    await go(page, "/?t=13:59:55#/cameras");
    await expect(page.locator(".tile .ph")).toHaveText(Array(7).fill(MISSING));
    await expect(page.locator(".tile video")).toHaveCount(0);
    await expect(tile(page, "CAM-05").locator(".tag")).toHaveText("Medium");
    await go(page, `/?run=${NEVER_SEEN}&t=12:03:30#/cameras`, "12:03:30");
    await expect(page.locator(".tile")).toHaveCount(15);
    await expect(page.locator(".tile .ph")).toHaveText(Array(15).fill(MISSING));
  });

  test("each reason has its own sentence; Images off hides every picture and asks the server for nothing", async ({ page }) => {
    test.skip(!haveFfmpeg(), "ffmpeg makes the test clip");
    const reasons: Record<string, Video> = {
      "CAM-01": { ok: false, reason: "source_off", start: null, duration: null },
      "CAM-02": { ok: false, reason: "unplayable", start: null, duration: null },
      "CAM-03": { ok: false, reason: "missing", start: null, duration: null },
    };
    await cameraFacts(page, (id) => reasons[id] ?? playing());
    await serveRamp(page, RAMP);
    await go(page, "/?t=13:50:30#/cameras");
    await expect(tile(page, "CAM-01").locator(".ph")).toHaveText(SOURCE_OFF);
    await expect(tile(page, "CAM-02").locator(".ph")).toHaveText(UNPLAYABLE);
    await expect(tile(page, "CAM-03").locator(".ph")).toHaveText(MISSING);
    await expect(page.locator(".tile video")).toHaveCount(4);
    await allLoaded(page);
    expect((await offsets(page)).every((x) => x.muted)).toBe(true);

    const asked: string[] = [];
    page.on("request", (r) => { if (r.url().includes("/api/media")) asked.push(r.url()); });
    await page.getByRole("switch", { name: /Images/ }).click();
    await expect(page.locator(".tile .ph")).toHaveText(Array(7).fill(HIDDEN));
    await expect(page.locator(".tile video")).toHaveCount(0);
    await page.getByRole("button", { name: "Play the replay" }).click();
    await page.waitForTimeout(800);
    expect(asked).toEqual([]);
  });

  test("a video the browser cannot play says so on its tile", async ({ page }) => {
    await cameraFacts(page, (id) => (id === "CAM-05" ? playing() : { ok: false, reason: "missing", start: null, duration: null }));
    await page.route("**/api/media/**", (route) => route.fulfill({ status: 200, contentType: "video/mp4", body: Buffer.from("not a video") }));
    await go(page, "/?t=13:50:30#/cameras");
    await expect(tile(page, "CAM-05").locator(".ph")).toHaveText(UNPLAYABLE);
  });
});

test.describe("alerts on the tiles", () => {
  test("a camera with an open card carries its mark and word, and a click opens the card in the Inbox", async ({ page }) => {
    await go(page, "/?t=13:59:55#/cameras", "13:59:55");
    const cam5 = tile(page, "CAM-05");
    await expect(cam5.locator(".tag")).toHaveText("Medium");
    await expect(cam5.locator(".tag svg")).toHaveCount(1);
    await expect(cam5.locator(".talert .cid")).toHaveText("A-009");
    await expect(tile(page, "CAM-04").locator(".tag")).toHaveText("High");
    await expect(tile(page, "CAM-04").locator(".talert .cid")).toHaveText(/^A-0(08|10), and 1 more$/);
    await expect(tile(page, "CAM-03").locator(".tag")).toHaveText("Explained by records");
    await expect(tile(page, "CAM-06").locator(".talert")).toHaveText("No open alert.");
    // the whole tile answers a click: here the middle of its picture
    const box = (await cam5.locator(".view").boundingBox())!;
    await page.mouse.click(box.x + box.width / 2, box.y + box.height / 2);
    await page.waitForSelector("article.detail");
    expect(new URL(page.url()).hash).toBe("#/inbox");
    await expect(page.locator("article.detail h2.atitle")).toHaveText("Unattended object");
    const events = (await (await page.request.get("/api/session")).json()).events;
    expect(events.filter((e: { type: string; card?: string }) => e.type === "opened").map((e: { card: string }) => e.card)).toEqual(["A-009"]);
  });

  test("from the keyboard: only tiles with an open card take the focus, and Enter opens it", async ({ page }) => {
    await go(page, "/?t=13:59:55#/cameras", "13:59:55");
    await expect(page.locator(".wall button")).toHaveCount(5);   // CAM-01 to CAM-05 have an open card; CAM-06 and CAM-07 none
    await page.locator(".wall button").first().focus();
    await page.keyboard.press("Tab");
    await expect(page.locator(":focus")).toHaveAttribute("aria-label", /^Open A-003: Movement in a closed zone, CAM-02 Car park, High\. Opens it in the Inbox$/);
    await page.keyboard.press("Enter");
    await page.waitForSelector("article.detail");
    await expect(page.locator("article.detail .who > p")).toHaveText(/CAM-02 Car park, card A-003/);
  });

  test("a camera with a status problem shows it on its tile", async ({ page }) => {
    await go(page, "/?run=status-fixture&t=13:59:55#/cameras");
    await expect(tile(page, "CAM-06").locator(".tnote")).toHaveText("Degraded since 13:57:17: its picture cannot be judged.");
    await expect(tile(page, "CAM-07").locator(".tnote")).toHaveText("Not judged since 13:58:58: an alert here may be missed.");
    await expect(tile(page, "CAM-05").locator(".tnote")).toHaveCount(0);
  });
});

test.describe("every tile follows the replay clock", () => {
  test.skip(!haveFfmpeg(), "ffmpeg makes the test clip");
  // CAM-07's recording starts 30 s after the run: its picture is the clock less 30 s
  const STARTS = { "CAM-07": 30 };

  test.beforeEach(async ({ page }) => {
    await cameraFacts(page, (id) => playing(id === "CAM-07" ? 30 : 0));
    await serveRamp(page, RAMP);
  });

  test("paused, playing, paused again", async ({ page }) => {
    await go(page, "/?t=13:50:40#/cameras");
    await allLoaded(page);
    await within(page, 0.1, STARTS);
    expect((await offsets(page, STARTS)).every((x) => x.paused)).toBe(true);
    await page.getByRole("button", { name: "Play the replay" }).click();
    await page.waitForTimeout(1500);
    for (let i = 0; i < 4; i++) {
      const list = await offsets(page, STARTS);
      expect(list.filter((x) => Math.abs(x.off) > 0.5 || x.paused).map((x) => `${x.id} ${x.off.toFixed(2)}`)).toEqual([]);
      expect(list.every((x) => x.rate === 1 && x.muted)).toBe(true);
      await page.waitForTimeout(400);
    }
    await page.getByRole("button", { name: "Pause the replay" }).click();
    await within(page, 0.1, STARTS);
    expect((await offsets(page, STARTS)).every((x) => x.paused)).toBe(true);
  });

  test("at 4 and 16 times every tile keeps up, or steps and says so", async ({ page }) => {
    await go(page, "/?t=13:50:40#/cameras");   // after 13:50:30, when CAM-07's recording begins
    await allLoaded(page);
    const speed = page.getByRole("button", { name: /^Replay speed, 1 times/ });
    await speed.click();
    await page.getByRole("button", { name: "Play the replay" }).click();
    await page.waitForTimeout(1500);
    await within(page, 0.5, STARTS, true);
    expect((await offsets(page, STARTS)).every((x) => x.rate === 4 || x.note.includes("in steps"))).toBe(true);
    await page.getByRole("button", { name: /^Replay speed, 4 times/ }).click();
    await page.waitForTimeout(1500);
    await within(page, 0.5, STARTS, true);
    expect((await offsets(page, STARTS)).every((x) => x.rate === 16 || x.note.includes("in steps"))).toBe(true);
  });

  test("a browser that cannot play 16 times steps the picture and says so on every tile", async ({ page }) => {
    await page.addInitScript(() => {
      const rate = Object.getOwnPropertyDescriptor(HTMLMediaElement.prototype, "playbackRate")!;
      Object.defineProperty(HTMLMediaElement.prototype, "playbackRate", {
        get() { return rate.get!.call(this); },
        set(v: number) { if (v > 4) throw new DOMException("The rate is not supported.", "NotSupportedError"); rate.set!.call(this, v); },
      });
    });
    await go(page, "/?t=13:50:40#/cameras");
    await allLoaded(page);
    await page.getByRole("button", { name: /^Replay speed, 1 times/ }).click();
    await page.getByRole("button", { name: /^Replay speed, 4 times/ }).click();
    await page.getByRole("button", { name: "Play the replay" }).click();
    await expect(page.locator(".tile .tnote", { hasText: "Shown in steps" })).toHaveCount(7);
    await expect(page.locator(".tile .tnote").first()).toHaveText("Shown in steps: this browser cannot play it smoothly at 16 times.");
    expect((await offsets(page, STARTS)).every((x) => x.paused)).toBe(true);
    // the steps follow the clock: with the replay paused they land on it
    await page.getByRole("button", { name: "Pause the replay" }).click();
    await within(page, 0.1, STARTS);
    await expect(page.locator(".tile .tnote", { hasText: "Shown in steps" })).toHaveCount(0);
  });

  test("Next alert, a click on the tape and looking back move every tile together", async ({ page }) => {
    await go(page, "/?t=13:50:20#/cameras");
    await allLoaded(page);
    await page.getByRole("button", { name: "Go to the next alert" }).click();
    await expect(page.locator("header .clock")).not.toHaveText("13:50:20");
    await within(page, 0.1, STARTS);
    // a press on the tape ahead of the front moves the front there
    const tape = (await page.locator(".tape").boundingBox())!;
    const before = await page.locator("header .clock").textContent();
    await page.mouse.click(tape.x + tape.width * 0.25, tape.y + tape.height / 2);
    await expect(page.locator("header .clock")).not.toHaveText(before!);
    await within(page, 0.1, STARTS);
    // looking back: the band, the tiles at the time looked at, paused
    await page.getByRole("button", { name: "Go to the previous alert" }).click();
    await expect(page.locator(".band.look")).toBeVisible();
    await within(page, 0.1, STARTS);
    expect((await offsets(page, STARTS)).every((x) => x.paused)).toBe(true);
    const looked = await page.evaluate(() => (window as unknown as { __guardScreenClock: () => number }).__guardScreenClock());
    await page.waitForTimeout(600);
    expect(await page.evaluate(() => (window as unknown as { __guardScreenClock: () => number }).__guardScreenClock())).toBe(looked);
    await page.getByRole("button", { name: "Return to the front" }).first().click();
    await within(page, 0.1, STARTS);
  });

  test("before a camera's recording begins, its tile holds the first picture and says when it starts", async ({ page }) => {
    await go(page, "/?t=13:50:20#/cameras");
    await allLoaded(page);
    await expect(tile(page, "CAM-07").locator(".tnote")).toHaveText("The recording of this camera starts at 13:50:30.");
    await expect(tile(page, "CAM-06").locator(".tnote")).toHaveCount(0);
    const cam7 = (await offsets(page)).find((x) => x.id === "CAM-07")!;
    expect(cam7.paused).toBe(true);
    await page.getByRole("button", { name: "Play the replay" }).click();
    await page.waitForTimeout(600);
    expect((await offsets(page)).find((x) => x.id === "CAM-07")!.paused).toBe(true);
  });

  test("the picture shown is the clock's own: the grey of a tile gives its time", async ({ page }) => {
    await go(page, "/?t=13:50:40#/cameras");
    await allLoaded(page);
    await within(page, 0.1, STARTS);
    const greys = await page.evaluate(() => Array.from(document.querySelectorAll("video")).map((v) => {
      const c = document.createElement("canvas"); c.width = v.videoWidth; c.height = v.videoHeight;
      const g = c.getContext("2d")!; g.drawImage(v, 0, 0);
      return g.getImageData(80, 45, 1, 1).data[0];
    }));
    const times = greys.map((grey) => ((grey * 219) / 255) / 3);
    // 13:50:40 is 40 s into the run; CAM-07's recording starts 30 s in
    expect(times.slice(0, 6).every((t) => Math.abs(t - 40) < 1.5)).toBe(true);
    expect(Math.abs(times[6] - 10)).toBeLessThan(1.5);
  });
});

test.describe("the layout", () => {
  for (const [name, run, sizes, at] of [
    ["the demo run", undefined, ["1920x1080", "1440x900", ...LAPTOPS.map((s) => s.name)], "13:59:55"],
    ["the never-seen run", NEVER_SEEN, ["1920x1080", "1440x900"], "12:03:30"],
  ] as const) {
    test(`${name} fits the window without scrolling at ${sizes.join(", ")}`, async ({ page }) => {
      const faults: string[] = [];
      for (const size of sizes) {
        const [width, height] = size.split("x").map(Number);
        await page.setViewportSize({ width, height });
        await go(page, `/?${run ? `run=${run}&` : ""}t=${at}#/cameras`, at);
        const m = await page.evaluate(() => ({
          fit: document.querySelector(".gs")!.classList.contains("wallfit"),
          scroll: document.scrollingElement!.scrollHeight - window.innerHeight,
          stage: (() => { const s = document.querySelector("main")!; return s.scrollHeight - s.clientHeight; })(),
          outside: Array.from(document.querySelectorAll(".tile")).filter((t) => t.getBoundingClientRect().bottom > document.querySelector("footer")!.getBoundingClientRect().top + 1).length,
        }));
        if (!m.fit) faults.push(`${size}: the tiles do not fit`);
        if (m.scroll > 0) faults.push(`${size}: the page scrolls by ${m.scroll} px`);
        if (m.stage > 0) faults.push(`${size}: the stage scrolls by ${m.stage} px`);
        if (m.outside > 0) faults.push(`${size}: ${m.outside} tiles reach under the replay bar`);
      }
      expect(faults).toEqual([]);
    });
  }

  test("with videos playing: no overlap, no empty scroll, and the accessibility check passes", async ({ page }) => {
    test.skip(!haveFfmpeg(), "ffmpeg makes the test clip");
    test.setTimeout(120_000);
    await cameraFacts(page, () => playing());
    await serveRamp(page, RAMP);
    const faults: string[] = [];
    for (const theme of ["light", "dark"]) {
      for (const { width, height, name } of sizesFrom("fast")) {
        await page.setViewportSize({ width, height });
        await go(page, `/?t=13:59:55&theme=${theme}#/cameras`, "13:59:55");
        await allLoaded(page);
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
});
