import AxeBuilder from "@axe-core/playwright";
import { expect, test, type Locator, type Page, type Route } from "@playwright/test";
import { haveFfmpeg, serveRamp } from "./footage";
import { checkScroll } from "./scroll";
import { fresh } from "./session";
import { LAPTOPS, parse as parseSize } from "./sizes";
import { guardLines, ready, states, visit } from "./states";

const FIRST_BAY = 'section.board ol.list:not([aria-label="Acknowledged, not closed"])';

/** A fresh session of the run in the address, then the page. */
async function go(page: Page, path: string) {
  await fresh(page, { run: new URL(path, "http://x").searchParams.get("run") ?? undefined });
  await page.goto(path);
  await ready(page);
  await page.waitForSelector("section.board");
}

const strip = (page: Page, id: string) => page.locator("section.board .strip").filter({ has: page.locator(".cid", { hasText: id }) }).first();
const clock = (page: Page) => page.locator("header .clock");

test("at 13:59:55 the first bay lists seven strips with their words", async ({ page }) => {
  await go(page, "/?t=13:59:55#/inbox");
  await expect(page.locator(`${FIRST_BAY} .cid`)).toHaveText(["A-008", "A-010", "A-002", "A-003", "A-007", "A-009", "A-001"]);
  await expect(page.locator(`${FIRST_BAY} .w strong`)).toHaveText(["3 min 10 s", "2 s", "8 min 15 s", "8 min 12 s", "5 min 5 s", "13 s", "9 min 44 s"]);
  await expect(page.locator(`${FIRST_BAY} .over`)).toHaveCount(1);
  await expect(strip(page, "A-008").locator(".over")).toHaveText("Overdue");
  await expect(page.locator(".bhead h2")).toHaveText("Not acknowledged 7");
  await expect(page.locator(".bhead > span")).toHaveText("5 high, 1 medium, 1 explained by records");
  await expect(page.locator('nav[aria-label="Views"] a[aria-current="page"]')).toHaveText(/^Inbox\s*7/);
  await expect(page.locator("h3.grp")).toHaveText(["People at risk", "Closed zones", "Objects", "Explained by records"]);
  await expect(strip(page, "A-002").locator(".rec")).toHaveText([/No entry/, /No badge/, /Vehicle/]);
  await expect(strip(page, "A-008").locator(".rec")).toHaveText("Shown at once. No records were checked.");
  await expect(strip(page, "A-010").locator(".rec")).toHaveText("Shown at once. The agent is adding context.");
  await expect(strip(page, "A-001").getByRole("link", { name: "rule R-001" })).toBeVisible();
  await expect(clock(page)).toHaveText("13:59:55");
  await expect(page.locator("h2", { hasText: "Acknowledged, not closed" }).locator(".count")).toHaveText("0");
  await expect(page.locator("p.empty")).toHaveText("Nothing acknowledged yet. An alert you acknowledge waits here until someone closes it with a name and a reason.");
});

test("at 13:50:05 nothing is on screen, and the button goes to the next alert", async ({ page }) => {
  await go(page, "/?t=13:50:05#/inbox");
  await expect(page.locator("p.empty").first()).toHaveText("No alerts. All 7 cameras are being analysed.");
  await expect(page.locator(".bhead .count")).toHaveText("0");
  await expect(page.locator("article.detail")).toContainText("No alert is open");
  await expect(page.locator("article.detail")).toContainText("Recording: the next alert arrives at 13:50:11.");
  await expect(page.locator("section.board .strip")).toHaveCount(0);
  await page.locator("main.stage").getByRole("button", { name: "Go to the next alert" }).click();
  await expect(clock(page)).toHaveText("13:50:11");
  await expect(page.locator("section.board .strip")).toHaveCount(1);
  await expect(page.locator("section.board .strip .cid")).toHaveText("A-001");
});

test("at 13:51:30 A-002 is being checked", async ({ page }) => {
  await go(page, "/?t=13:51:30#/inbox");
  const a2 = strip(page, "A-002");
  await expect(a2).toContainText("Being checked");
  await expect(a2.locator(".w")).toContainText("Pre-alert");
  await expect(a2.locator(".w")).toContainText("since 13:51:23");
  await expect(a2.locator(".rec")).toHaveText("Shown as a pre-alert. The agent is checking the records.");
  await expect(page.locator(".bhead > span")).toHaveText("1 being checked, 1 explained by records");
});

test("Play moves the clock, Pause stops it, the speed button cycles", async ({ page }) => {
  await go(page, "/?t=13:50:05#/inbox");
  const bar = page.locator("footer");
  await expect(clock(page)).toHaveText("13:50:05");
  await bar.getByRole("button", { name: "Play the replay" }).click();
  await expect(bar.getByRole("button", { name: "Pause the replay" })).toHaveText("Pause");
  await page.waitForTimeout(1500);
  await expect(clock(page)).not.toHaveText("13:50:05");
  await bar.getByRole("button", { name: "Pause the replay" }).click();
  await expect(bar.getByRole("button", { name: "Play the replay" })).toHaveText("Play");
  const stopped = await clock(page).innerText();
  await page.waitForTimeout(1000);
  await expect(clock(page)).toHaveText(stopped);

  const speed = bar.getByRole("button", { name: /^Replay speed/ });
  const seen: string[] = [await speed.innerText()];
  for (let i = 0; i < 3; i++) { await speed.click(); seen.push(await speed.innerText()); }
  expect(seen).toEqual(["1×", "4×", "16×", "1×"]);
  await speed.click();
  await expect(speed).toHaveAttribute("aria-label", "Replay speed, 4 times. Change the speed");
});

test("Next alert goes to the next card, then it is disabled", async ({ page }) => {
  await go(page, "/?t=13:59:55#/inbox");
  const next = page.locator("footer").getByRole("button", { name: "Go to the next alert" });
  await expect(next).not.toHaveAttribute("aria-disabled", "true");
  await next.click();
  await expect(clock(page)).toHaveText("14:02:33");
  await expect(next).toHaveAttribute("aria-disabled", "true");
  await next.click({ force: true }); // Playwright counts aria-disabled as not clickable; a person can still press it
  await expect(clock(page)).toHaveText("14:02:33");
});

test("a click on a strip opens its card", async ({ page }) => {
  await go(page, "/?t=13:59:55#/inbox");
  const a9 = strip(page, "A-009");
  await a9.locator("button.open").click();
  await expect(a9.locator("button.open")).toHaveAttribute("aria-current", "true");
  await expect(a9).toHaveClass(/\bsel\b/);
  const head = page.locator("article.detail");
  await expect(head.locator("h2.atitle")).toHaveText("Unattended object");
  await expect(head).toContainText("CAM-05");
  expect(page.url()).toContain("open=A-009");
});

test("the never-seen run at 12:03:30", async ({ page }) => {
  await go(page, "/?run=20261204-141838&t=12:03:30#/inbox");
  await expect(page.locator("section.board .strip")).toHaveCount(17);
  await expect(page.locator(".bhead > span")).toHaveText("1 high, 15 medium, 1 not confirmed by the agent");
  await expect(page.locator(`${FIRST_BAY} .strip.again .cid`)).toHaveText(["A-016", "A-015", "A-017"]);
  for (const [child, parent] of [["A-016", "A-003"], ["A-015", "A-008"], ["A-017", "A-013"]]) {
    const before = page.locator(".strip", { has: page.locator(".cid", { hasText: child }) }).locator("xpath=preceding-sibling::li[1]");
    await expect(before.locator(".cid")).toHaveText(parent);
  }
  await expect(strip(page, "A-016").locator(".fact.two")).toContainText("Again on this camera, 2 min 20 s later.");
  await expect(page.locator("header")).toContainText("Never-seen footage");
  await expect(page.locator("header")).toContainText("No site records: site rules are off for this run");
});

test("the tape at 13:59:55", async ({ page }) => {
  await go(page, "/?t=13:59:55#/inbox");
  await expect(page.locator(".tape .mk")).toHaveCount(8);
  await expect(page.locator(".tape .mk").last().locator("path[stroke-dasharray]")).toHaveCount(1);
  await expect(page.locator(".tape .done")).toHaveCSS("width", /./);
  expect(await page.locator(".tape .done").getAttribute("style")).toContain("width: 70.8%");
});

test("the long-content state really holds 30 strips and the longest words", async ({ page }) => {
  const state = states.find((s) => s.name === "inbox-long-content")!;
  await visit(page, state, "light");
  await expect(page.locator("section.board .strip")).toHaveCount(30);
  const ids = await page.locator("section.board .strip .cid").allTextContents();
  expect(ids).toContain("A-101");
  const titles = await page.locator("section.board .strip button.open").allTextContents();
  expect(Math.max(...titles.map((t) => t.length))).toBeGreaterThan(40);   // the longest title, twice
  const seconds = await page.locator("section.board .strip .fact.two").allTextContents();
  expect(Math.max(...seconds.map((t) => t.length))).toBeGreaterThan(200); // the longest sentence of the runs (116 characters), twice
});

test("the replay stops at the end of the run and the button goes back to Play", async ({ page }) => {
  await go(page, "/?t=14:03:55#/inbox");
  const bar = page.locator("footer");
  await bar.getByRole("button", { name: /^Replay speed/ }).click(); // 4 times
  await bar.getByRole("button", { name: "Play the replay" }).click();
  await expect(clock(page)).toHaveText("14:04:00");
  await expect(bar.getByRole("button", { name: "Play the replay" })).toBeVisible();
  await page.waitForTimeout(600);
  await expect(clock(page)).toHaveText("14:04:00");
});

// ---- the alert panel ------------------------------------------------------------------------------------

const CREDIT = "Footage: MEVA dataset, Kitware Inc. and IARPA, mevadata.org, CC BY 4.0.";
const MISSING = "No image. The video file of this camera is not on this machine. Everything else on the card is from the run files.";
const HIDDEN = "Camera images are hidden. Switch Images on in the header to see them.";
const SOURCE_OFF = "No image. The footage source of this camera is switched off in the settings file.";

const panel = (page: Page) => page.locator("article.detail");
/** The cell that follows the label of a row of "What was checked". */
const checkRow = (page: Page, label: string) =>
  panel(page).locator(".tbl > span > strong", { hasText: new RegExp(`^${label}$`) }).locator("xpath=../following-sibling::span[1]");
const leads = (page: Page) => panel(page).locator(".rail li strong").allTextContents();

test.describe("the alert panel", () => {
  test("an object alert (A-009) at 13:59:55", async ({ page }) => {
    await go(page, "/?t=13:59:55&open=A-009#/inbox");
    const p = panel(page);
    await expect(p.locator("h2.atitle")).toHaveText("Unattended object");
    await expect(p.locator(".tag")).toHaveText("Medium");
    await expect(p.locator(".who > p")).toHaveText("CAM-05 Waiting area, card A-009");
    await expect(p.locator(".pill")).toHaveText("Not acknowledged, waiting 13 s");
    await expect(p.locator(".pills .small")).toHaveText("Target: acknowledge within 60 s");
    await expect(p.locator("ol.life")).toHaveAttribute("aria-label", "How this alert reached you");
    await expect(p.locator(".life li strong")).toHaveText(["13:58:50", "13:59:30", "13:59:42"]);
    await expect(p.locator(".life li")).toContainText(["Camera first saw it", "Sent to the agent, 40 s later", "On your screen, 12.7 s later"]);
    await expect(p.locator("p.proc").first()).toHaveText("Procedure 7. A guard checks the object in Waiting area in person. It is not moved before it is checked.");
    await expect(p.getByRole("button", { name: "Acknowledge" })).toBeVisible();
    await expect(p.getByRole("button", { name: "Close with a reason" })).toBeVisible();
    await expect(p.getByRole("button", { name: "Acknowledge" })).toHaveClass(/\bmain\b/);
    await expect(p.locator("ol.steps .n.done svg")).toHaveAttribute("aria-label", "Done");
    await expect(p.locator("ol.steps .step")).toHaveCount(3);
    await expect(checkRow(page, "Roster")).toContainText("Not checked");
    await expect(checkRow(page, "Badge log")).toContainText("No door");
    await expect(checkRow(page, "Video")).toContainText("Object there");
    await expect(checkRow(page, "Video").locator(".st .sr")).toHaveText(", found");
    await expect(p.locator("ul.near li")).toHaveText(["Nothing else on this camera in the last 10 minutes. No camera is next to this one."]);
    await expect(p.locator("section[aria-labelledby=n1] .fine")).toHaveText("Same camera or the next one, within 10 minutes. Gap and place only: the screen does not say that two alerts are one event.");
    await expect(p.locator(".rail li strong")).toHaveText(["Camera hint.", "Sent to the agent,", "Alert shown"]);
    await expect(p.locator(".rail li.todo")).toContainText("Not acknowledged yet. Not closed.");
    await expect(p.locator("p.fine", { hasText: "Footage:" })).toHaveText(CREDIT);
    await expect(p.locator(".figs figure")).toHaveCount(2);
    await expect(p.locator(".figs .ph")).toHaveText([MISSING, MISSING]);
    await expect(p.locator(".figs figcaption").first()).toContainText("The camera saw (object hint). A bag is left unattended");
    await expect(p.locator(".figs figcaption").last()).toContainText("Second look at the clip.");
    await expect(p.locator("section[aria-labelledby=s1], section[aria-labelledby=rb1]")).toHaveCount(0);
  });

  test("a fall (A-010) at 14:00:20 shows High, the agent's context and the nearby card", async ({ page }) => {
    await go(page, "/?t=14:00:20&open=A-010#/inbox");
    const p = panel(page);
    await expect(p.locator(".tag")).toHaveText("High");
    await expect(p.locator(".life li").nth(2)).toContainText("13:59:56");
    await expect(p.locator(".life li").nth(2)).toContainText("Agent added context, 2.8 s later");
    await expect(p.locator("p.proc").first()).toContainText("Procedure 3.");
    await expect(p.locator("section[aria-labelledby=c1] p.small.sub")).toHaveText("Shown at once, before any check. The agent added this 2.8 s later. No model can lower or close a fall.");
    await expect(p.locator("ul.near li").first()).toContainText("3 min 8 s earlier, this camera.");
    await expect(p.locator("ul.near li").last()).toHaveText("This camera's last report: 14:00:13.");
    await expect(p.getByRole("heading", { name: "Is this normal here?" })).toHaveCount(0);
    await p.getByRole("link", { name: "Open A-008" }).click();
    await expect(p.locator(".who > p")).toHaveText("CAM-04 Staff room, card A-008");
    expect(page.url()).toContain("open=A-008");
    await expect(page.locator('section.board button.open[aria-current="true"]')).toHaveCount(1);
  });

  test("a closed-zone alert with follow-ups (A-002) at 13:59:55", async ({ page }) => {
    await go(page, "/?t=13:59:55&open=A-002#/inbox");
    const p = panel(page);
    await expect(p.locator(".pills .small")).toHaveText("No target for a closed-zone alert");
    await expect(p.locator(".life li")).toContainText(["Camera first saw it", "Shown to you as a pre-alert, 13 s later", "High after the agent's check, 17.3 s later"]);
    const log = await leads(page);
    for (const lead of ["Pre-alert", "Label:", "Alert shown:", "Follow-up pre-alert", "Follow-up shown", "29 camera updates"]) expect(log, lead).toContain(lead);
    await expect(p.getByRole("heading", { name: "Is this normal here?", level: 3 })).toBeVisible();
    const suggest = p.getByRole("link", { name: /Suggest a rule from this alert/ });
    await expect(suggest).toHaveAttribute("href", "#/rules/new/1?from=A-002");
    await expect(suggest).toHaveClass(/\bbtn\b/);
    await expect(p.locator("section[aria-labelledby=s1] .fine")).toHaveText("Opens New rule with CAM-01, movement in a closed zone and Sunday 13:51 filled in, and saves it as a draft.");
  });

  test("an alert explained by a rule (A-001) at 13:59:55", async ({ page }) => {
    await go(page, "/?t=13:59:55&open=A-001#/inbox");
    const p = panel(page);
    await expect(p.locator(".tag")).toContainText("Explained by records");
    await expect(p.locator(".tag")).toHaveClass(/\bex\b/);
    await expect(p.locator(".pill")).toHaveText("Waiting for a person to close it, 9 min 44 s");
    await expect(p.locator("p.proc").first()).toHaveText("Rule R-001 says: People in the Hall during a booked event are expected.");
    await expect(p.getByRole("button", { name: "Confirm and close" })).toHaveClass(/\bmain\b/);
    await expect(p.getByRole("button", { name: "Not right, treat as an alert" })).toBeVisible();
    await expect(p.locator("section.part .fine")).toContainText("Confirm and close records your name and the reason");
    await expect(p.locator("section.part .fine")).toContainText("Not right asks you for a reason and moves this card up as an alert.");
    await expect(p.locator("ol.steps a")).toHaveAttribute("href", "#/rules/R-001");
    await expect(p.locator("section[aria-labelledby=c1] p.small.sub")).toHaveText("By rule R-001, without an agent call. The rule reads the roster only.");
    const box = p.locator("section[aria-labelledby=rb1]");
    await expect(box.getByRole("heading", { name: "The rule", level: 3 })).toBeVisible();
    await expect(box.locator(".words")).toContainText("R-001");
    await expect(box.locator(".words")).toContainText("Hall: people during a booked event");
    await expect(box.locator(".status.active")).toContainText("Active");
    await expect(box.getByRole("link", { name: "Open rule R-001 in Site rules" })).toHaveAttribute("href", "#/rules/R-001");
    await expect(p.getByRole("heading", { name: "Is this normal here?" })).toHaveCount(0);
  });

  test("a pre-alert being checked (A-002) at 13:51:30 cannot be closed yet", async ({ page }) => {
    await go(page, "/?t=13:51:30&open=A-002#/inbox");
    const p = panel(page);
    await expect(p.locator(".pill")).toHaveText("Pre-alert, being checked since 13:51:23");
    await expect(p.getByRole("button", { name: "Close with a reason" })).toHaveAttribute("aria-disabled", "true");
    await expect(p.getByRole("button", { name: "Close with a reason" })).not.toHaveClass(/\bmain\b/);
    await expect(p.locator("section.part .fine")).toHaveText("Close is off until the agent's result is in.");
  });

  test("the Images switch hides both images, asks the server for nothing and is remembered", async ({ page }) => {
    const asked: string[] = [];
    page.on("request", (r) => { if (r.url().includes("/api/media")) asked.push(r.url()); });
    await go(page, "/?t=13:59:55&open=A-009#/inbox");
    await expect(panel(page).locator(".figs .ph")).toHaveText([MISSING, MISSING]);
    const images = page.getByRole("switch", { name: /Images/ });
    await images.click();
    await expect(images).toHaveAttribute("aria-checked", "false");
    await expect(panel(page).locator(".figs .ph")).toHaveText([HIDDEN, HIDDEN]);
    await page.reload();
    await ready(page);
    await expect(page.getByRole("switch", { name: /Images/ })).toHaveAttribute("aria-checked", "false");
    await expect(panel(page).locator(".figs .ph")).toHaveText([HIDDEN, HIDDEN]);
    await expect(panel(page).locator("img, video")).toHaveCount(0);
    expect(asked).toEqual([]);
    await page.getByRole("switch", { name: /Images/ }).click();
    await expect(panel(page).locator(".figs .ph")).toHaveText([MISSING, MISSING]);
  });

  test("a footage source that is off says so", async ({ page }) => {
    await page.route("**/api/session**", async (route) => {
      if (route.request().method() !== "GET") return route.fallback(); // only the answer that holds the model
      const response = await route.fetch();
      const body = await response.json();
      const card = body.model.cards.find((c: any) => c.id === "A-009");
      card.media.still.ok = false; card.media.still.reason = "source_off";
      card.media.clip.ok = false; card.media.clip.reason = "source_off";
      await route.fulfill({ response, json: body });
    });
    await go(page, "/?t=13:59:55&open=A-009#/inbox");
    await expect(panel(page).locator(".figs .ph")).toHaveText([SOURCE_OFF, SOURCE_OFF]);
  });

  test("a file on this machine is drawn from the server, and a picture that fails falls back to the words", async ({ page }) => {
    test.skip(!haveFfmpeg(), "ffmpeg makes the test clip");
    const PIXEL = Buffer.from("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR4nGP4z8DwHwAFAAH/iZk9HQAAAABJRU5ErkJggg==", "base64");
    const asked: string[] = [];
    await page.route("**/api/session**", async (route) => {
      if (route.request().method() !== "GET") return route.fallback(); // only the answer that holds the model
      const response = await route.fetch();
      const body = await response.json();
      const card = body.model.cards.find((c: any) => c.id === "A-009");
      card.media.still.ok = true; card.media.still.reason = null;
      card.media.clip.ok = true; card.media.clip.reason = null;
      await route.fulfill({ response, json: body });
    });
    await page.route("**/api/media/**", async (route) => {
      asked.push(route.request().url());
      await route.fulfill({ status: 200, contentType: "image/png", body: PIXEL });
    });
    // addition 1, item 1: the clip now loads before Play, so it must be a clip a browser can play
    await serveRamp(page, 60, (url) => { if (url.includes("kind=clip")) asked.push(url); return url.includes("kind=clip"); });
    await go(page, "/?t=13:59:55&open=A-009#/inbox");
    const img = panel(page).locator(".figs img");
    await expect(img).toHaveAttribute("alt", "CAM-05 at 13:58:50, the place the camera flagged");
    await expect(img).toHaveAttribute("src", /^\/api\/media\/CAM-05\?run=20261204-121359-r1&card=A-009&kind=still$/);
    await expect.poll(() => img.evaluate((el: HTMLImageElement) => el.naturalWidth)).toBeGreaterThan(0);
    const video = panel(page).locator(".figs video");
    await expect(video).toHaveAttribute("aria-label", "CAM-05, 13:58:45 to 13:59:15");
    await expect(video).toHaveAttribute("src", /kind=clip$/);
    await expect(video).toHaveAttribute("controls", "");
    await expect(video).toHaveAttribute("preload", "metadata");   // addition 1, item 1: a real picture before Play
    await expect(panel(page).locator(".figs .ph")).toHaveCount(0);
    expect(asked.every((url) => !url.includes("/Users/") && !url.includes("images=off"))).toBe(true);

    await page.unroute("**/api/media/**");
    await page.route("**/api/media/**", (route) => route.fulfill({ status: 404, json: { reason: "missing" } }));
    await page.reload();
    await ready(page);
    await expect(panel(page).locator(".figs .ph").first()).toHaveText(MISSING);
  });

  test("a real clip has a captions track made in the browser, and the accessibility check passes on it", async ({ page }) => {
    test.skip(!haveFfmpeg(), "ffmpeg makes the test clip");
    const PIXEL = Buffer.from("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR4nGP4z8DwHwAFAAH/iZk9HQAAAABJRU5ErkJggg==", "base64");
    await page.route("**/api/session**", async (route) => {
      if (route.request().method() !== "GET") return route.fallback();
      const response = await route.fetch();
      const body = await response.json();
      const card = body.model.cards.find((c: any) => c.id === "A-009");
      card.media.still.ok = true; card.media.still.reason = null;
      card.media.clip.ok = true; card.media.clip.reason = null;
      await route.fulfill({ response, json: body });
    });
    await page.route("**/api/media/**", (route) => route.fulfill({ status: 200, contentType: "image/png", body: PIXEL }));
    // addition 1, item 1: the clip now loads before Play, so it must be a clip a browser can play
    await serveRamp(page, 60, (url) => url.includes("kind=clip"));
    await go(page, "/?t=13:59:55&open=A-009#/inbox");
    const video = panel(page).locator(".figs video");
    await expect(video).toHaveCount(1);
    const track = video.locator("track");
    await expect(track).toHaveCount(1);
    await expect(track).toHaveAttribute("kind", "captions");
    await expect(track).toHaveAttribute("srclang", "en");
    await expect(track).toHaveAttribute("label", "No sound");
    await expect(track).toHaveAttribute("default", "");
    await expect(track).toHaveAttribute("src", /^blob:/);
    const vtt = await track.evaluate(async (el: HTMLTrackElement) => (await fetch(el.src)).text());
    expect(vtt).toBe("WEBVTT\n\n00:00:00.000 --> 00:00:05.000\nThis recording has no sound.\n");
    const result = await new AxeBuilder({ page }).analyze();
    expect(result.violations.map((v) => `${v.id}: ${v.nodes.map((n) => n.target.join(" ")).join(", ")}`)).toEqual([]);
    // the object address is freed when the component goes: the card of a clip that is not on this machine replaces it
    const address = (await track.getAttribute("src"))!;
    expect(await page.evaluate((url) => fetch(url).then(() => "alive", () => "freed"), address)).toBe("alive");
    await strip(page, "A-010").click();
    await expect(panel(page).locator("h2")).toHaveText("Person on the floor");
    expect(await page.evaluate((url) => fetch(url).then(() => "alive", () => "freed"), address)).toBe("freed");
  });

  test("the headings and the open strip", async ({ page }) => {
    await go(page, "/?t=13:59:55&open=A-009#/inbox");
    await expect(page.locator("h1")).toHaveCount(1);
    const p = panel(page);
    await expect(p.locator("h2")).toHaveCount(1);
    await expect(p.locator("h2")).toHaveText("Unattended object");
    await expect(p.locator("h3")).toHaveText(["Your part", "What was checked", "Log of this alert", "Nearby"]);   // Nearby is in the right column, under the log
    await expect(p).toHaveAttribute("aria-labelledby", "t1");
    await expect(page.locator("#t1")).toHaveText("Unattended object");
    await expect(strip(page, "A-009").locator("button.open")).toHaveAttribute("aria-current", "true");
    await expect(page.locator('button.open[aria-current="true"]')).toHaveCount(1);
  });

  test("the longest words stay inside the panel", async ({ page }) => {
    await visit(page, states.find((s) => s.name === "alert-long-content")!, "light");
    await expect(panel(page).locator("h2.atitle")).toContainText(", ");
    const figure = await panel(page).locator(".figs figcaption").first().innerText();
    expect(figure.length).toBeGreaterThan(200);
  });
});

// ---- the session ----------------------------------------------------------------------------------------

const NAME = "Guard on duty";
const START_COMMAND = "python -m screen.server";
const headerName = (page: Page) => page.locator("header").getByRole("button", { name: /^On shift/ });
const nameDialog = (page: Page) => page.getByRole("dialog", { name: "Who is on shift?" });
const acknowledge = (page: Page) => panel(page).getByRole("button", { name: "Acknowledge" });
const notice = (page: Page) => page.locator(".band.off");

async function session(page: Page, run?: string) {
  return (await page.request.get(run ? `/api/session?run=${run}` : "/api/session")).json();
}
const lines = async (page: Page, type: string) => (await session(page)).events.filter((e: any) => e.type === type);
const insideDialog = (page: Page) => page.evaluate(() => !!document.activeElement?.closest(".dialog"));

/** Press Tab until the focused control has this name. */
async function tabTo(page: Page, wanted: (name: string) => boolean) {
  for (let i = 0; i < 150; i++) {
    await page.keyboard.press("Tab");
    const name = await page.evaluate(() => {
      const el = document.activeElement as HTMLElement | null;
      return (el?.getAttribute("aria-label") || el?.textContent || "").trim();
    });
    if (wanted(name)) return;
  }
  throw new Error("The focus never reached the control.");
}

test.describe("the session", () => {
  test("a session that has not started asks who is on shift, and Start the shift starts the clock", async ({ page }) => {
    await fresh(page, { name: null });
    await page.goto("/#/inbox");
    await ready(page);
    const dialog = nameDialog(page);
    await expect(dialog).toBeVisible();
    await expect(dialog).toHaveAttribute("aria-modal", "true");
    await expect(dialog.locator("p")).toHaveText("Your name is written with every acknowledge, every close and every rule change.");
    const field = dialog.getByLabel("Name");
    await expect(field).toBeFocused();
    for (let i = 0; i < 5; i++) { await page.keyboard.press("Tab"); expect(await insideDialog(page)).toBe(true); }
    for (let i = 0; i < 5; i++) { await page.keyboard.press("Shift+Tab"); expect(await insideDialog(page)).toBe(true); }
    await page.keyboard.press("Escape");
    await expect(dialog).toBeVisible();                  // it cannot be dismissed
    const start = dialog.getByRole("button", { name: "Start the shift" });
    await expect(start).toBeDisabled();
    await expect(start).toHaveAttribute("aria-disabled", "true");
    await field.focus();
    await page.keyboard.press("Enter");                  // an empty name starts nothing
    await expect(dialog).toBeVisible();
    await field.fill("Guard on duty");
    await expect(start).toBeEnabled();
    await page.keyboard.press("Enter");
    await expect(dialog).toHaveCount(0);
    await expect(headerName(page)).toHaveText(`On shift ${NAME}`);
    await expect(headerName(page)).toHaveAttribute("aria-label", /^On shift Guard on duty/);
    await expect(clock(page)).not.toHaveText("13:50:00");
    expect((await session(page)).on_shift).toBe(NAME);
  });

  test("a refused name shows the server's sentence under the field", async ({ page }) => {
    await fresh(page, { name: null });
    await page.route("**/api/session/start", (route) => route.fulfill({ status: 400, json: { error: "Give a name of 1 to 80 characters to start the shift." } }));
    await page.goto("/#/inbox");
    await ready(page);
    await nameDialog(page).getByLabel("Name").fill("x");
    await page.keyboard.press("Enter");
    await expect(nameDialog(page).getByRole("alert")).toHaveText("Give a name of 1 to 80 characters to start the shift.");
    await expect(nameDialog(page)).toBeVisible();
    await expect(notice(page)).toHaveCount(0);
  });

  test("after a reload the prompt does not come back and the clock shows the front the server kept", async ({ page }) => {
    await fresh(page, { name: null });
    await page.goto("/#/inbox");
    await ready(page);
    await nameDialog(page).getByLabel("Name").fill(NAME);
    await page.keyboard.press("Enter");
    await expect(clock(page)).not.toHaveText("13:50:00");
    await page.locator("footer").getByRole("button", { name: "Pause the replay" }).click();
    const stopped = await clock(page).innerText();
    await expect.poll(async () => (await session(page)).front.slice(11)).toBe(stopped);
    await page.reload();
    await ready(page);
    await expect(nameDialog(page)).toHaveCount(0);
    await expect(clock(page)).toHaveText(stopped);
    await expect(headerName(page)).toContainText(NAME);
    await expect(page.locator("footer").getByRole("button", { name: "Play the replay" })).toBeVisible();
  });

  test("Acknowledge moves A-009 to the second bay, as the artboard draws it", async ({ page }) => {
    await fresh(page, { front: "13:59:55" });
    await page.goto("/?t=13:59:55&open=A-009#/inbox");
    await ready(page);
    await expect(page.locator(".bhead h2")).toHaveText("Not acknowledged 7");
    await acknowledge(page).click();
    await expect(page.locator("section.board h2", { hasText: "Acknowledged, not closed" })).toHaveText("Acknowledged, not closed 1");
    await expect(page.locator(".bhead h2")).toHaveText("Not acknowledged 6");
    await expect(page.locator(".bhead > span")).toHaveText("5 high, 1 explained by records");
    const a9 = strip(page, "A-009");
    await expect(page.locator('ol[aria-label="Acknowledged, not closed"] .cid')).toHaveText("A-009");
    await expect(a9.locator(".w strong")).toHaveText("Acknowledged");
    await expect(a9.locator(".w .fact")).toHaveText("13:59:55, Guard on duty");
    await expect(panel(page).locator(".pills .pill")).toHaveText("Acknowledged by Guard on duty at 13:59:55");
    await expect(panel(page).locator(".pills .small")).toHaveText("Not closed");
    await expect(panel(page).locator("ol.steps li").nth(1)).toContainText("Acknowledged by Guard on duty at 13:59:55");
    await expect(panel(page).locator("ol.steps li").nth(1).locator(".n.done")).toHaveCount(1);
    const written = await lines(page, "acknowledged");
    expect(written.map((e: any) => [e.card, e.by, e.replay_time])).toEqual([["A-009", NAME, "2018-03-11T13:59:55"]]);
    await expect(nameDialog(page)).toHaveCount(0);
  });

  test("the key A acknowledges the open card, and does nothing while a field has the focus", async ({ page }) => {
    await fresh(page, { front: "13:59:55" });
    await page.goto("/?t=13:59:55&open=A-009#/inbox");
    await ready(page);
    await headerName(page).click();
    const field = nameDialog(page).getByLabel("Name");
    await expect(field).toBeFocused();
    await field.fill("");
    await page.keyboard.press("a");
    await expect(field).toHaveValue("a");
    await page.keyboard.press("Escape");
    await expect(nameDialog(page)).toHaveCount(0);
    await page.waitForTimeout(400);
    expect(await lines(page, "acknowledged")).toEqual([]);
    await expect(page.locator(".bhead h2")).toHaveText("Not acknowledged 7");
    await page.keyboard.press("Control+a");               // a held key is not the shortcut
    await page.waitForTimeout(300);
    expect(await lines(page, "acknowledged")).toEqual([]);
    await page.keyboard.press("a");
    await expect.poll(async () => (await lines(page, "acknowledged")).map((e: any) => e.card)).toEqual(["A-009"]);
    await expect(page.locator(".bhead h2")).toHaveText("Not acknowledged 6");
  });

  test("opening a card writes one opened line, and opening it again writes a second", async ({ page }) => {
    await fresh(page, { front: "13:59:55" });
    await page.goto("/?t=13:59:55#/inbox");
    await ready(page);
    await page.waitForTimeout(300);
    expect(await lines(page, "opened")).toEqual([]);
    await strip(page, "A-009").locator("button.open").click();
    await expect.poll(async () => (await lines(page, "opened")).length).toBe(1);
    await strip(page, "A-009").locator("button.open").click();
    await expect.poll(async () => (await lines(page, "opened")).length).toBe(2);
    // the link "Open A-008" of the Nearby list opens a card too
    await strip(page, "A-010").locator("button.open").click();
    await panel(page).getByRole("link", { name: "Open A-008" }).click();
    await expect.poll(async () => (await lines(page, "opened")).map((e: any) => e.card)).toEqual(["A-009", "A-009", "A-010", "A-008"]);
    const written = await lines(page, "opened");
    expect(written.map((e: any) => [e.by, e.replay_time])).toEqual(Array(4).fill([NAME, "2018-03-11T13:59:55"]));
  });

  test("a page that is not started logs nothing when a card is opened", async ({ page }) => {
    await fresh(page, { name: null });
    await page.goto("/?t=13:59:55&open=A-009#/inbox");
    await ready(page);
    const asked: string[] = [];
    page.on("request", (r) => { if (r.method() === "POST") asked.push(r.url()); });
    await page.waitForTimeout(600);
    expect(asked).toEqual([]);
    expect((await session(page)).events).toEqual([]);
  });

  test("displayed lines: seven at the front 13:59:55, an eighth after Next alert", async ({ page }) => {
    await fresh(page, { front: "13:59:55" });
    const displayed = async () => (await lines(page, "displayed")) as any[];
    expect(await displayed()).toHaveLength(7);
    await page.goto("/#/inbox");
    await ready(page);
    await expect(clock(page)).toHaveText("13:59:55");
    await page.locator("footer").getByRole("button", { name: "Go to the next alert" }).click();
    await expect.poll(async () => (await displayed()).length).toBe(8);
    expect((await displayed()).at(-1).replay_time).toBe("2018-03-11T14:02:33");
  });

  test("the front is reported as the replay plays, and not twice for the same time", async ({ page }) => {
    await fresh(page);
    await page.goto("/?t=13:51:00#/inbox");
    await ready(page);
    await expect.poll(async () => (await lines(page, "displayed")).map((e: any) => e.card)).toEqual(["A-001"]);
    await expect.poll(async () => (await session(page)).front).toBe("2018-03-11T13:51:00");
    // the front stays what the server holds after a later load without t=
    await page.goto("/#/inbox");
    await expect(clock(page)).toHaveText("13:51:00");
  });

  test("a keyboard-only pass opens A-009 and acknowledges it", async ({ page }) => {
    await fresh(page, { front: "13:59:55" });
    await page.goto("/?t=13:59:55#/inbox");
    await ready(page);
    await page.evaluate(() => (document.activeElement as HTMLElement | null)?.blur());   // the top of the page; no mouse
    await tabTo(page, (name) => name.startsWith("Open A-009"));
    await page.keyboard.press("Enter");
    await expect(panel(page).locator("h2.atitle")).toHaveText("Unattended object");
    await tabTo(page, (name) => name.startsWith("Acknowledge"));   // the small key letter is part of the button
    await page.keyboard.press("Enter");
    await expect(page.locator('ol[aria-label="Acknowledged, not closed"] .cid')).toHaveText("A-009");
    expect((await lines(page, "opened")).map((e: any) => e.card)).toEqual(["A-009"]);
    expect((await lines(page, "acknowledged")).map((e: any) => e.card)).toEqual(["A-009"]);
  });

  test("a refused action shows the server's sentence in a band that can be hidden", async ({ page }) => {
    await fresh(page, { front: "13:59:55" });
    await page.route("**/api/events", (route) => route.fulfill({ status: 409, json: { error: "This is before the front (13:59:55). Nothing was logged." } }));
    await page.goto("/?t=13:59:55&open=A-009#/inbox");
    await ready(page);
    await expect(notice(page)).toHaveCount(0);
    await acknowledge(page).click();
    await expect(notice(page)).toHaveAttribute("role", "alert");
    await expect(notice(page).locator(".msg")).toHaveText("This is before the front (13:59:55). Nothing was logged.");
    await expect(page.locator(".bhead h2")).toHaveText("Not acknowledged 7");   // nothing changed on the screen
    await notice(page).getByRole("button", { name: "Hide this notice" }).click();
    await expect(notice(page)).toHaveCount(0);
  });

  test("a server that does not answer shows the band with the start command, and Try again clears it", async ({ page }) => {
    await fresh(page, { front: "13:59:55" });
    await page.goto("/?t=13:59:55&open=A-009#/inbox");
    await ready(page);
    await page.route("**/api/**", (route) => route.abort());
    await acknowledge(page).click();
    await expect(notice(page)).toContainText("The local server is not answering.");
    await expect(notice(page)).toContainText(START_COMMAND);
    await expect(page.locator(".bhead h2")).toHaveText("Not acknowledged 7");
    await page.route("**/api/**", (route) => route.abort());   // asking again while it is still down keeps the band
    await notice(page).getByRole("button", { name: "Try again" }).click();
    await expect(notice(page)).toContainText("The local server is not answering.");
    await page.unrouteAll({ behavior: "ignoreErrors" });
    await notice(page).getByRole("button", { name: "Try again" }).click();
    await expect(notice(page)).toHaveCount(0);
    await expect(page.locator(".bhead h2")).toHaveText("Not acknowledged 7");
  });

  test("the name button opens the dialog with the current name, and the focus comes back to it", async ({ page }) => {
    await fresh(page, { front: "13:59:55" });
    await page.goto("/?t=13:59:55&open=A-009#/inbox");
    await ready(page);
    const button = headerName(page);
    await expect(button).toHaveText(`On shift ${NAME}`);
    await button.click();
    const dialog = nameDialog(page);
    const field = dialog.getByLabel("Name");
    await expect(field).toHaveValue(NAME);
    await expect(field).toBeFocused();
    await expect(dialog.getByRole("button", { name: "Change the name" })).toBeVisible();
    await expect(dialog.getByRole("button", { name: "Cancel" })).toBeVisible();
    await page.keyboard.press("Escape");                 // Cancel is there, so Escape closes it
    await expect(dialog).toHaveCount(0);
    await expect(button).toBeFocused();
    await button.click();
    await dialog.getByRole("button", { name: "Cancel" }).click();
    await expect(dialog).toHaveCount(0);
    await expect(button).toBeFocused();
    await button.click();
    await field.fill("Second guard");
    await dialog.getByRole("button", { name: "Change the name" }).click();
    await expect(dialog).toHaveCount(0);
    await expect(button).toHaveText("On shift Second guard");
    await expect(button).toBeFocused();
    const written = await lines(page, "on_shift_changed");
    expect(written.map((e: any) => [e.name, e.was, e.by])).toEqual([["Second guard", NAME, "Second guard"]]);
    expect((await session(page)).on_shift).toBe("Second guard");
    await acknowledge(page).click();
    await expect(panel(page).locator(".pills .pill")).toHaveText("Acknowledged by Second guard at 13:59:55");
  });

  test("the strip of A-010 says the agent is adding context", async ({ page }) => {
    await visit(page, states.find((s) => s.name === "strip-agent-adding-context")!, "light");
    await expect(strip(page, "A-010").locator(".rec")).toHaveText("Shown at once. The agent is adding context.");
  });
});

// ---- closing --------------------------------------------------------------------------------------------

test.describe("closing", () => {
  const SENT = "Guard sent, handled on site";
  const OTHER = "Other, see the note";
  const form = (page: Page) => page.getByRole("form", { name: "Close this alert" });
  // the button is in the form, or (where the panel scrolls inside) in the bar under the panel's scrolling part
  const closeButton = (page: Page) => panel(page).getByRole("button", { name: "Close this alert", exact: true });
  /** The report is folded while the form is open: this opens it. */
  const unfold = async (page: Page) => { const b = report(page).getByRole("button", { name: "Report draft", exact: true }); if ((await b.getAttribute("aria-expanded")) === "false") await b.click(); };
  const notRightForm = (page: Page) => page.getByRole("form", { name: "Not right" });
  const report = (page: Page) => panel(page).locator("section.report");
  const closedLines = async (page: Page) => (await lines(page, "closed")) as any[];

  /** A fresh session with A-009 shown and acknowledged at 14:00:40, and the page open on it. */
  async function a009(page: Page, closes: Parameters<typeof fresh>[1] = {}) {
    await fresh(page, { front: "14:00:40", events: [{ type: "acknowledged", card: "A-009", at: "14:00:40" }], ...closes });
    await page.goto("/?t=14:00:40&open=A-009#/inbox");
    await ready(page);
  }
  async function a001(page: Page) {
    await fresh(page, { front: "13:59:55" });
    await page.goto("/?t=13:59:55&open=A-001#/inbox");
    await ready(page);
  }

  // A test that presses "Draft the report" answers the route itself. This one is the net under all of them: the
  // route that calls a model is never reached from a test.
  test.beforeEach(async ({ page }) => {
    await page.route("**/report-draft", (route) => route.abort());
  });

  test("a real incident: the button is off until a reason is chosen, then A-009 leaves the queue", async ({ page }) => {
    await a009(page);
    await expect(strip(page, "A-009")).toHaveCount(1);
    await panel(page).getByRole("button", { name: "Close with a reason" }).click();
    await expect(form(page)).toBeVisible();
    await expect(form(page).getByRole("radio", { name: /A real incident\. Logs the action: a guard checks the object in Waiting area in person\./ })).toBeChecked();
    await expect(form(page).getByRole("radio", { name: /A false alarm\. No action is logged\./ })).not.toBeChecked();
    await expect(form(page).locator("fieldset legend")).toHaveText("What was it?");
    await expect(form(page).getByLabel("Reason", { exact: true }).locator("option")).toHaveText(["Choose a reason", SENT, "Emergency services called", "Passed to the supervisor", OTHER]);
    await expect(form(page).locator("label[for]").filter({ hasText: /^Note/ })).toHaveText("Note (optional)");
    await expect(form(page)).toContainText(`Closed by ${NAME}, the name on shift. Change the name`);
    await expect(form(page).locator("p.fine")).toHaveText("Closing writes one decision to the session log. It cannot be changed afterwards.");
    await expect(closeButton(page)).toHaveAttribute("aria-disabled", "true");
    await closeButton(page).click({ force: true });             // nothing happens
    expect(await closedLines(page)).toEqual([]);
    await form(page).getByLabel("Reason", { exact: true }).selectOption(SENT);
    await expect(closeButton(page)).not.toHaveAttribute("aria-disabled", "true");
    await closeButton(page).click();
    await expect(strip(page, "A-009")).toHaveCount(0);
    await expect(panel(page).locator(".pills .pill")).toHaveText(`Closed by ${NAME} at 14:00:40`);
    await expect(panel(page).getByRole("button", { name: "Close with a reason" })).toHaveCount(0);
    await expect(form(page)).toHaveCount(0);
    const written = await closedLines(page);
    expect(written).toHaveLength(1);
    expect([written[0].what, written[0].reason, written[0].card, written[0].by]).toEqual(["real", SENT, "A-009", NAME]);
    expect(written[0].decisions.map((d: any) => [d.alert, d.decision])).toEqual([["A-009", "approve"]]);
  });

  test("a false alarm with the reason Other needs a note, and then there is no report", async ({ page }) => {
    await a009(page);
    await panel(page).getByRole("button", { name: "Close with a reason" }).click();
    await form(page).getByRole("radio", { name: /A false alarm/ }).check();
    await expect(form(page).getByLabel("Reason", { exact: true }).locator("option")).toHaveText(["Choose a reason", "Checked: nothing there", "Checked: authorised person or owner", "Camera mistake", OTHER]);
    await expect(report(page)).toContainText("No report for a false alarm. Your reason is kept in the shift log.");
    await form(page).getByLabel("Reason", { exact: true }).selectOption(OTHER);
    await expect(form(page).locator("label[for]").filter({ hasText: /^Note/ })).toHaveText("Note");
    await expect(closeButton(page)).toHaveAttribute("aria-disabled", "true");
    await form(page).getByLabel("Note").fill("A cleaner's bag.");
    await expect(closeButton(page)).not.toHaveAttribute("aria-disabled", "true");
    await closeButton(page).click();
    await expect(strip(page, "A-009")).toHaveCount(0);
    await expect(report(page).locator("p")).toHaveText("No report for a false alarm. Your reason is kept in the shift log.");
    await expect(report(page).locator("h3")).toHaveText("Report draft");
    const [line] = await closedLines(page);
    expect([line.what, line.reason, line.note]).toEqual(["false_alarm", OTHER, "A cleaner's bag."]);
    expect(line.decisions.map((d: any) => d.decision)).toEqual(["dismiss"]);
  });

  test("Confirm and close closes A-001 at once", async ({ page }) => {
    await a001(page);
    await panel(page).getByRole("button", { name: "Confirm and close" }).click();
    await expect(strip(page, "A-001")).toHaveCount(0);
    const [line] = await closedLines(page);
    expect([line.card, line.what, line.reason]).toEqual(["A-001", "confirm", "Explanation confirmed"]);
    expect(line.decisions.map((d: any) => d.decision)).toEqual(["confirm", "confirm", "confirm"]);
    await expect(panel(page).locator(".pills .pill")).toHaveText(`Closed by ${NAME} at 13:59:55`);
    await expect(report(page).locator("p")).toHaveText("No report for a false alarm. Your reason is kept in the shift log.");
    await expect(panel(page).getByRole("button", { name: "Confirm and close" })).toHaveCount(0);
  });

  test("Not right asks for a reason, then A-001 is a high alert that can be closed", async ({ page }) => {
    await a001(page);
    await panel(page).getByRole("button", { name: "Not right, treat as an alert" }).click();
    await expect(notRightForm(page)).toBeVisible();
    await expect(notRightForm(page).getByLabel("Why is it not right?")).toBeFocused();
    await expect(notRightForm(page)).toContainText("In your own words. It is kept in the shift log.");
    const treat = notRightForm(page).getByRole("button", { name: "Treat as an alert" });
    await expect(treat).toHaveAttribute("aria-disabled", "true");
    await notRightForm(page).getByRole("button", { name: "Cancel" }).click();
    await expect(notRightForm(page)).toHaveCount(0);
    await expect(panel(page).getByRole("button", { name: "Not right, treat as an alert" })).toBeFocused();
    await panel(page).getByRole("button", { name: "Not right, treat as an alert" }).click();
    await notRightForm(page).getByLabel("Why is it not right?").fill("Nobody booked the hall today.");
    await expect(treat).not.toHaveAttribute("aria-disabled", "true");
    await treat.click();
    await expect(notRightForm(page)).toHaveCount(0);
    const zone = page.locator("h3.grp", { hasText: "Closed zones" }).locator("xpath=following-sibling::*[1]");
    await expect(zone.locator(".cid", { hasText: "A-001" })).toHaveCount(1);
    await expect(strip(page, "A-001")).toContainText("High");
    await expect(strip(page, "A-001").locator(".w strong")).toHaveText("0 s");
    await expect(panel(page).getByRole("button", { name: "Close with a reason" })).toBeVisible();
    await expect(form(page)).toHaveCount(0);
    // a reopened card has no answer chosen at first
    await panel(page).getByRole("button", { name: "Close with a reason" }).click();
    await expect(form(page).getByRole("radio", { name: /A real incident/ })).not.toBeChecked();
    await expect(form(page).getByRole("radio", { name: /A false alarm/ })).not.toBeChecked();
    await form(page).getByRole("radio", { name: /A real incident/ }).check();
    await form(page).getByLabel("Reason", { exact: true }).selectOption("Passed to the supervisor");
    await closeButton(page).click();
    await expect(strip(page, "A-001")).toHaveCount(0);
    expect((await lines(page, "reopened")).map((e: any) => [e.card, e.reason])).toEqual([["A-001", "Nobody booked the hall today."]]);
    expect((await closedLines(page)).map((e: any) => [e.card, e.what])).toEqual([["A-001", "real"]]);
  });

  test("the keys C and N", async ({ page }) => {
    await a009(page);
    await page.keyboard.press("c");
    await expect(form(page)).toBeVisible();
    await expect(form(page).getByRole("radio", { name: /A real incident/ })).toBeFocused();
    // no key acts while a field has the focus
    const note = form(page).getByLabel("Note");
    await note.focus();
    await page.keyboard.type("c n");
    await expect(note).toHaveValue("c n");
    await form(page).getByLabel("Reason", { exact: true }).focus();
    await page.keyboard.press("n");
    await page.waitForTimeout(300);
    expect(await closedLines(page)).toEqual([]);
    expect(await lines(page, "reopened")).toEqual([]);
    await page.keyboard.press("Control+c");
    await expect(form(page)).toBeVisible();

    await a001(page);
    await page.keyboard.press("n");
    await expect(notRightForm(page)).toBeVisible();
    const why = notRightForm(page).getByLabel("Why is it not right?");
    await expect(why).toBeFocused();
    await expect(why).toHaveValue("");                        // the key N is not typed into the field
    await page.keyboard.type("no c here");
    await expect(why).toHaveValue("no c here");
    await page.waitForTimeout(300);
    expect(await closedLines(page)).toEqual([]);
    await notRightForm(page).getByRole("button", { name: "Cancel" }).click();
    await page.evaluate(() => (document.activeElement as HTMLElement | null)?.blur());
    await page.keyboard.press("c");
    await expect(strip(page, "A-001")).toHaveCount(0);
    expect((await closedLines(page)).map((e: any) => [e.card, e.what])).toEqual([["A-001", "confirm"]]);
  });

  test("A-015 and A-008 on the same camera are closed with one press", async ({ page }) => {
    const run = "20261204-141838";
    await fresh(page, { run });
    await page.goto(`/?run=${run}&t=12:03:30&open=A-015#/inbox`);
    await ready(page);
    await panel(page).getByRole("button", { name: "Close with a reason" }).click();
    const same = form(page).getByRole("checkbox", { name: "Close A-008 with the same reason" });
    await expect(same).not.toBeChecked();
    await form(page).getByLabel("Reason", { exact: true }).selectOption(SENT);
    await same.check();
    await closeButton(page).click();
    await expect(strip(page, "A-015")).toHaveCount(0);
    await expect(strip(page, "A-008")).toHaveCount(0);
    const written = ((await (await page.request.get(`/api/session?run=${run}`)).json()).events as any[]).filter((e) => e.type === "closed");
    expect(written.map((e) => [e.card, e.what, e.reason])).toEqual([["A-015", "real", SENT], ["A-008", "real", SENT]]);
  });

  test("a keyboard-only pass: open A-009, acknowledge, open the form, choose a reason and close", async ({ page }) => {
    await fresh(page, { front: "14:00:40" });
    await page.goto("/?t=14:00:40#/inbox");
    await ready(page);
    await page.evaluate(() => (document.activeElement as HTMLElement | null)?.blur());
    await tabTo(page, (name) => name.startsWith("Open A-009"));
    await page.keyboard.press("Enter");
    await expect(panel(page).locator("h2.atitle")).toHaveText("Unattended object");
    await page.keyboard.press("a");
    await expect(page.locator('ol[aria-label="Acknowledged, not closed"] .cid')).toHaveText("A-009");
    await page.keyboard.press("c");
    await expect(form(page).getByRole("radio", { name: /A real incident/ })).toBeFocused();
    await page.keyboard.press("Tab");
    await expect(form(page).getByLabel("Reason", { exact: true })).toBeFocused();
    await page.keyboard.type("Guard sent");
    await expect(form(page).getByLabel("Reason", { exact: true })).toHaveValue(SENT);
    await tabTo(page, (name) => name === "Close this alert");
    await page.keyboard.press("Enter");
    await expect(strip(page, "A-009")).toHaveCount(0);
    expect((await closedLines(page)).map((e: any) => [e.card, e.what, e.reason])).toEqual([["A-009", "real", SENT]]);
  });

  test("the facts of A-009 are on screen while the form is open", async ({ page }) => {
    await fresh(page, { front: "14:00:40" });
    await page.goto("/?t=14:00:40&open=A-009#/inbox");
    await ready(page);
    await expect(report(page)).toHaveCount(0);                 // not before the form is open
    await panel(page).getByRole("button", { name: "Close with a reason" }).click();
    await expect(report(page).locator("h3").first()).toHaveText("Report draft");
    await expect(report(page).getByRole("button", { name: "Report draft", exact: true })).toHaveAttribute("aria-expanded", "false");   // folded while the form is open
    await unfold(page);
    await expect(report(page)).toContainText("Incident report A-009: Unattended object. The facts below come from the run files. No model wrote any of it.");
    const fields = report(page).locator("dl.kv").first();
    await expect(fields.locator("dt")).toHaveText(["Incident id", "Site", "Camera and zone", "Event type", "First seen (site time)", "Priority", "Agent verdict", "Decision", "Guard's note"]);
    await expect(fields.locator("dd")).toHaveText(["CAM-05-hint-0053", "Demo site (real clips)", "CAM-05, Waiting area", "Unattended object", "13:58:50", "Medium", "Sent to the guard", "Set when you close", "Set when you close"]);
    await expect(report(page).locator("dl.kv.times dt")).toHaveText(["13:58:50", "13:59:30", "13:59:42"]);
    await expect(report(page).locator("dl.kv.times dd")).toHaveText(["Camera first saw it.", "Sent to the agent.", "Shown to the guard."]);
    await expect(report(page)).toContainText("Second look at the clip, 13:58:45 to 13:59:15.");
    await expect(report(page)).toContainText("Set when you close: the logged action, or none.");
    await expect(report(page).locator(".slot")).toHaveCount(0);       // no Summary box and no Checks box before a draft
    await expect(report(page)).toContainText(`Reviewed by: ${NAME}. Draft: needs sign-off by the reviewer.`);
    await expect(report(page)).toContainText("Optional: draft a summary with the model, about 1 cent.");
    // an acknowledge changes the timeline, and a close the decision and the action
    await form(page).getByLabel("Reason", { exact: true }).selectOption(SENT);
    await closeButton(page).click();
    await expect(report(page).locator("dl.kv").first().locator("dd").nth(7)).toHaveText(`A real incident, closed by ${NAME}`);
    await expect(report(page).locator("dl.kv").first().locator("dd").nth(8)).toHaveText("No note.");
    await expect(report(page)).toContainText("A guard checks the object in Waiting area in person. It is not moved before it is checked.");
    await expect(report(page).locator("dl.kv.times dd").last()).toHaveText(`Closed by ${NAME}: ${SENT}.`);
    await expect(report(page).getByRole("button", { name: /Draft/ })).toHaveCount(0);
  });

  const DRAFT = {
    title: "Unattended bag", summary: "A person left a black bag by the bench at 13:58:59. The guard was asked to check it.",
    timeline: [], context_checked: [], open_points: [], flags: [], checks: "All times and cameras match the evidence.",
  };

  test("the draft: its summary and checks are shown, and the button says Draft it again", async ({ page }) => {
    await a009(page);
    const asked: any[] = [];
    await page.route("**/report-draft", async (route) => { asked.push(route.request().postDataJSON()); await route.fulfill({ json: DRAFT }); });
    await panel(page).getByRole("button", { name: "Close with a reason" }).click();
    await unfold(page);
    await report(page).getByRole("button", { name: "Draft the report" }).click();
    await expect(report(page).locator(".slot").first()).toHaveText(DRAFT.summary);
    await expect(report(page).locator("h4", { hasText: "Summary, written by the model" })).toBeVisible();
    await expect(report(page).locator("h4", { hasText: "Checks" }).locator("xpath=..")).toContainText(DRAFT.checks);
    await expect(report(page).getByRole("button", { name: "Draft it again" })).toBeVisible();
    await expect(report(page)).toContainText("About 1 cent each time.");
    expect(asked).toEqual([{ run: "20261204-121359-r1", confirm_paid: true }]);
    // the draft stays while the answer is switched to a false alarm and back
    await form(page).getByRole("radio", { name: /A false alarm/ }).check();
    await expect(report(page)).toContainText("No report for a false alarm.");
    await form(page).getByRole("radio", { name: /A real incident/ }).check();
    await expect(report(page).locator(".slot").first()).toHaveText(DRAFT.summary);
  });

  test("a failed draft shows the server's sentence, the facts stay, and Try again asks again", async ({ page }) => {
    await a009(page);
    let calls = 0;
    await page.route("**/report-draft", async (route) => {
      calls += 1;
      await route.fulfill(calls === 1
        ? { status: 502, json: { error: "The report text was not drafted. RuntimeError: The service did not answer." } }
        : { json: DRAFT });
    });
    await panel(page).getByRole("button", { name: "Close with a reason" }).click();
    await unfold(page);
    await report(page).getByRole("button", { name: "Draft the report" }).click();
    const warn = report(page).locator(".warn");
    await expect(warn).toHaveAttribute("role", "alert");
    await expect(warn).toHaveText("The report text was not drafted. RuntimeError: The service did not answer. The report keeps its facts. You can close the alert now and draft later.");
    await expect(warn.locator("strong")).toHaveText("The report text was not drafted.");
    await expect(report(page).locator("dl.kv").first()).toContainText("CAM-05-hint-0053");
    await report(page).getByRole("button", { name: "Try again" }).click();
    await expect(report(page).locator(".slot").first()).toHaveText(DRAFT.summary);
    await expect(warn).toHaveCount(0);
    expect(calls).toBe(2);
  });

  test("while the model is writing, a status line is shown and the button is off", async ({ page }) => {
    await a009(page);
    let release = () => {};
    const held = new Promise<void>((resolve) => { release = resolve; });
    await page.route("**/report-draft", async (route) => { await held; await route.fulfill({ json: DRAFT }); });
    await panel(page).getByRole("button", { name: "Close with a reason" }).click();
    await unfold(page);
    await report(page).getByRole("button", { name: "Draft the report" }).click();
    const status = report(page).getByRole("status");
    await expect(status).toHaveText("The model is writing the report text. This calls a model, about 1 cent.");
    await expect(report(page).getByRole("button", { name: "Draft the report" })).toHaveAttribute("aria-disabled", "true");
    release();
    await expect(status).toHaveCount(0);
    await expect(report(page).locator(".slot").first()).toHaveText(DRAFT.summary);
  });

  test("a refused close shows the server's sentence in the form, and the form stays", async ({ page }) => {
    await a009(page);
    await page.route("**/api/cards/*/close", (route) => route.fulfill({ status: 409, json: { error: "A-009 is already closed." } }));
    await panel(page).getByRole("button", { name: "Close with a reason" }).click();
    await form(page).getByLabel("Reason", { exact: true }).selectOption(SENT);
    await closeButton(page).click();
    await expect(panel(page).getByRole("alert")).toHaveText("A-009 is already closed.");      // in the form, or in the bar under it
    await expect(form(page)).toBeVisible();
    await expect(strip(page, "A-009")).toHaveCount(1);
    expect(await closedLines(page)).toEqual([]);
  });

  test("Cancel closes the form and gives the focus back to the button", async ({ page }) => {
    await a009(page);
    await panel(page).getByRole("button", { name: "Close with a reason" }).click();
    await panel(page).getByRole("button", { name: "Cancel", exact: true }).click();
    await expect(form(page)).toHaveCount(0);
    await expect(report(page)).toHaveCount(0);
    await expect(panel(page).getByRole("button", { name: "Close with a reason" })).toBeFocused();
  });

  test("Change the name in the form opens the name dialog and keeps the form", async ({ page }) => {
    await a009(page);
    await panel(page).getByRole("button", { name: "Close with a reason" }).click();
    await form(page).getByLabel("Reason", { exact: true }).selectOption(SENT);
    await form(page).getByRole("link", { name: "Change the name" }).click();
    await expect(nameDialog(page)).toBeVisible();
    await nameDialog(page).getByLabel("Name").fill("Second guard");
    await page.keyboard.press("Enter");
    await expect(nameDialog(page)).toHaveCount(0);
    await expect(form(page)).toContainText("Closed by Second guard, the name on shift.");
    await expect(form(page).getByLabel("Reason", { exact: true })).toHaveValue(SENT);
    await closeButton(page).click();
    expect((await closedLines(page)).map((e: any) => e.by)).toEqual(["Second guard"]);
  });
});

// ---- looking back, the front, Reset session --------------------------------------------------------------

test.describe("looking back", () => {
  const FRONT = { front: "13:59:55" };
  const bar = (page: Page) => page.locator("footer");
  const band = (page: Page) => page.locator(".band.look");
  const tape = (page: Page) => page.locator("footer .tape");
  const returnBar = (page: Page) => bar(page).getByRole("button", { name: "Return to the front" });
  const previous = (page: Page) => bar(page).getByRole("button", { name: "Go to the previous alert" });
  const next = (page: Page) => bar(page).getByRole("button", { name: "Go to the next alert" });
  const form = (page: Page) => page.getByRole("form", { name: "Close this alert" });
  const WORDS = "Looking back at 13:53:20. This is what the screen showed then. The replay front stays at 13:59:55. Nothing you do here is logged, and Acknowledge and Close are off.";

  /** A session with the front at 13:59:55 on the server, then the page. */
  async function load(page: Page, path: string) {
    await fresh(page, FRONT);
    await page.goto(path);
    await ready(page);
  }

  test("the name on shift cannot be changed while looking back: no line is written", async ({ page }) => {
    await load(page, "/?look=13:53:20#/inbox");
    await expect(band(page)).toBeVisible();
    const name = page.getByRole("button", { name: /^On shift Guard on duty/ });
    await expect(name).toHaveAttribute("aria-disabled", "true");
    const before = (await (await page.request.get("/api/session")).json()).events.length;
    await name.click({ force: true });
    await expect(page.getByRole("dialog")).toHaveCount(0);
    expect((await (await page.request.get("/api/session")).json()).events.length).toBe(before);
    await returnBar(page).click();
    await expect(name).not.toHaveAttribute("aria-disabled", "true");
    await name.click();
    await expect(page.getByRole("dialog", { name: "Who is on shift?" })).toBeVisible();
  });

  /** What the queue shows: the card ids and the waiting times of the first bay, in order. */
  const queue = (page: Page) => page.locator(`${FIRST_BAY} .strip`).evaluateAll((rows) =>
    rows.map((r) => `${r.querySelector(".cid")?.textContent} ${r.querySelector(".w strong")?.textContent}`));

  /** A click on the tape at a time of the run (the second in the middle, so the whole second is the one asked for). */
  async function clickTape(page: Page, second: number, duration = 840) {
    const box = (await tape(page).boundingBox())!;
    await tape(page).click({ position: { x: (box.width * (second + 0.5)) / duration, y: box.height / 2 } });
  }

  test("?look= shows the screen at that time: the band, the clock, the strips, the tall tape and Return to the front", async ({ page }) => {
    await load(page, "/?look=13:53:20#/inbox");
    await expect(band(page)).toHaveAttribute("role", "status");
    await expect(band(page).locator(".msg")).toHaveText(WORDS);
    await expect(band(page).locator(".msg strong")).toHaveText("Looking back at 13:53:20.");
    await expect(band(page).getByRole("button", { name: "Return to the front, 13:59:55" })).toHaveClass(/\bbbtn\b.*\bsolid\b/);
    await expect(clock(page)).toHaveText("13:53:20");
    await expect(page.locator(`${FIRST_BAY} .cid`)).toHaveText(["A-002", "A-003", "A-001"]);
    await expect(page.locator(`${FIRST_BAY} .w strong`)).toHaveText(["1 min 40 s", "1 min 37 s", "3 min 9 s"]);
    await expect(page.locator(".bhead > span")).toHaveText("2 high, 1 explained by records");
    await expect(tape(page)).toHaveClass(/\btall\b/);
    await expect(tape(page).locator(".flag")).toHaveText(["Looking at 13:53:20", "Front 13:59:55"]);
    await expect(tape(page).locator(".now")).toHaveCount(2);
    await expect(tape(page).locator(".now.look")).toHaveCount(1);
    await expect(bar(page).locator(".ctl").first().getByRole("button").first()).toHaveText("Return to the front");
    await expect(bar(page).getByRole("button", { name: /^(Pause|Play) the replay/ })).toHaveCount(0);
    await expect(bar(page).locator("p.sr")).toContainText("You are looking back at 13:53:20. The replay front is at 13:59:55.");
    await expect(tape(page)).toHaveAttribute("aria-hidden", "true");
  });

  test("at the front there is no band, the tape is the short one, and the first control is Pause or Play", async ({ page }) => {
    await load(page, "/#/inbox");
    await expect(band(page)).toHaveCount(0);
    await expect(tape(page)).not.toHaveClass(/\btall\b/);
    await expect(tape(page).locator(".flag")).toHaveCount(0);
    await expect(bar(page).getByRole("button", { name: "Play the replay" })).toBeVisible();
  });

  test("an open card while looking back: its words say it was at that time, and nothing can be done", async ({ page }) => {
    await load(page, "/?look=13:53:20&open=A-002#/inbox");
    const p = panel(page);
    await expect(p.locator(".pill")).toHaveText("Not acknowledged, waiting 1 min 40 s at that time");
    const ack = p.getByRole("button", { name: "Acknowledge" });
    const close = p.getByRole("button", { name: "Close with a reason" });
    await expect(ack).toHaveAttribute("aria-disabled", "true");
    await expect(close).toHaveAttribute("aria-disabled", "true");
    await expect(p.locator("section.part .fine", { hasText: "Off while looking back." })).toHaveText("Off while looking back. Return to the front to act.");
    await expect(p.locator(".rail li").last()).toContainText("Not shown while you are looking back at 13:53:20.");
    await expect(p.getByRole("button", { name: /Draft/ })).toHaveCount(0);
    const before = (await session(page)).events.length;
    for (const key of ["a", "c", "n"]) await page.keyboard.press(key);
    await ack.click({ force: true });         // Playwright counts aria-disabled as not clickable; a person can still press it
    await close.click({ force: true });
    await page.waitForTimeout(500);
    await expect(form(page)).toHaveCount(0);
    await expect(page.getByRole("form", { name: "Not right" })).toHaveCount(0);
    await expect(p.locator(".pill")).toHaveText("Not acknowledged, waiting 1 min 40 s at that time");
    expect((await session(page)).events.length).toBe(before);
  });

  test("acceptance 13: nothing is sent while looking back, and Return to the front gives the same queue", async ({ page }) => {
    await load(page, "/#/inbox");
    const count = async () => (await session(page)).events.length;
    const lineCount = await count();
    const atFront = await queue(page);
    expect(atFront).toHaveLength(7);
    const sent: string[] = [];
    page.on("request", (r) => { if (r.method() !== "GET") sent.push(`${r.method()} ${new URL(r.url()).pathname}`); });
    await clickTape(page, 200);                                   // a click on the bare tape behind the front
    await expect(band(page).locator("strong")).toHaveText("Looking back at 13:53:20.");
    await strip(page, "A-002").locator("button.open").click();
    await strip(page, "A-003").locator("button.open").click();
    await expect(panel(page).locator("h2.atitle")).toBeVisible();
    for (const key of ["a", "c", "n", "A", "C"]) await page.keyboard.press(key);
    for (const name of ["Acknowledge", "Close with a reason", "Not right, treat as an alert"]) {
      const button = panel(page).getByRole("button", { name });
      if (await button.count()) await button.first().click({ force: true });
    }
    await page.waitForTimeout(1000);
    expect(await count()).toBe(lineCount);
    expect(sent).toEqual([]);
    await returnBar(page).click();
    await expect(band(page)).toHaveCount(0);
    await expect(clock(page)).toHaveText("13:59:55");
    await expect.poll(() => queue(page)).toEqual(atFront);
    await page.waitForTimeout(500);
    expect(await count()).toBe(lineCount);
    expect(sent).toEqual([]);
    expect((await session(page)).front).toBe("2018-03-11T13:59:55");   // the front never went back
  });

  test("Previous alert looks back from card to card, Next alert comes forward again and the last step returns to the front", async ({ page }) => {
    await load(page, "/#/inbox");
    const model = (await session(page)).model;
    const times: string[] = [...new Set<number>(model.cards.filter((c: any) => c.appears_at < 595).map((c: any) => c.appears_at))]
      .sort((a, b) => b - a)
      .map((s) => new Date(Date.UTC(2018, 2, 11, 13, 50, s)).toISOString().slice(11, 19));
    expect(times.slice(0, 2)).toEqual(["13:59:53", "13:59:42"]);
    for (const t of times) {
      await previous(page).click();
      await expect(clock(page)).toHaveText(t);
      await expect(band(page).locator("strong")).toHaveText(`Looking back at ${t}.`);
    }
    await expect(previous(page)).toHaveAttribute("aria-disabled", "true");
    await previous(page).click({ force: true });
    await expect(clock(page)).toHaveText(times[times.length - 1]);
    for (const t of [...times].reverse().slice(1)) {
      await next(page).click();
      await expect(clock(page)).toHaveText(t);
      await expect(band(page)).toHaveCount(1);
    }
    await next(page).click();                                       // nothing earlier than the front is left
    await expect(band(page)).toHaveCount(0);
    await expect(clock(page)).toHaveText("13:59:55");
    await expect(previous(page)).not.toHaveAttribute("aria-disabled", "true");
  });

  test("a click on a mark looks back at its time; a click ahead of the front moves the front", async ({ page }) => {
    await load(page, "/#/inbox");
    await page.locator(".tape .mk").first().click();
    await expect(band(page).locator("strong")).toHaveText("Looking back at 13:50:11.");
    await expect(clock(page)).toHaveText("13:50:11");
    await expect(tape(page)).toHaveClass(/\btall\b/);
    await returnBar(page).click();
    await expect(band(page)).toHaveCount(0);
    await clickTape(page, 798);                                       // 95% of the tape
    await expect(band(page)).toHaveCount(0);
    await expect(clock(page)).toHaveText("14:03:18");
    await expect.poll(async () => (await session(page)).front).toBe("2018-03-11T14:03:18");
  });

  test("a click ahead of the front while looking back moves the front and ends the look", async ({ page }) => {
    await load(page, "/?look=13:53:20#/inbox");
    await clickTape(page, 700);
    await expect(band(page)).toHaveCount(0);
    await expect(clock(page)).toHaveText("14:01:40");
  });

  test("a drag on the tape follows the pointer behind the front and never moves the front back", async ({ page }) => {
    await load(page, "/#/inbox");
    await tape(page).scrollIntoViewIfNeeded();        // the mouse does not scroll the page by itself
    // the tape changes its width when the bar shows Return to the front, so it is measured again at every move
    const moveTo = async (second: number, steps = 1) => {
      const box = (await tape(page).boundingBox())!;
      await page.mouse.move(box.x + (box.width * (second + 0.5)) / 840, box.y + box.height / 2, { steps });
    };
    await moveTo(300);
    await page.mouse.down();
    await expect(clock(page)).toHaveText("13:55:00");
    await moveTo(250, 4);
    await expect(clock(page)).toHaveText("13:54:10");
    await moveTo(120, 4);
    await expect(clock(page)).toHaveText("13:52:00");
    await moveTo(800, 6);                             // past the front: back to the front, which does not move
    await expect(band(page)).toHaveCount(0);
    await expect(clock(page)).toHaveText("13:59:55");
    await page.mouse.up();
    expect((await session(page)).front).toBe("2018-03-11T13:59:55");
    await expect(clock(page)).toHaveText("13:59:55");
  });

  test("pressing Play while looking back returns to the front first, and the clock goes on from there", async ({ page }) => {
    // The bar has no Play button while looking back. Starting the shift does press Play, and a look is already in the address.
    await fresh(page, { name: null });
    await page.goto("/?t=13:59:55&look=13:53:20#/inbox");
    await ready(page);
    await expect(band(page)).toBeVisible();
    await nameDialog(page).getByLabel("Name").fill(NAME);
    await page.keyboard.press("Enter");
    await expect(nameDialog(page)).toHaveCount(0);
    await expect(band(page)).toHaveCount(0);
    await expect(clock(page)).not.toHaveText("13:53:20");
    await expect(clock(page)).toHaveText(/^13:59:5[5-9]$|^14:00:/);
    await expect(bar(page).getByRole("button", { name: "Pause the replay" })).toBeVisible();
  });

  test("Return to the front keeps the replay paused", async ({ page }) => {
    await load(page, "/?look=13:53:20#/inbox");
    await returnBar(page).click();
    await expect(bar(page).getByRole("button", { name: "Play the replay" })).toBeVisible();
    await page.waitForTimeout(1200);
    await expect(clock(page)).toHaveText("13:59:55");
  });

  test("the Shift log and the Site rules views show the band too", async ({ page }) => {
    for (const view of ["log", "rules"]) {
      await load(page, `/?look=13:53:20#/${view}`);
      await expect(band(page).locator(".msg")).toHaveText(WORDS);
      await expect(clock(page)).toHaveText("13:53:20");
    }
  });

  test("the two flags stay apart when the view is close to the front", async ({ page }) => {
    await load(page, "/?look=13:59:50#/inbox");
    const flags = tape(page).locator(".flag");
    await expect(flags).toHaveText(["Looking at 13:59:50", "Front 13:59:55"]);
    const [a, b] = await flags.evaluateAll((els) => els.map((e) => e.getBoundingClientRect().toJSON()));
    expect(a.right).toBeLessThanOrEqual(b.left);
  });

  test("the flags are centred on their lines when there is room", async ({ page }) => {
    await load(page, "/?look=13:53:20#/inbox");
    const flag = tape(page).locator(".flag").first();
    const line = tape(page).locator(".now.look");
    const [f, l] = [await flag.boundingBox(), await line.boundingBox()];
    expect(Math.abs(f!.x + f!.width / 2 - (l!.x + l!.width / 2))).toBeLessThan(2);
  });
});

test.describe("Reset session", () => {
  const dialog = (page: Page) => page.getByRole("alertdialog", { name: "Reset this session?" });
  const open = (page: Page) => page.locator("footer").getByRole("button", { name: "Reset session: clear the session log and start this recording again" });

  test("it asks first, keeps the focus inside, and Escape gives the focus back to the button", async ({ page }) => {
    await fresh(page, { front: "13:59:55" });
    await page.goto("/#/inbox");
    await ready(page);
    await open(page).click();
    await expect(dialog(page)).toBeVisible();
    await expect(dialog(page)).toHaveAttribute("aria-modal", "true");
    await expect(dialog(page).locator("p")).toHaveText("The session log is cleared: every acknowledge, close and opened card of this session. The recording starts again at 13:50:00. The recorded run and the rules are not touched.");
    await expect(dialog(page).getByRole("button")).toHaveText(["Reset session", "Cancel"]);
    expect(await insideDialog(page)).toBe(true);
    for (let i = 0; i < 5; i++) { await page.keyboard.press("Tab"); expect(await insideDialog(page)).toBe(true); }
    for (let i = 0; i < 5; i++) { await page.keyboard.press("Shift+Tab"); expect(await insideDialog(page)).toBe(true); }
    await page.keyboard.press("Escape");
    await expect(dialog(page)).toHaveCount(0);
    await expect(open(page)).toBeFocused();
    expect((await session(page)).events.length).toBeGreaterThan(1);       // nothing was reset
    await open(page).click();
    await dialog(page).getByRole("button", { name: "Cancel" }).click();
    await expect(dialog(page)).toHaveCount(0);
    await expect(open(page)).toBeFocused();
  });

  test("confirming starts the recording again: the clock at the start, an empty queue, one session_start line", async ({ page }) => {
    await fresh(page, { front: "13:59:55", events: [{ type: "acknowledged", card: "A-009", at: "13:59:55" }] });
    await page.goto("/?open=A-009#/inbox");
    await ready(page);
    expect((await session(page)).events.length).toBeGreaterThan(5);
    await open(page).click();
    await dialog(page).getByRole("button", { name: "Reset session" }).click();
    await expect(dialog(page)).toHaveCount(0);
    await expect(clock(page)).toHaveText(/^13:50:0\d$/);
    await expect(page.locator("section.board .strip")).toHaveCount(0);
    await expect(page.locator("p.empty").first()).toHaveText("No alerts. All 7 cameras are being analysed.");
    await expect(page.locator("article.detail")).toContainText("No alert is open");
    expect(page.url()).not.toContain("open=");
    await expect(page.locator("footer").getByRole("button", { name: "Pause the replay" })).toBeVisible();     // it plays again
    const now = await session(page);
    expect(now.events.map((e: any) => [e.type, e.by])).toEqual([["session_start", NAME]]);
    expect(now.on_shift).toBe(NAME);
    await expect(headerName(page)).toContainText(NAME);
  });

  test("a reset while looking back clears the view too", async ({ page }) => {
    await fresh(page, { front: "13:59:55" });
    await page.goto("/?look=13:53:20#/inbox");
    await ready(page);
    await open(page).click();
    await dialog(page).getByRole("button", { name: "Reset session" }).click();
    await expect(dialog(page)).toHaveCount(0);
    await expect(page.locator(".band.look")).toHaveCount(0);
    await expect(clock(page)).toHaveText(/^13:50:0\d$/);
  });

  test("a refused reset keeps the dialog open and shows the server's sentence", async ({ page }) => {
    await fresh(page, { front: "13:59:55" });
    await page.goto("/#/inbox");
    await ready(page);
    await page.route("**/api/session/reset", (route) => route.fulfill({ status: 500, json: { error: "The session folder is not inside the data folder, so it was not deleted." } }));
    await open(page).click();
    await dialog(page).getByRole("button", { name: "Reset session" }).click();
    await expect(dialog(page).getByRole("alert")).toHaveText("The session folder is not inside the data folder, so it was not deleted.");
    await expect(dialog(page)).toBeVisible();
    await expect(clock(page)).toHaveText("13:59:55");
  });
});

test.describe("the report draft goes through the session queue", () => {
  const DRAFTED = {
    title: "Unattended bag", summary: "A person left a black bag by the bench at 13:58:59. The guard was asked to check it.",
    timeline: [], context_checked: [], open_points: [], flags: [], checks: "All times and cameras match the evidence.",
    front: "2018-03-11T14:00:40",
    events: [{ type: "report_drafted", replay_time: "2018-03-11T14:00:40", wall_time: "2026-12-06T10:00:00", by: NAME, card: "A-009", flags: 0 }],
  };

  test("a call made while the draft is written waits for the answer, then goes on", async ({ page }) => {
    await fresh(page, { front: "14:00:40", events: [{ type: "acknowledged", card: "A-009", at: "14:00:40" }] });
    let release = () => {};
    const held = new Promise<void>((resolve) => { release = resolve; });
    const order: string[] = [];
    // The test answers the draft itself, so no request reaches a model; the server also runs with --no-model.
    await page.route("**/report-draft", async (route) => {
      order.push("draft asked");
      await held;
      order.push("draft answered");
      await route.fulfill({ json: DRAFTED });
    });
    page.on("request", (r) => { if (r.method() === "POST" && r.url().endsWith("/api/events")) order.push("event sent"); });
    try {
      await page.goto("/?t=14:00:40&open=A-009#/inbox");
      await ready(page);
      await panel(page).getByRole("button", { name: "Close with a reason" }).click();
      await panel(page).getByRole("button", { name: "Report draft", exact: true }).click();      // the report is folded while the form is open
      await panel(page).getByRole("button", { name: "Draft the report" }).click();
      await expect.poll(() => order).toEqual(["draft asked"]);
      await strip(page, "A-010").locator("button.open").click();      // writes an opened line: it must wait
      await page.waitForTimeout(600);
      expect(order).toEqual(["draft asked"]);
    } finally {
      release();                                                       // the held request is always answered
    }
    await expect.poll(() => order).toEqual(["draft asked", "draft answered", "event sent"]);
  });
});

test.describe("shift log and notices", () => {
  const logRows = (page: Page) => page.locator("ol.logt > li:not(.hd)");
  const chip = (page: Page, name: string) => page.locator('[aria-label="Show"]').getByRole("button", { name, exact: true });
  const band = (page: Page) => page.locator(".band.high");
  const hide = (page: Page) => band(page).getByRole("button", { name: "Hide this notice" });
  const bar = (page: Page) => page.locator("footer");
  const tones = (page: Page) => page.evaluate(() => (window as any).__tones as number);
  const panelTitle = (page: Page) => page.locator("article.detail h2.atitle");

  /** A stand-in for AudioContext that counts the tones. Set before the page loads. */
  async function countTones(page: Page) {
    await page.addInitScript(() => {
      const w = window as any;
      w.__tones = 0;
      const param = () => ({ value: 0, setValueAtTime() {}, linearRampToValueAtTime() {}, exponentialRampToValueAtTime() {} });
      class Stub {
        currentTime = 0; state = "running"; destination = {};
        createOscillator() { w.__tones++; return { type: "sine", frequency: param(), connect() {}, disconnect() {}, start() {}, stop() {} }; }
        createGain() { return { gain: param(), connect() {}, disconnect() {} }; }
        resume() { return Promise.resolve(); }
        close() { return Promise.resolve(); }
      }
      w.AudioContext = Stub;
      w.webkitAudioContext = Stub;
    });
  }
  const soundOff = (page: Page) => page.addInitScript(() => localStorage.setItem("gs.sound", "off"));

  test("the shift log at 14:02:40 has the newest row first and the session start last, with the guard's name on its lines", async ({ page }) => {
    await guardLines()(page);
    await page.goto("/?t=14:02:40#/log");
    await ready(page);
    await expect(page.locator("h1")).toHaveCount(1);
    await expect(page.locator("h1")).toHaveText("Shift log");
    await expect(page.locator("ol.logt")).toHaveAttribute("aria-label", "Shift log, newest first");
    const first = logRows(page).first();
    await expect(first.locator(".num")).toHaveText("14:02:37");
    await expect(first.locator(".kind")).toHaveText("Alert");
    await expect(first.locator(".who2")).toHaveText("Agent");
    await expect(first.locator(".what")).toHaveText("A-011 shown: person in a closed zone, CAM-07 Stairwell door. High. The agent read the badge log and the roster first, 4.4 s.");
    await expect(logRows(page).last().locator(".what")).toHaveText(/^Session started on run 20261204-121359-r1\. Active rules: R-001 /);
    await expect(logRows(page).last().locator(".what strong")).toHaveText("Session started");
    for (const kind of ["Opened", "Acknowledged", "Closed"]) {
      const row = logRows(page).filter({ has: page.locator(".kind", { hasText: kind }) });
      await expect(row).toHaveCount(1);
      await expect(row.locator(".who2")).toHaveText("Guard on duty");
    }
    await expect(logRows(page).filter({ has: page.locator(".kind", { hasText: "Closed" }) }).locator(".what"))
      .toHaveText("A-009 closed as a real incident. Reason: Guard sent, handled on site.");
    await expect(page.locator("ol.logt > li.hd")).toHaveAttribute("aria-hidden", "true");
    await expect(page.locator('nav[aria-label="Views"] a[aria-current="page"]')).toHaveText("Shift log");
  });

  test("the filters keep their rows, the pressed chip says so, and an empty filter says it", async ({ page }) => {
    await guardLines()(page);
    await page.goto("/?t=14:02:40#/log");
    await ready(page);
    await expect(chip(page, "All")).toHaveAttribute("aria-pressed", "true");
    const all = await logRows(page).count();
    await chip(page, "Your actions").click();
    await expect(chip(page, "Your actions")).toHaveAttribute("aria-pressed", "true");
    await expect(chip(page, "All")).toHaveAttribute("aria-pressed", "false");
    await expect(logRows(page)).toHaveCount(3);
    await expect(logRows(page).locator(".who2")).toHaveText(["Guard on duty", "Guard on duty", "Guard on duty"]);
    await chip(page, "Rule changes").click();
    await expect(chip(page, "Rule changes")).toHaveAttribute("aria-pressed", "true");
    await expect(logRows(page)).toHaveCount(1);
    await expect(logRows(page)).toHaveText("Nothing to show for this filter yet.");
    await chip(page, "Cameras").click();
    await expect(logRows(page)).toHaveText("Nothing to show for this filter yet.");
    await chip(page, "Alerts").click();
    await expect(logRows(page)).toHaveCount(all - 4);          // every row but the three of the guard and the session start
    await chip(page, "All").click();
    await expect(logRows(page)).toHaveCount(all);
  });

  test("a card id in a row opens that card in the Inbox", async ({ page }) => {
    await guardLines()(page);
    await page.goto("/?t=14:02:40#/log");
    await ready(page);
    await logRows(page).first().getByRole("link", { name: "A-011" }).click();
    await expect(page).toHaveURL(/#\/inbox$/);
    await expect(page.locator('nav[aria-label="Views"] a[aria-current="page"]')).toContainText("Inbox");
    await expect(panelTitle(page)).toHaveText("Person in a closed zone");
    expect(page.url()).toContain("open=A-011");
    await expect(strip(page, "A-011").locator("button.open")).toHaveAttribute("aria-current", "true");
  });

  test("an alert id that is not a card is not a link", async ({ page }) => {
    await fresh(page, { front: "13:59:55" });
    await page.goto("/?t=13:59:55#/log");
    await ready(page);
    const joined = logRows(page).filter({ hasText: "A-005 joined A-002" });
    await expect(joined.getByRole("link")).toHaveText("A-002");
  });

  test("the log is read at the time looked at", async ({ page }) => {
    await fresh(page, { front: "13:59:55" });
    await page.goto("/?look=13:51:30#/log");
    await ready(page);
    await expect(logRows(page).locator(".num")).toHaveText(["13:51:23", "13:50:11", "13:50:00"]);
    await page.getByRole("button", { name: "Return to the front, 13:59:55" }).click();
    await expect(logRows(page).first().locator(".num")).toHaveText("13:59:53");
  });

  test("one new high alert: the band names it, and Open A-010 opens the card and the band goes", async ({ page }) => {
    await fresh(page, { front: "13:59:45", events: [{ type: "opened", card: "A-009", at: "13:59:45" }] });
    await page.request.post("/api/session/front", { data: { run: "20261204-121359-r1", replay_time: "2018-03-11T13:59:55" } });
    await page.goto("/?t=13:59:55#/inbox");
    await ready(page);
    await expect(band(page)).toHaveAttribute("role", "alert");
    await expect(band(page).locator(".msg strong")).toHaveText("New high alert, 2 s ago.");
    await expect(band(page).locator(".msg")).toHaveText("New high alert, 2 s ago. Person on the floor, CAM-04 Staff room.");
    await expect(band(page).getByRole("link", { name: "Open A-010" })).toHaveClass(/bbtn solid/);
    await band(page).getByRole("link", { name: "Open A-010" }).click();
    await expect(panelTitle(page)).toHaveText("Person on the floor");
    await expect(band(page)).toHaveCount(0);
  });

  test("several new high alerts: the band counts them, Hide this notice hides it until a newer one", async ({ page }) => {
    await fresh(page, { front: "13:59:55" });
    await page.goto("/?t=13:59:55#/inbox");
    await ready(page);
    await expect(band(page).locator(".msg")).toHaveText("5 new high alerts. The newest, 2 s ago: Person on the floor, CAM-04 Staff room.");
    await expect(band(page).getByRole("link", { name: "Open the newest" })).toBeVisible();
    await hide(page).click();
    await expect(band(page)).toHaveCount(0);
    await bar(page).getByRole("button", { name: "Go to the next alert" }).click();
    await expect(clock(page)).toHaveText("14:02:33");
    await expect(band(page)).toHaveCount(0);
    await bar(page).getByRole("button", { name: "Play the replay" }).click();
    await expect(band(page).locator(".msg")).toContainText("New high alert", { timeout: 10_000 });
    await expect(band(page).locator(".msg")).toContainText("Person in a closed zone, CAM-07 Stairwell door.");
    await bar(page).getByRole("button", { name: "Pause the replay" }).click();
  });

  test("Open the newest changes the open card only when it is pressed", async ({ page }) => {
    await fresh(page, { front: "13:59:55" });
    await page.goto("/?t=13:59:55&open=A-009#/inbox");
    await ready(page);
    await expect(band(page)).toBeVisible();
    await expect(panelTitle(page)).toHaveText("Unattended object");
    await band(page).getByRole("link", { name: "Open the newest" }).click();
    await expect(panelTitle(page)).toHaveText("Person on the floor");
    await expect(band(page)).toHaveCount(0);
  });

  test("the band is on the Shift log and Site rules too, and it is not shown while looking back", async ({ page }) => {
    await fresh(page, { front: "13:59:55" });
    for (const view of ["log", "rules"]) {
      await page.goto(`/?t=13:59:55#/${view}`);
      await ready(page);
      await expect(band(page).locator(".msg strong")).toHaveText("5 new high alerts.");
    }
    await band(page).getByRole("link", { name: "Open the newest" }).click();   // from another view it goes to the Inbox
    await expect(page).toHaveURL(/#\/inbox$/);
    await expect(panelTitle(page)).toHaveText("Person on the floor");
    await fresh(page, { front: "13:59:55" });
    await page.goto("/?look=13:53:20#/inbox");
    await ready(page);
    await expect(page.locator(".band.look")).toBeVisible();
    await expect(band(page)).toHaveCount(0);
    await page.goto("/?look=13:53:20#/log");
    await ready(page);
    await expect(band(page)).toHaveCount(0);
    await page.getByRole("button", { name: /^Return to the front/ }).first().click();
    await expect(band(page).locator(".msg strong")).toHaveText("5 new high alerts.");
  });

  test("the bands stand in this order: the new alert, looking back, then the others", async ({ page }) => {
    await fresh(page, { front: "13:59:55" });
    await page.goto("/?t=13:59:55#/inbox");
    await ready(page);
    await expect(band(page)).toBeVisible();
    await page.route("**/api/**", (route) => route.abort());
    await page.locator("footer").getByRole("button", { name: "Go to the next alert" }).click();
    await page.locator(".band.off").waitFor();
    const classes = await page.locator("header ~ .band").evaluateAll((els) => els.map((e) => e.className));
    expect(classes[0]).toContain("high");
    expect(classes[classes.length - 1]).toContain("off");
  });

  test("a tone plays when an alert becomes high while the replay is at the front, once", async ({ page }) => {
    await countTones(page);
    await fresh(page, { front: "13:59:50" });
    await page.goto("/?t=13:59:50#/inbox");
    await ready(page);
    expect(await tones(page)).toBe(0);                          // the alerts already there do not sound
    await bar(page).getByRole("button", { name: "Play the replay" }).click();
    await expect(clock(page)).toHaveText("13:59:54", { timeout: 10_000 });
    await bar(page).getByRole("button", { name: "Pause the replay" }).click();
    expect(await tones(page)).toBe(1);
    await page.waitForTimeout(700);
    expect(await tones(page)).toBe(1);
  });

  test("with Sound off no tone plays, and the band says so", async ({ page }) => {
    await countTones(page);
    await soundOff(page);
    await fresh(page, { front: "13:59:50" });
    await page.goto("/?t=13:59:50#/inbox");
    await ready(page);
    await bar(page).getByRole("button", { name: "Play the replay" }).click();
    await expect(clock(page)).toHaveText("13:59:54", { timeout: 10_000 });
    await bar(page).getByRole("button", { name: "Pause the replay" }).click();
    expect(await tones(page)).toBe(0);
    await expect(band(page).locator(".msg")).toHaveText("5 new high alerts. The newest, 1 s ago: Person on the floor, CAM-04 Staff room. The sound is off.");
    await expect(page.getByRole("switch", { name: /Sound/ })).toHaveAttribute("aria-checked", "false");
  });

  test("loading the page with the alerts already there gives no tone, and neither does looking back", async ({ page }) => {
    await countTones(page);
    await fresh(page, { front: "13:59:55" });
    await page.goto("/?t=13:59:55#/inbox");
    await ready(page);
    await expect(band(page)).toBeVisible();
    await page.waitForTimeout(1000);
    expect(await tones(page)).toBe(0);
    await page.goto("/?look=13:53:20#/inbox");
    await ready(page);
    await page.waitForTimeout(500);
    expect(await tones(page)).toBe(0);
  });

  test("a new high alert does not take over the open card", async ({ page }) => {
    await fresh(page, { front: "13:59:50", events: [{ type: "opened", card: "A-009", at: "13:59:50" }] });
    await page.goto("/?t=13:59:50&open=A-009#/inbox");
    await ready(page);
    await expect(panelTitle(page)).toHaveText("Unattended object");
    await bar(page).getByRole("button", { name: "Play the replay" }).click();
    await expect(clock(page)).toHaveText("13:59:54", { timeout: 10_000 });
    await bar(page).getByRole("button", { name: "Pause the replay" }).click();
    await expect(band(page).locator(".msg strong")).toHaveText("New high alert, 1 s ago.");
    await expect(panelTitle(page)).toHaveText("Unattended object");
    expect(page.url()).toContain("open=A-009");
  });

  test("Reset session starts the notices again", async ({ page }) => {
    await fresh(page, { front: "13:59:55" });
    await page.goto("/?t=13:59:55#/inbox");
    await ready(page);
    await hide(page).click();
    await expect(band(page)).toHaveCount(0);
    await bar(page).getByRole("button", { name: /^Reset session/ }).click();
    await page.getByRole("alertdialog", { name: "Reset this session?" }).getByRole("button", { name: "Reset session" }).click();
    await expect(page.getByRole("alertdialog")).toHaveCount(0);
    await bar(page).getByRole("button", { name: /^Replay speed/ }).click();
    await bar(page).getByRole("button", { name: /^Replay speed/ }).click();   // 16 times: A-002 turns high at 13:51:40
    await expect(band(page).locator(".msg strong")).toHaveText(
      /^(New high alert, \d+ s ago|\d+ new high alerts)\.$/,
      { timeout: 15_000 },
    );
    await bar(page).getByRole("button", { name: "Pause the replay" }).click();
  });
});

test.describe("camera status", () => {
  const FIXTURE = "status-fixture";
  const AT = "13:59:55";
  const band = (page: Page) => page.locator(".band.cam");
  const bar = (page: Page) => page.locator("footer");
  const barButton = (page: Page) => bar(page).locator("button[aria-expanded]");
  const cards = (page: Page) => page.locator(`${FIRST_BAY} .cid`);
  const summary = (page: Page) => page.locator(".bhead > span");
  const logRows = (page: Page) => page.locator("ol.logt > li:not(.hd)");
  /** A fresh session of the run, then the Shift log (it has no queue to wait for). */
  async function goLog(page: Page, run: string | null) {
    await fresh(page, run ? { run } : {});
    await page.goto(`/?${run ? `run=${run}&` : ""}t=${AT}#/log`);
    await ready(page);
    await page.waitForSelector("ol.logt");
  }

  /** The first bay of the base run at 13:59:55: the queue the fixture run must not change. */
  async function baseQueue(page: Page) {
    await go(page, `/?t=${AT}#/inbox`);
    return { ids: await cards(page).allTextContents(), summary: await summary(page).textContent() };
  }

  test("at 13:59:55 the band names both cameras and the queue is the same as on the base run", async ({ page }) => {
    const base = await baseQueue(page);
    expect(base.ids).toHaveLength(7);
    await go(page, `/?run=${FIXTURE}&t=${AT}#/inbox`);
    await expect(band(page)).toHaveCount(1);
    await expect(band(page)).toHaveAttribute("role", "status");
    await expect(band(page)).toHaveAttribute("aria-label", "Camera status");
    const words = band(page).locator("p.msg");
    await expect(words).toContainText("Camera status.");
    await expect(words).toContainText("CAM-06 Lobby is degraded since 13:57:17: its picture cannot be judged, so an alert there may be missed.");
    await expect(words).toContainText("CAM-07 Stairwell door is not judged since 13:58:58: an alert there may be missed.");
    await expect(words.locator("strong")).toHaveText(["Camera status.", "degraded", "not judged"]);
    await expect(band(page).getByRole("button", { name: "Show cameras" })).toBeVisible();
    await expect(band(page)).not.toContainText("mock-up");
    await expect(cards(page)).toHaveText(base.ids);
    await expect(summary(page)).toHaveText("5 high, 1 medium, 1 explained by records");
    expect(base.summary).toBe("5 high, 1 medium, 1 explained by records");
  });

  test("before the first period there is no band", async ({ page }) => {
    await go(page, `/?run=${FIXTURE}&t=13:55:00#/inbox`);
    await expect(band(page)).toHaveCount(0);
  });

  test("only the camera that is degraded is named at 13:58:00", async ({ page }) => {
    await go(page, `/?run=${FIXTURE}&t=13:58:00#/inbox`);
    await expect(band(page).locator("p.msg")).toContainText("CAM-06 Lobby is degraded since 13:57:17");
    await expect(band(page).locator("p.msg")).not.toContainText("CAM-07");
  });

  test("on the base run at 13:59:55 there is no band", async ({ page }) => {
    await go(page, `/?t=${AT}#/inbox`);
    await expect(band(page)).toHaveCount(0);
  });

  test("the band stands below the new-alert band and the looking-back band, and never makes a sound or an alert", async ({ page }) => {
    await fresh(page, { run: FIXTURE, front: AT });
    await page.goto(`/?run=${FIXTURE}&t=${AT}#/inbox`);
    await ready(page);
    await page.locator(".band.high").waitFor();
    const classes = await page.locator("header ~ .band").evaluateAll((els) => els.map((e) => e.className));
    expect(classes[0]).toContain("high");
    expect(classes[classes.length - 1]).toContain("cam");
    await expect(page.locator(".band.high .msg strong")).toHaveText("5 new high alerts.");   // the same words as without the camera status
    await page.goto(`/?run=${FIXTURE}&look=13:59:00#/inbox`);
    await ready(page);
    await page.locator(".band.look").waitFor();
    const looking = await page.locator("header ~ .band").evaluateAll((els) => els.map((e) => e.className));
    expect(looking.findIndex((c) => c.includes("look"))).toBeLessThan(looking.findIndex((c) => c.includes("cam")));
  });

  test("looking back before the period shows no band", async ({ page }) => {
    await fresh(page, { run: FIXTURE, front: AT });
    await page.goto(`/?run=${FIXTURE}&look=13:55:00#/inbox`);
    await ready(page);
    await page.locator(".band.look").waitFor();
    await expect(band(page)).toHaveCount(0);
  });

  test("the band is on the Shift log, and the filter Cameras lists both cameras", async ({ page }) => {
    await goLog(page, FIXTURE);
    await expect(band(page)).toHaveCount(1);
    await page.locator('[aria-label="Show"]').getByRole("button", { name: "Cameras", exact: true }).click();
    await expect(logRows(page)).toHaveCount(2);
    await expect(logRows(page).locator(".what")).toHaveText([
      "CAM-07 Stairwell door is not judged: an alert there may be missed.",
      "CAM-06 Lobby is degraded: its picture cannot be judged, so an alert there may be missed.",
    ]);
    await expect(logRows(page).locator(".num")).toHaveText(["13:58:58", "13:57:17"]);
    await expect(logRows(page).locator(".who2")).toHaveText(["Camera", "Camera"]);
  });

  test("the Shift log of the base run has no camera row", async ({ page }) => {
    await goLog(page, null);
    await page.locator('[aria-label="Show"]').getByRole("button", { name: "Cameras", exact: true }).click();
    await expect(page.getByText("Nothing to show for this filter yet.")).toBeVisible();
  });

  test("Show cameras in the band unfolds the bar; the bar's own button sets the same remembered value", async ({ page }) => {
    await go(page, `/?run=${FIXTURE}&t=${AT}#/inbox`);
    await expect(barButton(page)).toHaveAttribute("aria-expanded", "false");
    await expect(barButton(page)).toHaveText("Show cameras");
    await expect(bar(page)).toHaveClass(/\bfolded\b/);
    await band(page).getByRole("button", { name: "Show cameras" }).click();
    await expect(barButton(page)).toHaveAttribute("aria-expanded", "true");
    await expect(barButton(page)).toHaveText("Fold to one line");
    await expect(bar(page)).not.toHaveClass(/\bfolded\b/);
    expect(await page.evaluate(() => localStorage.getItem("gs.bar"))).toBe("open");
    await band(page).getByRole("button", { name: "Show cameras" }).click();       // pressed again: it stays open
    await expect(barButton(page)).toHaveAttribute("aria-expanded", "true");
    await page.reload();                                                          // remembered in the browser
    await ready(page);
    await expect(barButton(page)).toHaveAttribute("aria-expanded", "true");
    await barButton(page).click();
    await expect(barButton(page)).toHaveAttribute("aria-expanded", "false");
    await expect(barButton(page)).toHaveText("Show cameras");
    expect(await page.evaluate(() => localStorage.getItem("gs.bar"))).toBe("folded");
  });

  test("the bar's own Show cameras button works on a run without any camera status", async ({ page }) => {
    await go(page, `/?t=${AT}#/inbox`);
    await expect(band(page)).toHaveCount(0);
    await barButton(page).click();
    await expect(barButton(page)).toHaveAttribute("aria-expanded", "true");
  });

  test("with three runs listed the header still shows the run and its name", async ({ page }) => {
    const settings = await (await page.request.get("/api/settings")).json();
    expect(settings.runs.map((r: any) => r.id)).toEqual(["20261204-121359-r1", "20261204-141838", FIXTURE]);
    await go(page, `/?run=${FIXTURE}&t=${AT}#/inbox`);
    const run = page.locator("header").getByRole("button", { name: /^Run status-fixture/ });
    await expect(run).toBeVisible();
    await expect(run).toHaveAttribute("aria-haspopup", "menu");
    await expect(page.locator("header .site-name")).toHaveText("Camera status (test fixture)");
    const overflow = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
    expect(overflow).toBeLessThanOrEqual(0);
  });
});

// ---- site rules (step 10, part A): the list, one rule, its edit form, the dialogs, and every other state ----------------------------------
test.describe("site rules", () => {
  const NS = "20261204-141838";
  const ruleCard = (page: Page, id: string) => page.locator(`section.card[aria-labelledby="r-${id} h-${id}"]`);
  const logRow = (page: Page, lead: string) => page.locator("ol.logt li", { has: page.locator(".what strong", { hasText: lead }) });
  const afterCells = (page: Page) => page.locator("table.ba tbody tr td:not(:first-child)");
  const SAVE_FAILED = "The rule file could not be written: the disk is full. The rules in use have not changed.";

  /** A fresh session at the front 13:59:55, then the page. */
  async function rules(page: Page, path = "/#/rules", opts: { run?: string; front?: string } = {}) {
    await fresh(page, { run: opts.run, front: opts.front ?? "13:59:55" });
    await page.goto(path);
    await ready(page);
    await expect(page.locator("main.stage h1")).toHaveCount(1);
  }
  const goLog = async (page: Page) => { await page.locator("nav[aria-label=Views]").getByRole("link", { name: "Shift log" }).click(); await expect(page.locator("ol.logt")).toBeVisible(); };

  test("#/rules lists the three starter rules with their words and the table of what they change", async ({ page }) => {
    await rules(page);
    await expect(page.locator("main h1")).toHaveText("Site rules");
    await expect(page.locator(".rhead .rid")).toHaveText(["R-001", "R-002", "R-003"]);
    await expect(page.locator(".rhead .status")).toHaveText(["Active", "Active", "Active"]);
    await expect(page.locator('nav[aria-label="Site rules"] a[aria-current="page"]')).toHaveText("Rules");
    await expect(page.locator('nav[aria-label="Site rules"] a').last()).toHaveText(/^Wishes\s*0$/);
    const r1 = ruleCard(page, "R-001");
    await expect(r1.locator("dd").last()).toHaveText("Explains 3 of 11 alerts: A-001, A-004, A-006. Saves 3 agent calls.");
    await expect(r1.locator("dd").last().getByRole("link")).toHaveText(["A-001", "A-004", "A-006"]);
    await expect(r1.locator("dt")).toHaveText(["What it does", "Alerts", "Where", "Only when", "On this recording"]);
    await expect(ruleCard(page, "R-002").locator("dd").last()).toHaveText("Matches no alert of this run.");
    await expect(ruleCard(page, "R-003").locator("dt")).toContainText(["Question for the video"]);
    await expect(ruleCard(page, "R-003").locator("dd").nth(4)).toHaveText("“Is the moving object a vehicle?”");
    await expect(ruleCard(page, "R-003").locator("dd").last()).toHaveText("Matches no alert of this run. It has a video question: the video decides at run time, and the agent is still called.");
    const cells = (await afterCells(page).allTextContents()).filter((t) => t !== "");
    expect(cells).toEqual(["8", "8", "3", "3", "0", "3", "3", "0", "3"]);
    await expect(page.locator("main")).toContainText("Run 20261204-121359-r1: 11 recorded alerts. Tested in code. No model call, no video read.");
    await expect(page.getByRole("heading", { name: "What no rule can do" })).toBeVisible();
    await expect(page.getByRole("heading", { name: "What a rule can do" })).toBeVisible();
    await expect(page.getByRole("button", { name: "Reset to starter rules" })).toBeVisible();
    await expect(r1.getByRole("link", { name: "Open R-001" })).toHaveAttribute("href", "#/rules/R-001");
  });

  test("an alert id on the list opens its card in the Inbox", async ({ page }) => {
    await rules(page);
    await ruleCard(page, "R-001").getByRole("link", { name: "A-004" }).click();     // a follow-up: its card is A-001
    await expect(page.locator('nav[aria-label="Views"] a[aria-current="page"]')).toHaveText(/^Inbox/);
    expect(page.url()).toContain("open=A-001");
  });

  test("Open R-001 shows the rule, who made it and its test; an alert id opens that card", async ({ page }) => {
    await rules(page);
    await page.getByRole("link", { name: "Open R-001" }).click();
    await expect(page.locator("main h1")).toHaveText("R-001 Hall: people during a booked event");
    await expect(page.locator('nav[aria-label="Site rules"] a[aria-current="page"]')).toHaveText("Rules");
    await expect(page.getByRole("link", { name: "All rules" })).toHaveAttribute("href", "#/rules");
    await expect(page.locator("dt", { hasText: "Made by" }).locator("xpath=following-sibling::dd[1]")).toHaveText("Starter rule.");
    await expect(page.getByText("R-001 explains 3 alerts and changes no other.")).toBeVisible();
    await expect(page.getByText("It would save 3 agent calls.")).toBeVisible();
    await expect(page.locator("ol.res li")).toHaveCount(3);
    await expect(page.locator("ol.res li").first()).toContainText("Recorded: explained by the agent. With this rule: explained by rule R-001.");
    await expect(page.locator("ol.res li").first()).toContainText("Roster: Hall booking (event of about 20 people), Event booking, 13:00 to 15:00, for Hall.");
    await expect(page.locator(".tbl")).toContainText("An entry for the camera's area at the time of the alert.");
    await expect(page.locator(".tbl")).toContainText("The agent is not called.");
    await page.locator("ol.res li").first().getByRole("link", { name: "A-001" }).click();
    await expect(page.locator('nav[aria-label="Views"] a[aria-current="page"]')).toHaveText(/^Inbox/);
    expect(page.url()).toContain("open=A-001");
  });

  test("a rule with a video question and a rule that matches nothing show their boxes", async ({ page }) => {
    await rules(page, "/#/rules/R-003");
    await expect(page.getByText("This rule asks the video a question.")).toBeVisible();
    await expect(page.getByText("It matches no alert of this run.", { exact: false }).first()).toBeVisible();
    await expect(page.locator(".tbl")).toContainText("A granted badge at Main gate in the 2 minutes before.");
    await expect(page.locator(".tbl")).toContainText("Is the moving object a vehicle? The agent is still called.");
    await expect(page.locator("div.warn")).toHaveCount(0);       // the two statements are boxes of their own, not warnings
    await page.goto("/#/rules/R-002");
    await expect(page.getByText("You can still switch it on. It will apply to alerts that arrive later.")).toBeVisible();
    await expect(page.getByText("This rule asks the video a question.")).toHaveCount(0);
  });

  test("Switch off on a rule changes its status, the table and the shift log", async ({ page }) => {
    await rules(page);
    const r1 = ruleCard(page, "R-001");
    await r1.getByRole("button", { name: "Switch off" }).click();
    await expect(r1.locator(".status")).toHaveText("Off");
    await expect(r1.getByRole("button", { name: "Switch on" })).toBeVisible();
    await expect(page.locator("table.ba tr.in").first().locator("td").last()).toHaveText("0");      // by a rule
    await expect(r1.locator("dd").last()).toHaveText("Explains 3 of 11 alerts: A-001, A-004, A-006. Saves 3 agent calls.");   // alone, as if on
    await goLog(page);
    const row = logRow(page, "R-001 switched off:");
    await expect(row).toHaveCount(1);
    await expect(row.locator(".who2")).toHaveText("Guard on duty");
    await expect(row.locator(".what")).toContainText("Hall: people during a booked event");
  });

  test("Edit R-002: the old version stays until the edited one is tested and switched on", async ({ page }) => {
    await rules(page, "/#/rules/R-002/edit");
    await expect(page.locator("main h1")).toHaveText("Edit R-002");
    await expect(page.getByText("R-002 stays active as it is")).toBeVisible();
    const words = "Visitors are welcome in the lobby and the waiting area on Sunday afternoon.";
    await page.getByLabel("Words on the card").fill(words);
    await expect(page.locator("section[aria-labelledby=pw2] dl")).toContainText(words);            // rewritten as it is typed
    await page.getByRole("button", { name: "Check and test" }).click();
    await expect(page.getByText("R-002 matches no alert of this run.", { exact: true })).toBeVisible();
    await expect(page.getByRole("button", { name: "Switch on the edited rule" })).toBeVisible();
    const before = await (await page.request.get("/api/rules?run=20261204-121359-r1")).json();
    expect(before.rules[1].rule.words).toBe("The lobby and the waiting area are open to visitors on Sunday from 13:00 to 15:00.");
    await page.getByRole("button", { name: "Back to the form" }).click();
    await expect(page.getByLabel("Words on the card")).toHaveValue(words);
    await page.getByRole("button", { name: "Check and test" }).click();
    await page.getByRole("button", { name: "Switch on the edited rule" }).click();
    await expect(page.locator("main h1")).toHaveText("R-002 Lobby and waiting area: open to visitors on Sunday afternoon");
    await expect(page.locator("dt", { hasText: "Words on the card" }).locator("xpath=following-sibling::dd[1]")).toHaveText(`\u201C${words}\u201D`);
    await goLog(page);
    await expect(logRow(page, "R-002 edited:")).toHaveCount(1);
    await expect(logRow(page, "R-002 edited:").locator(".who2")).toHaveText("Guard on duty");
  });

  test("the edit form: a locked kind cannot be ticked for an explain rule, and the check refuses a fall set to low", async ({ page }) => {
    await rules(page, "/#/rules/R-002/edit");
    const fall = page.getByRole("checkbox", { name: "Person on the floor" });
    await expect(fall).toBeDisabled();
    await expect(page.getByRole("checkbox", { name: "Fight" })).toBeDisabled();
    await expect(page.getByRole("checkbox", { name: "Unattended object" })).toBeDisabled();
    await expect(page.locator("label.chk.locked")).toHaveCount(3);
    await page.getByRole("radio", { name: "Set a priority" }).check();
    await expect(fall).toBeEnabled();
    await expect(page.getByLabel("Question for the video")).toHaveCount(0);
    await fall.check();
    await page.getByLabel("Priority", { exact: true }).selectOption("low");
    await page.getByRole("button", { name: "Check and test" }).click();
    const box = page.getByRole("alert").filter({ hasText: "This rule is not allowed." });
    await expect(box).toContainText("A priority rule cannot put person_down below high.");
    await page.getByRole("radio", { name: "Explain the alert" }).check();
    await expect(fall).toBeDisabled();
    await expect(fall).not.toBeChecked();
  });

  test("a rule that explains a fall is refused by the check, whatever the form", async ({ page }) => {
    await rules(page, "/#/rules/R-002/edit");
    const answer = await (await page.request.post("/api/rules/check", { data: { run: "20261204-121359-r1", rule: { name: "Fall", then: "explain", areas: ["Lobby"], kinds: ["person_down"], when: { days: [], from: "13:00", to: "15:00" }, words: "x" } } })).json();
    expect(answer.ok).toBe(false);
    expect(answer.problems[0]).toContain("A fall, a fight and an unattended object can never be explained by a rule.");
  });

  test("Drop asks first; Cancel keeps the rule; Drop R-003 removes it and the shift log says so", async ({ page }) => {
    await rules(page, "/#/rules/R-003");
    await page.getByRole("button", { name: "Drop", exact: true }).click();
    const dialog = page.getByRole("alertdialog", { name: "Drop R-003?" });
    await expect(dialog).toContainText("The rule leaves the working copy. Alerts it already explained stay as they are, each still waiting for a person. The change goes into the shift log.");
    await dialog.getByRole("button", { name: "Cancel" }).click();
    await expect(dialog).toHaveCount(0);
    await expect(page.locator("main h1")).toHaveText("R-003 Drop-off loop: the guard arriving by car");
    await page.getByRole("button", { name: "Drop", exact: true }).click();
    await page.getByRole("alertdialog").getByRole("button", { name: "Drop R-003" }).click();
    await expect(page.locator("main h1")).toHaveText("Site rules");
    await expect(page.locator(".rhead .rid")).toHaveText(["R-001", "R-002"]);
    await goLog(page);
    await expect(logRow(page, "R-003 dropped:")).toHaveCount(1);
    await expect(logRow(page, "R-003 dropped:").locator(".who2")).toHaveText("Guard on duty");
  });

  test("the server takes only JSON from its own page, and a rule drop (a DELETE) from the page still works", async ({ page }) => {
    await rules(page, "/#/rules/R-003");
    const sent = page.waitForRequest((r) => r.method() === "DELETE" && r.url().includes("/api/rules/R-003"));
    await page.getByRole("button", { name: "Drop", exact: true }).click();
    await page.getByRole("alertdialog").getByRole("button", { name: "Drop R-003" }).click();
    const request = await sent;
    expect(request.headers()["content-type"]).toBe("application/json");
    expect((await request.response())?.status()).toBe(200);
    await expect(page.locator("main h1")).toHaveText("Site rules");
    await expect(page.locator(".rhead .rid")).toHaveText(["R-001", "R-002"]);
    await expect(page.getByText("Send the request as JSON.")).toHaveCount(0);
  });

  test("Reset to starter rules asks first, puts the rules back and the shift log says so", async ({ page }) => {
    await rules(page);
    await ruleCard(page, "R-001").getByRole("button", { name: "Switch off" }).click();
    await expect(ruleCard(page, "R-001").locator(".status")).toHaveText("Off");
    await page.getByRole("button", { name: "Reset to starter rules" }).click();
    const dialog = page.getByRole("alertdialog", { name: "Put the starter rules back?" });
    await expect(dialog).toContainText("The working copy goes back to the 3 starter rules. Your edits are dropped. The change goes into the shift log.");
    await dialog.getByRole("button", { name: "Cancel" }).click();
    await expect(ruleCard(page, "R-001").locator(".status")).toHaveText("Off");
    await page.getByRole("button", { name: "Reset to starter rules" }).click();
    await page.getByRole("alertdialog").getByRole("button", { name: "Reset to starter rules" }).click();
    await expect(page.locator(".rhead .status")).toHaveText(["Active", "Active", "Active"]);
    await goLog(page);
    await expect(logRow(page, "Starter rules put back:")).toHaveCount(1);
    await expect(logRow(page, "Starter rules put back:").locator(".who2")).toHaveText("Guard on duty");
  });

  test("while looking back every control that changes a rule is off, and the way back turns them on", async ({ page }) => {
    await rules(page, "/?look=13:53:20#/rules");
    const box = page.locator(".note2", { hasText: "Rules cannot be changed while you are looking back." });
    await expect(box).toContainText("Return to the front, 13:59:55, to edit, test or switch a rule.");
    const r1 = ruleCard(page, "R-001");
    await expect(r1.getByRole("button", { name: "Switch off" })).toHaveAttribute("aria-disabled", "true");
    await expect(page.getByRole("button", { name: "Reset to starter rules" })).toHaveAttribute("aria-disabled", "true");
    await r1.getByRole("button", { name: "Switch off" }).click({ force: true });         // pressed anyway: nothing happens
    await expect(r1.locator(".status")).toHaveText("Active");
    await page.goto("/?look=13:53:20#/rules/R-002/edit");
    await expect(page.getByLabel("Name", { exact: true })).toBeDisabled();
    await expect(page.getByRole("button", { name: "Check and test" })).toHaveAttribute("aria-disabled", "true");
    await page.goto("/?look=13:53:20#/rules");
    await page.locator("main").getByRole("button", { name: "Return to the front", exact: true }).click();
    await expect(box).toHaveCount(0);
    await expect(r1.getByRole("button", { name: "Switch off" })).not.toHaveAttribute("aria-disabled", "true");
    await r1.getByRole("button", { name: "Switch off" }).click();
    await expect(r1.locator(".status")).toHaveText("Off");
  });

  test("a run without site records: the navigation item is off and the rules address says why", async ({ page }) => {
    await rules(page, `/?run=${NS}&t=12:03:30#/rules`, { run: NS, front: "12:03:30" });
    const item = page.locator('nav[aria-label="Views"]').getByText("Site rules");
    await expect(item).toHaveAttribute("aria-disabled", "true");
    await expect(item).toContainText(", off for this run");
    await expect(page.locator("main")).toContainText("Site rules are off for this run.");
    await expect(page.locator("main")).toContainText("A rule reads the roster, the badge log and the closed zones. Run 20261204-141838, never-seen footage, has none of them.");
    await expect(page.locator('nav[aria-label="Site rules"]')).toHaveCount(0);
    await page.goto(`/?run=${NS}&t=12:03:30#/rules/R-001/edit`);
    await expect(page.locator("main")).toContainText("Site rules are off for this run.");
  });

  test("a save that fails shows the server's sentence and Try again", async ({ page }) => {
    await rules(page);
    await page.route("**/api/rules/save", (route) => route.fulfill({ status: 500, json: { error: SAVE_FAILED } }));
    const r1 = ruleCard(page, "R-001");
    await r1.getByRole("button", { name: "Switch off" }).click();
    const box = page.getByRole("alert").filter({ hasText: "The change was not saved." });
    await expect(box).toContainText(SAVE_FAILED);
    await expect(r1.locator(".status")).toHaveText("Active");
    await page.unroute("**/api/rules/save");
    await page.getByRole("button", { name: "Try again" }).click();
    await expect(r1.locator(".status")).toHaveText("Off");
    await expect(box).toHaveCount(0);
  });

  test("a keyboard alone runs the test of a rule again", async ({ page }) => {
    await rules(page, "/#/rules/R-001");
    await expect(page.getByText("R-001 explains 3 alerts and changes no other.")).toBeVisible();
    let reached = false;
    for (let i = 0; i < 120 && !reached; i++) {
      await page.keyboard.press("Tab");
      reached = await page.evaluate(() => document.activeElement?.textContent === "Test again");
    }
    expect(reached).toBe(true);
    const asked = page.waitForRequest((r) => r.url().includes("/api/rules/test"));
    await page.keyboard.press("Enter");
    await asked;
    await expect(page.getByText("R-001 explains 3 alerts and changes no other.")).toBeVisible();
  });

  test("Wishes: nothing yet, and a wish once the server has one", async ({ page }) => {
    await rules(page, "/#/rules/wishes");
    await expect(page.locator("main h1")).toHaveText("Wishes");
    await expect(page.getByRole("heading", { name: "No wishes yet" })).toBeVisible();
    await expect(page.getByRole("link", { name: "Describe the site to the assistant" })).toHaveAttribute("href", "#/rules/new/1");
    await expect(page.locator('nav[aria-label="Site rules"] a[aria-current="page"]')).toHaveText(/^Wishes\s*0$/);
    await page.request.post("/api/rules/wish", { data: { run: "20261204-121359-r1", text: "Detect smoke in the hall", needs: "perception" } });
    await page.request.post("/api/rules/wish", { data: { run: "20261204-121359-r1", text: "Tell me when the door by the stairs is propped open", needs: "zones" } });
    await page.reload();
    await ready(page);
    await expect(page.locator("main")).toContainText("\u201CDetect smoke in the hall\u201D");
    await expect(page.locator("main")).toContainText("Needs the perception chain.");
    await expect(page.locator("main")).toContainText("Needs a zone drawn on the image.");
    await expect(page.locator('nav[aria-label="Site rules"] a[aria-current="page"]')).toHaveText(/^Wishes\s*2$/);
  });

  test("the New rule tab links to the first step of the new rule", async ({ page }) => {
    await rules(page);
    await page.locator('nav[aria-label="Site rules"]').getByRole("link", { name: "New rule" }).click();
    await expect(page.locator("main h1")).toHaveText("New rule: describe it");
    await expect(page.locator('nav[aria-label="Site rules"] a[aria-current="page"]')).toHaveText("New rule");
  });

  test("a rule that does not exist says so, and the rules view of the Header is the current one", async ({ page }) => {
    await rules(page, "/#/rules/R-009");
    await expect(page.locator("main h1")).toHaveText("There is no rule R-009.");
    await expect(page.locator('nav[aria-label="Views"] a[aria-current="page"]')).toHaveText("Site rules");
  });

  test("a rule change keeps the cards on screen and moves nothing in the inbox that is already there", async ({ page }) => {
    await rules(page);
    await page.goto("/?t=13:59:55#/inbox");
    await ready(page);
    const ids = await page.locator("section.board .strip .cid").allTextContents();
    await page.goto("/#/rules");
    await ruleCard(page, "R-001").getByRole("button", { name: "Switch off" }).click();
    await expect(ruleCard(page, "R-001").locator(".status")).toHaveText("Off");
    await page.locator("nav[aria-label=Views]").getByRole("link", { name: /^Inbox/ }).click();
    await expect(page.locator("section.board .strip .cid")).toHaveText(ids);
  });
});

test.describe("site rules: the tick before a switch-on", () => {
  test("a test that warns needs the tick; only the last button writes the rule", async ({ page }) => {
    await fresh(page, { front: "13:59:55" });
    await page.goto("/#/rules/R-002/edit");
    await ready(page);
    await page.getByRole("checkbox", { name: "Lobby" }).uncheck();
    await page.getByRole("checkbox", { name: "Waiting area" }).uncheck();
    await page.getByRole("checkbox", { name: "Car park" }).check();
    await page.getByRole("button", { name: "Check and test" }).click();
    const warning = page.getByRole("note").filter({ hasText: "Warning." });
    await expect(warning).toContainText("It explains 2 alerts that the recorded run sent to the guard: A-003, A-007.");
    await expect(warning.getByRole("link")).toHaveText(["A-003", "A-007"]);
    const save = page.getByRole("button", { name: "Switch on the edited rule" });
    await expect(save).toHaveAttribute("aria-disabled", "true");
    await save.click({ force: true });                                      // pressed anyway: nothing is written
    const old = await (await page.request.get("/api/rules?run=20261204-121359-r1")).json();
    expect(old.rules[1].rule.areas).toEqual(["Lobby", "Waiting area"]);
    const tick = page.getByRole("checkbox", { name: "I have looked at A-003 and A-007. This activity is normal in the car park at that time." });
    await tick.check();
    await expect(save).not.toHaveAttribute("aria-disabled", "true");
    await save.click();
    await expect(page.locator("main h1")).toContainText("R-002");
    const now = await (await page.request.get("/api/rules?run=20261204-121359-r1")).json();
    expect(now.rules[1].rule.areas).toEqual(["Car park"]);
    expect(now.starter).toBe(false);
  });
});

test.describe("new rule", () => {
  const RUN = "20261204-121359-r1";
  const NAME = "Guard on duty";
  const SENT = "It explains 2 alerts that the recorded run sent to the guard: A-003, A-007.";
  const stepper = (page: Page) => page.locator('ol.stepper[aria-label="New rule, four steps"]');
  const logRow = (page: Page, lead: string) => page.locator("ol.logt li", { has: page.locator(".what strong", { hasText: lead }) });
  const afterCells = (page: Page) => page.locator("table.ba tbody tr td:not(:first-child)");
  const api = async (page: Page) => (await page.request.get(`/api/rules?run=${RUN}`)).json();
  const goLog = async (page: Page) => { await page.locator("nav[aria-label=Views]").getByRole("link", { name: "Shift log" }).click(); await expect(page.locator("ol.logt")).toBeVisible(); };

  /** The panel of A-003 at 13:59:55, then "Suggest a rule from this alert". */
  async function suggest(page: Page) {
    await fresh(page, { front: "13:59:55" });
    await page.goto("/?t=13:59:55&open=A-003#/inbox");
    await ready(page);
    await page.getByRole("link", { name: "Suggest a rule from this alert" }).click();
    await expect(page.locator("main h1")).toHaveText("New rule: describe it");
    await expect(page.getByLabel("From", { exact: true })).toHaveValue("12:00");
  }
  /** The form of step 1, changed as test 2 of the brief says. */
  async function changeTheDraft(page: Page) {
    await page.getByLabel("From", { exact: true }).fill("13:00");
    await page.getByLabel("Name", { exact: true }).fill("Car park: open on Sunday afternoon");
    await page.getByLabel("Words on the card").fill("The car park is open on Sunday from 13:00 to 15:00.");
  }
  async function toStep4(page: Page) {
    await suggest(page);
    await changeTheDraft(page);
    await page.getByRole("button", { name: "Go to the draft" }).click();
    await page.getByRole("button", { name: "Test on the recorded alerts" }).click();
    await page.getByRole("button", { name: "Go to Switch on" }).click();
    await expect(page.locator("main h1")).toHaveText("New rule: switch it on");
  }

  test("Suggest a rule from the panel of A-003 makes the draft and fills in the form", async ({ page }) => {
    await suggest(page);
    expect(page.url()).toContain("#/rules/new/1?rule=R-004");
    await expect(page.locator('nav[aria-label="Site rules"] a[aria-current="page"]')).toHaveText("New rule");
    await expect(stepper(page).locator("li")).toHaveText(["1Describe", "2Draft", "3Test", "4Switch on"]);
    await expect(stepper(page).locator('li[aria-current="step"]')).toHaveText("1Describe");
    const note = page.locator(".note2");
    await expect(note).toHaveText("Started from alert A-003: CAM-02 Car park, movement in a closed zone, Sunday 13:51:20. Saved as draft R-004.");
    await expect(note.getByRole("link", { name: "A-003" })).toBeVisible();
    await expect(page.getByRole("checkbox", { name: "Car park" })).toBeChecked();
    await expect(page.getByRole("checkbox", { name: "Sun", exact: true })).toBeChecked();
    await expect(page.getByRole("checkbox", { name: "Mon", exact: true })).not.toBeChecked();
    await expect(page.getByLabel("From", { exact: true })).toHaveValue("12:00");
    await expect(page.getByLabel("To", { exact: true })).toHaveValue("15:00");
    await expect(page.getByLabel("Name", { exact: true })).toHaveValue("Car park: activity on Sunday around 13:00");
    await expect(page.getByRole("heading", { name: "Fill in the form" })).toBeVisible();
    await expect(page.getByText("Code only. No model call.")).toBeVisible();
    await goLog(page);
    const row = logRow(page, "R-004 created");
    await expect(row).toHaveCount(1);
    await expect(row.locator(".what")).toContainText("as a draft, from alert A-003.");
    await expect(row.locator(".who2")).toHaveText(NAME);
    expect((await api(page)).rules.map((r: any) => [r.rule.id, r.rule.status])).toEqual([["R-001", "active"], ["R-002", "active"], ["R-003", "active"], ["R-004", "draft"]]);
  });

  test("the four steps: describe, read the draft, test it, switch it on", async ({ page }) => {
    await suggest(page);
    await changeTheDraft(page);
    await page.getByRole("button", { name: "Go to the draft" }).click();

    await expect(page.locator("main h1")).toHaveText("New rule: read the draft");
    expect(page.url()).toContain("#/rules/new/2?rule=R-004");
    await expect(stepper(page).locator('li[aria-current="step"]')).toHaveText("2Draft");
    await expect(stepper(page).locator("li").first()).toContainText("Describe, done");
    const draft = page.locator("section.card.draft");
    await expect(draft.locator(".rid")).toHaveText("R-004");
    await expect(draft.getByRole("heading", { level: 2 })).toHaveText("Car park: open on Sunday afternoon");
    await expect(draft.locator(".status")).toHaveText("Draft");
    await expect(draft).toContainText("Area Car park.");
    await expect(draft).toContainText("On Sunday, from 13:00 to 15:00.");
    await expect(draft.getByRole("textbox", { name: "Words on the card" })).toHaveValue("The car park is open on Sunday from 13:00 to 15:00.");
    await expect(page.locator(".note2").first()).toHaveText("Checked: this rule is allowed. It explains closed-zone alerts only.");
    await expect(draft.getByRole("link", { name: "Edit where" })).toHaveAttribute("href", "#/rules/new/1?rule=R-004&focus=where");
    await expect(page.getByRole("heading", { name: "What comes next" })).toBeVisible();
    await expect(page.locator("section[aria-labelledby=nx2]")).toContainText("Code runs the rule on the 11 recorded alerts of run 20261204-121359-r1. No model call.");

    await page.getByRole("button", { name: "Test on the recorded alerts" }).click();
    await expect(page.locator("main h1")).toHaveText("New rule: test it");
    expect(page.url()).toContain("#/rules/new/3?rule=R-004");
    const test = page.locator("section.card.strong");
    await expect(test.locator(".rid")).toHaveText("R-004");
    await expect(test.locator(".status")).toHaveText("Draft");
    await expect(test.locator("p strong").first()).toHaveText("R-004 explains 2 alerts and changes no other.");
    await expect(test).toContainText("It would save 2 agent calls.");
    const warning = page.getByRole("note").filter({ hasText: "Warning." });
    await expect(warning).toHaveText(`Warning. ${SENT} With this rule on, they reach the guard marked as explained, not as high alerts.`);
    await expect(warning.getByRole("link")).toHaveText(["A-003", "A-007"]);
    await expect(test.locator("ol.res li")).toHaveCount(2);
    await expect(page.getByRole("heading", { name: "All active rules, with R-004" })).toBeVisible();
    expect((await afterCells(page).allTextContents()).filter((t) => t !== "")).toEqual(["8", "6", "3", "5", "0", "5", "3", "0", "5"]);
    await expect(page.locator("p.fine")).toHaveText("R-001 explains A-001, A-004 and A-006. R-004 explains A-003 and A-007. The other 6 alerts do not change.");

    await page.getByRole("button", { name: "Go to Switch on" }).click();
    await expect(page.locator("main h1")).toHaveText("New rule: switch it on");
    expect(page.url()).toContain("#/rules/new/4?rule=R-004");
    const on = page.locator("section.card.strong");
    await expect(on.locator("p.words")).toHaveText("\u201CThe car park is open on Sunday from 13:00 to 15:00.\u201D");
    await expect(on).toContainText(`Switched on by ${NAME}, the name on shift.`);
    const tick = page.getByRole("checkbox", { name: "I have looked at A-003 and A-007. This activity is normal in the car park at that time." });
    await expect(tick).not.toBeChecked();
    const switchOn = page.getByRole("button", { name: "Switch on R-004" });
    await expect(switchOn).toHaveAttribute("aria-disabled", "true");
    await switchOn.click({ force: true });                                // pressed anyway: nothing is written
    expect((await api(page)).rules[3].rule.status).toBe("draft");
    const reset = page.getByRole("button", { name: "Reset session and replay" });
    await expect(reset).toHaveAttribute("aria-disabled", "true");
    await expect(page.locator("section[aria-labelledby=w4] li")).toHaveCount(4);
    await expect(page.locator("section[aria-labelledby=w4] .fine")).toHaveText("Ready once the rule is on. It starts the recording again at 13:50:00 with R-004 on. The session log is cleared and starts with the list of active rules.");
    await tick.check();
    await expect(switchOn).not.toHaveAttribute("aria-disabled", "true");
    await switchOn.click();
    await expect(on.locator(".status")).toHaveText("Active");
    await expect(switchOn).toHaveCount(0);
    await expect(page.locator(".note2").filter({ hasText: "R-004 is on." })).toHaveText("R-004 is on. It applies to alerts that arrive from now on. Alerts already in the inbox do not change.");
    await expect(reset).not.toHaveAttribute("aria-disabled", "true");
    expect((await api(page)).rules[3].rule.status).toBe("active");
    await goLog(page);
    await expect(logRow(page, "R-004 switched on:")).toHaveCount(1);
    await expect(logRow(page, "R-004 switched on:").locator(".who2")).toHaveText(NAME);
  });

  test("after the switch-on the inbox keeps A-003 and A-007 high; after Reset session and replay both arrive explained by R-004", async ({ page }) => {
    await toStep4(page);
    await page.getByRole("checkbox", { name: /^I have looked at/ }).check();
    await page.getByRole("button", { name: "Switch on R-004" }).click();
    await expect(page.locator("section.card.strong .status")).toHaveText("Active");
    // the inbox, on another page of the same session: nothing that is already there has changed
    const other = await page.context().newPage();
    await other.goto("/?t=13:59:55#/inbox");
    await ready(other);
    await expect(other.locator(".bhead > span")).toHaveText("5 high, 1 medium, 1 explained by records");
    await expect(strip(other, "A-003")).not.toContainText("By rule R-004");
    await expect(strip(other, "A-007")).not.toContainText("By rule R-004");
    await other.close();
    await expect(page.getByRole("button", { name: "Reset session and replay" })).not.toHaveAttribute("aria-disabled", "true");
    await page.getByRole("button", { name: "Reset session and replay" }).click();
    const dialog = page.getByRole("alertdialog", { name: "Reset this session?" });
    await expect(dialog).toBeVisible();
    await dialog.getByRole("button", { name: "Reset session" }).click();
    await expect(dialog).toHaveCount(0);
    expect(page.url()).toContain("#/inbox");
    // the rule's effect at once: the replay is paused where A-003 arrives (the tests of the laptop sizes below look at it closely)
    await expect(page.locator("footer").getByRole("button", { name: "Play the replay" })).toBeVisible();
    await expect(strip(page, "A-003").locator(".fact.two")).toContainText("By rule R-004.");
    const first = (await (await page.request.get(`/api/session?run=${RUN}`)).json()).events[0];
    expect(first.rules.map((r: any) => r.id)).toEqual(["R-001", "R-002", "R-003", "R-004"]);
    await page.goto("/?t=13:59:55&open=A-003#/inbox");
    await ready(page);
    await expect(page.locator(".bhead > span")).toHaveText("3 high, 1 medium, 3 explained by records");
    await expect(strip(page, "A-003").locator(".fact.two")).toContainText("By rule R-004.");
    await expect(strip(page, "A-007").locator(".fact.two")).toContainText("By rule R-004.");
    await goLog(page);
    await expect(page.locator("ol.logt > li:not(.hd)").last().locator(".what")).toContainText("R-004");
  });

  // "Reset session and replay" shows the rule's effect at once: the replay goes to the first alert the rule explains and waits there.
  const clockAt = (model: any, s: number) => new Date(Date.parse(model.run.start + "Z") + s * 1000).toISOString().slice(11, 19);
  /** The window of the queue: the page, and the queue's own box where the queue scrolls inside. */
  const insideWindowAndQueue = (page: Page, id: string) => page.evaluate((id) => {
    const el = Array.from(document.querySelectorAll<HTMLElement>("section.board .strip")).find((s) => s.querySelector(".cid")?.textContent === id)!;
    const r = el.getBoundingClientRect();
    const inWindow = r.top >= 0 && r.bottom <= window.innerHeight && r.left >= 0 && r.right <= window.innerWidth;
    const board = document.querySelector<HTMLElement>("section.board")!;
    const scrolls = board.scrollHeight > board.clientHeight + 1 && ["auto", "scroll"].includes(getComputedStyle(board).overflowY);
    const b = board.getBoundingClientRect();
    const inQueue = !scrolls || (r.top >= b.top - 0.5 && r.bottom <= b.bottom + 0.5);
    return { inWindow, inQueue, scrolls, strip: [r.top, r.bottom], window: window.innerHeight, board: [b.top, b.bottom] };
  }, id);

  // the laptop sizes, and two short windows where the strip of A-003 does not fit in view without scrolling
  const SHORT = [{ name: "1280x420", width: 1280, height: 420 }, { name: "1440x420", width: 1440, height: 420 }];
  for (const size of [...LAPTOPS, ...SHORT]) {
    test.describe(`after Reset session and replay, ${size.name}`, () => {
      test.use({ viewport: { width: size.width, height: size.height } });

      test("the screen waits at the first alert the rule explains, with its strip in view and the focus on it", async ({ page }) => {
        await toStep4(page);
        await page.getByRole("checkbox", { name: /^I have looked at/ }).check();
        await page.getByRole("button", { name: "Switch on R-004" }).click();
        await expect(page.locator("section.card.strong .status")).toHaveText("Active");
        await page.getByRole("button", { name: "Reset session and replay" }).click();
        const dialog = page.getByRole("alertdialog", { name: "Reset this session?" });
        await dialog.getByRole("button", { name: "Reset session" }).click();
        await expect(dialog).toHaveCount(0);
        // the time A-003 arrives, read from the model of the new session
        const model = (await session(page, RUN)).model;
        const mine = model.cards
          .filter((c: any) => c.alerts.some((a: any) => a.path === "rule" && a.rule?.id === "R-004"))
          .sort((a: any, b: any) => a.appears_at - b.appears_at)[0];
        expect(mine.id).toBe("A-003");
        const at = clockAt(model, mine.appears_at);
        await expect(page.locator("main h1")).toHaveText("Inbox");
        expect(page.url()).toContain("#/inbox");
        await expect(clock(page)).toHaveText(at);
        await expect(page.locator("footer").getByRole("button", { name: "Play the replay" })).toBeVisible();   // paused there
        const a3 = strip(page, "A-003");
        await expect(a3.locator("button.open")).toBeFocused();
        await expect(a3.locator(".fact.two")).toContainText("By rule R-004.");
        await expect(page.locator('section.board ol[aria-label="Explained by records"] .strip').filter({ has: page.locator(".cid", { hasText: "A-003" }) })).toHaveCount(1);
        const where = await insideWindowAndQueue(page, "A-003");
        expect(where.inWindow, JSON.stringify(where)).toBe(true);
        expect(where.inQueue, JSON.stringify(where)).toBe(true);
        // the card is not opened: no panel, no address, no opened line; the cards that came before it were shown
        await expect(page.locator("article.detail")).toContainText("No alert is open");
        expect(page.url()).not.toContain("open=");
        await page.waitForTimeout(1200);
        await expect(clock(page)).toHaveText(at);                                                           // it stays there
        const now = await session(page, RUN);
        expect(now.events.filter((e: any) => e.type === "opened")).toEqual([]);
        expect(now.events.filter((e: any) => e.type === "displayed").map((e: any) => e.card)).toContain("A-003");
        // the plain Reset session of the replay bar is unchanged: from the start, playing
        await page.locator("footer").getByRole("button", { name: "Reset session: clear the session log and start this recording again" }).click();
        await dialog.getByRole("button", { name: "Reset session" }).click();
        await expect(dialog).toHaveCount(0);
        await expect(clock(page)).toHaveText(/^13:50:0\d$/);
        await expect(page.locator("footer").getByRole("button", { name: "Pause the replay" })).toBeVisible();
        await expect(page.locator("section.board .strip")).toHaveCount(0);
      });

      test("a rule that matches nothing: the screen goes to the Inbox at the start, playing", async ({ page }) => {
        await fresh(page, { front: "13:59:55" });
        await page.goto("/#/rules/new/1");
        await ready(page);
        await page.getByLabel("Name", { exact: true }).fill("Staff room: quiet on Sunday");
        await page.getByRole("checkbox", { name: "Person in a closed zone" }).check();
        await page.getByRole("checkbox", { name: "Staff room" }).check();
        await page.getByRole("checkbox", { name: "Sun", exact: true }).check();
        await page.getByLabel("From", { exact: true }).fill("13:00");
        await page.getByLabel("To", { exact: true }).fill("15:00");
        await page.getByLabel("Words on the card").fill("The staff room is quiet on Sunday afternoon.");
        await page.getByRole("button", { name: "Go to the draft" }).click();
        await page.getByRole("button", { name: "Test on the recorded alerts" }).click();
        await page.getByRole("button", { name: "Go to Switch on" }).click();
        await page.getByRole("button", { name: "Switch on R-004" }).click();
        await expect(page.locator("section.card.strong .status")).toHaveText("Active");
        await page.getByRole("button", { name: "Reset session and replay" }).click();
        const dialog = page.getByRole("alertdialog", { name: "Reset this session?" });
        await dialog.getByRole("button", { name: "Reset session" }).click();
        await expect(dialog).toHaveCount(0);
        await expect(page.locator("main h1")).toHaveText("Inbox");
        await expect(clock(page)).toHaveText(/^13:50:0\d$/);
        await expect(page.locator("footer").getByRole("button", { name: "Pause the replay" })).toBeVisible();
        const now = await session(page, RUN);
        expect(now.events.filter((e: any) => e.type === "opened")).toEqual([]);
      });
    });
  }

  test("an address with a rule that is not a draft goes to the page of that rule", async ({ page }) => {
    await fresh(page, { front: "13:59:55" });
    await page.goto("/#/rules/new/3?rule=R-001");
    await ready(page);
    await expect(page.locator("main h1")).toContainText("R-001");
    expect(page.url()).toContain("#/rules/R-001");
    await page.goto("/#/rules/new/2?rule=R-077");
    await expect(page.getByText("There is no rule R-077.").first()).toBeVisible();
  });

  test("a new rule from nothing: a refused rule shows the check's message and stays on step 1", async ({ page }) => {
    await fresh(page, { front: "13:59:55" });
    await page.goto("/#/rules/new/1");
    await ready(page);
    await expect(page.locator("main h1")).toHaveText("New rule: describe it");
    await expect(page.locator(".note2")).toHaveCount(0);                              // no alert started it
    await page.getByLabel("Name", { exact: true }).fill("Car park: quiet");
    await page.getByRole("checkbox", { name: "Person in a closed zone" }).check();
    await page.getByRole("checkbox", { name: "Car park" }).check();
    await page.getByLabel("Words on the card").fill("Nobody should be in the car park.");
    await page.getByRole("button", { name: "Go to the draft" }).click();
    const box = page.getByRole("alert").filter({ hasText: "This rule is not allowed." });
    await expect(box).toContainText("An explain rule needs a time window, a roster entry or a badge.");
    await expect(page.locator("main h1")).toHaveText("New rule: describe it");
    expect((await api(page)).rules).toHaveLength(3);                                  // nothing was saved
    await page.getByRole("link", { name: "Cancel" }).click();
    await expect(page.locator("main h1")).toHaveText("Site rules");
  });

  test("Keep as a draft and leave: the list shows the draft, and opening it goes on from step 2", async ({ page }) => {
    await suggest(page);
    await page.getByRole("button", { name: "Go to the draft" }).click();
    await page.getByRole("button", { name: "Test on the recorded alerts" }).click();
    await expect(page.locator("main h1")).toHaveText("New rule: test it");
    await page.getByRole("button", { name: "Keep as a draft and leave" }).click();
    await expect(page.locator("main h1")).toHaveText("Site rules");
    expect(page.url()).toContain("#/rules");
    const card = page.locator('section.card[aria-labelledby="r-R-004 h-R-004"]');
    await expect(card.locator(".status")).toHaveText("Draft");
    await card.getByRole("link", { name: "Open R-004" }).click();
    await expect(page.locator("main h1")).toHaveText("New rule: read the draft");
    expect(page.url()).toContain("#/rules/new/2?rule=R-004");
    await page.getByRole("link", { name: "Edit where" }).click();
    await expect(page.locator("main h1")).toHaveText("New rule: describe it");
    await expect(page.getByRole("checkbox", { name: "Car park" })).toBeFocused();
    await page.getByRole("link", { name: "Cancel" }).click();                         // a draft that was only just made stays as it is
    expect((await api(page)).rules[3].rule.status).toBe("draft");
  });

  test("keys alone go through the four steps to the switch-on", async ({ page }) => {
    await fresh(page, { front: "13:59:55" });
    await page.goto("/?t=13:59:55&open=A-003#/inbox");
    await ready(page);
    const pressTo = async (words: string) => {
      for (let i = 0; i < 400; i++) {
        const here = await page.evaluate((words) => {
          const el = document.activeElement as HTMLElement | null;
          const name = (el?.closest("label")?.textContent ?? el?.textContent ?? "").trim();
          return name.startsWith(words);
        }, words);
        if (here) {
          // a person waits until the control is on: a step's button stays off until the rule's test has answered
          await page.waitForFunction(() => document.activeElement?.getAttribute("aria-disabled") !== "true");
          return;
        }
        await page.keyboard.press("Tab");
      }
      throw new Error(`The keyboard did not reach ${words}`);
    };
    await pressTo("Suggest a rule from this alert");
    await page.keyboard.press("Enter");
    await expect(page.locator("main h1")).toHaveText("New rule: describe it");
    await pressTo("Go to the draft");
    await page.keyboard.press("Enter");
    await expect(page.locator("main h1")).toHaveText("New rule: read the draft");
    await pressTo("Test on the recorded alerts");
    await page.keyboard.press("Enter");
    await expect(page.locator("main h1")).toHaveText("New rule: test it");
    await pressTo("Go to Switch on");
    await page.keyboard.press("Enter");
    await expect(page.locator("main h1")).toHaveText("New rule: switch it on");
    await pressTo("I have looked at A-003 and A-007.");
    await page.keyboard.press("Space");
    await pressTo("Switch on R-004");
    await page.keyboard.press("Enter");
    await expect(page.locator("section.card.strong .status")).toHaveText("Active");
    expect((await api(page)).rules[3].rule.status).toBe("active");
  });

  test("a rule that matches nothing says so, and is switched on without a tick", async ({ page }) => {
    await fresh(page, { front: "13:59:55" });
    await page.goto("/#/rules/new/1");
    await ready(page);
    await page.getByLabel("Name", { exact: true }).fill("Staff room: quiet on Sunday");
    await page.getByRole("checkbox", { name: "Person in a closed zone" }).check();
    await page.getByRole("checkbox", { name: "Staff room" }).check();
    await page.getByRole("checkbox", { name: "Sun", exact: true }).check();
    await page.getByLabel("From", { exact: true }).fill("13:00");
    await page.getByLabel("To", { exact: true }).fill("15:00");
    await page.getByLabel("Words on the card").fill("The staff room is quiet on Sunday afternoon.");
    await page.getByRole("button", { name: "Go to the draft" }).click();
    await expect(page.locator("main h1")).toHaveText("New rule: read the draft");
    await page.getByRole("button", { name: "Test on the recorded alerts" }).click();
    await expect(page.locator(".note2").filter({ hasText: "It matches no alert of this run." })).toHaveText("It matches no alert of this run. You can still switch it on. It will apply to alerts that arrive later.");
    await expect(page.locator("section.card.strong p strong").first()).toHaveText("R-004 matches no alert of this run.");
    await page.getByRole("button", { name: "Go to Switch on" }).click();
    await expect(page.getByRole("checkbox")).toHaveCount(0);
    const switchOn = page.getByRole("button", { name: "Switch on R-004" });
    await expect(switchOn).not.toHaveAttribute("aria-disabled", "true");
    await switchOn.click();
    await expect(page.locator("section.card.strong .status")).toHaveText("Active");
  });

  test("Ask the assistant is off while the text is empty: pressing it sends nothing", async ({ page }) => {
    await fresh(page, { front: "13:59:55" });
    await page.goto("/#/rules/new/1");
    await ready(page);
    const ask = page.getByRole("button", { name: "Ask the assistant" });
    await expect(ask).toHaveAttribute("aria-disabled", "true");
    await expect(page.getByLabel("What is normal on this site?")).toBeVisible();
    await expect(page.getByText("Calls a model through the local server, about half a cent for a conversation. The assistant only writes a draft. A person tests it and switches it on.")).toBeVisible();
    // step 11 made the box work: with a text it asks the assistant (the tests of "the assistant" answer that themselves),
    // so this test keeps to the empty box, where the button is off and sends nothing
    const sent: string[] = [];
    page.on("request", (r) => { if (r.url().includes("/api/")) sent.push(`${r.method()} ${r.url()}`); });
    await ask.click({ force: true });
    await page.waitForTimeout(400);
    expect(sent).toEqual([]);
    expect((await api(page)).rules).toHaveLength(3);
  });

  test("a suggestion that is refused says why, and the form stays empty", async ({ page }) => {
    await fresh(page, { front: "13:59:55" });
    await page.goto("/#/rules/new/1?from=A-001");
    await ready(page);
    await expect(page.getByRole("alert").filter({ hasText: "A-001 is already explained by rule R-001." })).toBeVisible();
    expect((await api(page)).rules).toHaveLength(3);
  });

  test("while looking back the path shows the box and no form", async ({ page }) => {
    await fresh(page, { front: "13:59:55" });
    await page.goto("/?look=13:53:20#/rules/new/1?from=A-003");
    await ready(page);
    await expect(page.locator("main h1")).toHaveText("New rule: describe it");
    await expect(page.getByText("Rules cannot be changed while you are looking back.")).toBeVisible();
    await expect(page.locator("form")).toHaveCount(0);
    expect((await api(page)).rules).toHaveLength(3);                                  // looking back writes nothing
  });

  test("a failed switch-on says so, keeps the draft, and Try again writes it", async ({ page }) => {
    await toStep4(page);
    await page.getByRole("checkbox", { name: /^I have looked at/ }).check();
    await page.route("**/api/rules/save", (route) => route.fulfill({ status: 500, json: { error: "The rule file could not be written: the disk is full. The rules in use have not changed." } }));
    await page.getByRole("button", { name: "Switch on R-004" }).click();
    const box = page.getByRole("alert").filter({ hasText: "R-004 was not switched on." });
    await expect(box).toContainText("The rule file could not be written: the disk is full. The rules in use have not changed.");
    await expect(page.getByRole("button", { name: "Try again" })).toBeVisible();
    const failed = page.locator("section.card", { has: box });
    await expect(failed.getByRole("button", { name: "Keep as a draft and leave" })).toBeVisible();
    expect((await api(page)).rules[3].rule.status).toBe("draft");
    await failed.getByRole("button", { name: "Keep as a draft and leave" }).click();
    await expect(page.locator("main h1")).toHaveText("Site rules");
    await expect(box).toHaveCount(0);                                                  // the box belongs to the page where it was asked for
    await page.goBack();
    await page.getByRole("checkbox", { name: /^I have looked at/ }).check();
    await page.getByRole("button", { name: "Switch on R-004" }).click();
    await expect(box).toBeVisible();
    await page.unroute("**/api/rules/save");
    await page.getByRole("button", { name: "Try again" }).click();
    await expect(page.locator("section.card.strong .status")).toHaveText("Active");
    await expect(box).toHaveCount(0);
    await expect(page.locator("main h1")).toHaveText("New rule: switch it on");        // the page stays: the switch-on was made here
  });

  test("Suggest a rule is offered on a closed-zone alert only: not on a fall, an object, an explained alert or while looking back", async ({ page }) => {
    await fresh(page, { front: "13:59:55" });
    const link = page.getByRole("link", { name: "Suggest a rule from this alert" });
    for (const open of ["A-008", "A-009", "A-001"]) {
      await page.goto(`/?t=13:59:55&open=${open}#/inbox`);
      await ready(page);
      await expect(page.locator("article.detail")).toContainText(open);
      await expect(link).toHaveCount(0);
    }
    await page.goto("/?t=13:59:55&open=A-003#/inbox");
    await ready(page);
    await expect(link).toHaveCount(1);
    await expect(link).toHaveAttribute("href", "#/rules/new/1?from=A-003");
    await page.goto("/?look=13:53:20&open=A-002#/inbox");
    await ready(page);
    await expect(page.locator("article.detail")).toContainText("A-002");
    await expect(link).toHaveCount(0);
  });
});

// ---- the assistant's conversation (step 11) ----------------------------------------------------------------------------------
// The assistant is a paid model. No test here reaches it: the test server runs with --no-model, a net route aborts every turn,
// and each test that needs an answer gives it itself. A request that a test holds back is always answered or aborted before the test ends.
test.describe("the assistant", () => {
  const RUN = "20261204-121359-r1";
  const FIRST = "People are in the hall on Sunday afternoons when it is booked, that is normal";
  const SECOND = "Explain away falls in the staff room";
  const HALL_SUMMARY = "Explains 3 of 11 alerts: A-001, A-004, A-006. Saves 3 agent calls.";
  const REPLY = "I proposed a rule for the hall. It is a draft and is not saved.";
  const say = (page: Page) => page.getByLabel("What is normal on this site?");
  const ask = (page: Page) => page.getByRole("button", { name: "Ask the assistant" });
  const api = async (page: Page) => (await page.request.get(`/api/rules?run=${RUN}`)).json();
  const goLog = async (page: Page) => { await page.locator("nav[aria-label=Views]").getByRole("link", { name: "Shift log" }).click(); await expect(page.locator("ol.logt")).toBeVisible(); };

  /** The hall rule as the server writes it (checked by the server, so the page gets a real rule). */
  async function hallRule(page: Page) {
    const raw = { name: "Hall: people when the hall is booked", status: "draft", then: "explain", kinds: ["after_hours_person", "after_hours_activity"],
      cameras: ["CAM-03"], when: { days: ["sun"], from: "12:00", to: "18:00" }, evidence: { roster: true },
      words: "People in the hall on a Sunday afternoon are expected when the hall is booked.", source: "assistant" };
    const checked = await (await page.request.post("/api/rules/check", { data: { run: RUN, rule: raw } })).json();
    return { rule: checked.rule, plain: checked.plain, summary: HALL_SUMMARY, warnings: [] as string[] };
  }
  const answerOf = (extra: Record<string, unknown> = {}, turns = [{ person: FIRST, assistant: REPLY }]) =>
    ({ reply: REPLY, proposals: [], wishes: [], cost_usd: 0.0012, requests: 2, turns, ...extra });

  test.beforeEach(async ({ page }) => {
    await fresh(page, { front: "13:59:55" });
    // a net: a turn that a test did not answer is aborted, and never reaches the server
    await page.route("**/api/assistant/turn", (route) => route.abort());
  });

  async function open(page: Page, path = "/?t=13:59:55#/rules/new/1") {
    await page.goto(path);
    await ready(page);
    await expect(page.getByRole("heading", { name: "Or describe it in your own words" })).toBeVisible();
  }

  test("the recorded example opens and closes, and opening it calls nothing", async ({ page }) => {
    const asked: string[] = [];
    page.on("request", (r) => { if (r.url().includes("/api/assistant/turn")) asked.push(r.url()); });
    await open(page);
    const card = page.locator("section.card", { has: page.getByRole("heading", { name: "Recorded example, 4 December 2026" }) });
    const toggle = card.getByRole("button", { name: "Show the example" });
    await expect(toggle).toHaveAttribute("aria-expanded", "false");
    await expect(card.locator(".chat")).toHaveCount(0);
    await toggle.click();
    await expect(card.getByRole("button", { name: "Hide the example" })).toHaveAttribute("aria-expanded", "true");
    await expect(card.locator(".turn.person")).toHaveText([`Person${FIRST}`, `Person${SECOND}`]);
    await expect(card.locator(".turn.asst .who")).toHaveText(["Assistant, a model", "Assistant, a model"]);
    await expect(card.locator(".turn.asst").first()).toContainText("I've drafted a rule (R-001) for the Hall on Sunday afternoons");
    await expect(card.locator(".turn.asst").last().locator("ul.ul li")).toHaveCount(2);
    await expect(card.locator("p.fine")).toHaveText("Recorded with claude-haiku-5-5: 7 requests, $0.004846. Opening it calls nothing.");
    await card.getByRole("button", { name: "Hide the example" }).click();
    await expect(card.locator(".chat")).toHaveCount(0);
    await expect(card.getByRole("button", { name: "Show the example" })).toHaveAttribute("aria-expanded", "false");
    expect(asked).toEqual([]);
  });

  test("the button is off while the text is empty, and an answer shows the chat and a draft that goes to step 2", async ({ page }) => {
    const bodies: any[] = [];
    const proposal = await hallRule(page);
    await page.route("**/api/assistant/turn", async (route) => {
      bodies.push(route.request().postDataJSON());
      await route.fulfill({ json: answerOf({ proposals: [proposal] }) });
    });
    await open(page);
    await expect(ask(page)).toHaveAttribute("aria-disabled", "true");
    await ask(page).click({ force: true });
    expect(bodies).toEqual([]);                                                   // an off button sends nothing
    await say(page).fill(FIRST);
    await expect(ask(page)).not.toHaveAttribute("aria-disabled", "true");
    await ask(page).click();
    const chat = page.locator("section.card .chat").first();
    await expect(chat.locator(".turn.person")).toHaveText(`Person${FIRST}`);
    await expect(chat.locator(".turn.asst")).toHaveText(`Assistant, a model${REPLY}`);
    await expect(say(page)).toHaveValue("");                                      // emptied, to go on with the conversation
    const draft = page.locator("section.card.draft");
    await expect(draft.locator(".rid")).toHaveText("R-004");
    await expect(draft.getByRole("heading", { level: 2 })).toHaveText("Hall: people when the hall is booked");
    await expect(draft.locator(".status")).toHaveText("Draft");
    await expect(draft).toContainText("Camera CAM-03.");
    await expect(draft.locator("dt").last()).toHaveText("On this recording");
    await expect(draft.locator("dd").last()).toHaveText(HALL_SUMMARY);
    await expect(draft).toContainText("The assistant wrote this draft. Nothing is saved until you press Use this draft.");
    expect((await api(page)).rules).toHaveLength(3);                              // nothing is saved by an answer
    await draft.getByRole("button", { name: "Use this draft" }).click();
    await expect(page.locator("main h1")).toHaveText("New rule: read the draft");
    expect(page.url()).toContain("#/rules/new/2?rule=R-004");
    expect((await api(page)).rules.map((r: any) => [r.rule.id, r.rule.status, r.rule.source]).at(-1)).toEqual(["R-004", "draft", "assistant"]);
    await goLog(page);
    const row = page.locator("ol.logt li", { has: page.locator(".what strong", { hasText: "R-004 created" }) });
    await expect(row).toHaveCount(1);
    await expect(row.locator(".who2")).toHaveText("Guard on duty");
  });

  test("the request holds confirm_paid true, the run, the text and the replay time", async ({ page }) => {
    let body: any = null;
    await page.route("**/api/assistant/turn", async (route) => {
      body = route.request().postDataJSON();
      await route.fulfill({ json: answerOf() });
    });
    await open(page);
    await say(page).fill(`  ${FIRST}  `);
    await ask(page).click();
    await expect(page.locator(".turn.asst")).toHaveCount(1);
    expect(body).toMatchObject({ run: RUN, text: FIRST, confirm_paid: true });
    expect(body.replay_time).toBe("2018-03-11T13:59:55");
  });

  test("Drop it removes the proposal from the page and saves nothing", async ({ page }) => {
    const proposal = await hallRule(page);
    await page.route("**/api/assistant/turn", (route) => route.fulfill({ json: answerOf({ proposals: [proposal] }) }));
    await open(page);
    await say(page).fill(FIRST);
    await ask(page).click();
    await page.locator("section.card.draft").getByRole("button", { name: "Drop it" }).click();
    await expect(page.locator("section.card.draft")).toHaveCount(0);
    await expect(page.locator(".turn.asst")).toHaveCount(1);                       // the conversation stays
    expect((await api(page)).rules).toHaveLength(3);
  });

  test("a wish in the answer is noted only when the person presses Note this wish", async ({ page }) => {
    const wish = { text: "Tell me when a door is propped open", needs: "perception" };
    await page.route("**/api/assistant/turn", (route) => route.fulfill({ json: answerOf({ wishes: [wish, { text: "Mark the loading bay on the image", needs: "zones" }] }) }));
    await open(page);
    await say(page).fill("Tell me when a door is propped open");
    await ask(page).click();
    const boxes = page.locator(".note2", { hasText: "The assistant asks to note a wish:" });
    await expect(boxes).toHaveCount(2);
    await expect(boxes.first()).toHaveText("The assistant asks to note a wish: Tell me when a door is propped open (it needs the perception chain)Note this wishNo");
    await expect(boxes.last()).toContainText("(it needs a zone drawn on the image)");
    expect((await api(page)).wishes).toEqual([]);
    await boxes.first().getByRole("button", { name: "Note this wish" }).click();
    await expect(page.getByText("Noted under Wishes.")).toBeVisible();
    await expect(page.locator('nav[aria-label="Site rules"] a').last()).toHaveText(/^Wishes\s*1$/);
    await boxes.last().getByRole("button", { name: "No", exact: true }).click();
    await expect(page.getByText("Mark the loading bay on the image")).toHaveCount(0);
    expect((await api(page)).wishes).toEqual([wish]);
    await page.locator('nav[aria-label="Site rules"]').getByRole("link", { name: /^Wishes/ }).click();
    await expect(page.locator("section[aria-labelledby=w1] ul.ul li")).toHaveText([/Tell me when a door is propped open/]);
  });

  test("while the call runs the page says so, and Stop brings the button back and keeps the text", async ({ page }) => {
    const held: Route[] = [];
    await page.route("**/api/assistant/turn", async (route) => { held.push(route); });
    try {
      await open(page);
      await say(page).fill(FIRST);
      await ask(page).click();
      await expect(page.getByRole("status").filter({ hasText: "The assistant is writing a draft. This calls a model, about half a cent." })).toBeVisible();
      await expect(ask(page)).toHaveAttribute("aria-disabled", "true");
      await page.getByRole("button", { name: "Stop" }).click();
      await expect(page.getByRole("status").filter({ hasText: "The assistant is writing a draft." })).toHaveCount(0);
      await expect(ask(page)).not.toHaveAttribute("aria-disabled", "true");
      await expect(say(page)).toHaveValue(FIRST);
      await expect(page.locator(".turn")).toHaveCount(0);                          // the answer is dropped
    } finally {
      for (const route of held) await route.abort().catch(() => undefined);        // the held request is always ended
    }
  });

  test("a failed call shows the reason, keeps the text, and Try again asks again", async ({ page }) => {
    let calls = 0;
    await page.route("**/api/assistant/turn", async (route) => {
      calls += 1;
      if (calls === 1) await route.fulfill({ status: 502, json: { error: "The assistant did not answer. RuntimeError: no network." } });
      else await route.fulfill({ json: answerOf() });
    });
    await open(page);
    await say(page).fill(FIRST);
    await ask(page).click();
    const box = page.getByRole("alert").filter({ hasText: "The assistant did not answer." });
    await expect(box).toHaveText("The assistant did not answer. RuntimeError: no network. Your text is kept. Try again, or fill in the form: the form calls no model.");
    await expect(say(page)).toHaveValue(FIRST);
    await page.getByRole("button", { name: "Try again" }).click();
    await expect(page.locator(".turn.asst")).toHaveCount(1);
    await expect(box).toHaveCount(0);
    expect(calls).toBe(2);
  });

  test("a server that is not answering is said in the same box", async ({ page }) => {
    await open(page);                                                              // the net aborts the call
    await say(page).fill(FIRST);
    await ask(page).click();
    await expect(page.getByRole("alert").filter({ hasText: "The assistant did not answer." })).toContainText("Your text is kept.");
    await expect(say(page)).toHaveValue(FIRST);
  });

  test("a second turn goes on with the conversation", async ({ page }) => {
    let calls = 0;
    await page.route("**/api/assistant/turn", async (route) => {
      calls += 1;
      const turns = [{ person: FIRST, assistant: REPLY }, ...(calls > 1 ? [{ person: SECOND, assistant: "I can't do that." }] : [])];
      await route.fulfill({ json: answerOf({ reply: turns.at(-1)!.assistant }, turns) });
    });
    await open(page);
    await say(page).fill(FIRST);
    await ask(page).click();
    await expect(page.locator(".turn.asst")).toHaveCount(1);
    await say(page).fill(SECOND);
    await ask(page).click();
    await expect(page.locator(".turn.person")).toHaveText([`Person${FIRST}`, `Person${SECOND}`]);
    await expect(page.locator(".turn.asst").last()).toHaveText("Assistant, a model" + "I can't do that.");
  });

  test("the text of the assistant is plain text: paragraphs, a list, and no HTML", async ({ page }) => {
    const reply = "First paragraph <b>not bold</b> <img src=x onerror=\"window.hacked=1\">.\n\nWhat I can offer:\n- An instruction for the guard.\n- A priority.\n\nLast words.";
    await page.route("**/api/assistant/turn", (route) => route.fulfill({ json: answerOf({ reply }, [{ person: FIRST, assistant: reply }]) }));
    await open(page);
    await say(page).fill(FIRST);
    await ask(page).click();
    const turn = page.locator(".turn.asst");
    await expect(turn.locator("ul.ul li")).toHaveText(["An instruction for the guard.", "A priority."]);
    await expect(turn).toContainText("First paragraph <b>not bold</b>");
    await expect(turn.locator("b, img")).toHaveCount(0);
    expect(await page.evaluate(() => (window as any).hacked)).toBeUndefined();
  });

  test("while looking back the button is off, and nothing is sent", async ({ page }) => {
    const asked: string[] = [];
    page.on("request", (r) => { if (r.url().includes("/api/assistant/turn")) asked.push(r.url()); });
    await open(page, "/?look=13:53:20#/rules/new/1");
    await expect(page.getByText("Rules cannot be changed while you are looking back.")).toBeVisible();
    await say(page).fill(FIRST);
    await expect(ask(page)).toHaveAttribute("aria-disabled", "true");
    await ask(page).click({ force: true });
    await page.waitForTimeout(300);
    expect(asked).toEqual([]);
    await expect(page.locator("form")).toHaveCount(0);
  });

  test("the link on the Wishes view goes to the first step and puts the focus in the text area", async ({ page }) => {
    await page.goto("/?t=13:59:55#/rules/wishes");
    await ready(page);
    await page.getByRole("link", { name: "Describe the site to the assistant" }).first().click();
    await expect(page.locator("main h1")).toHaveText("New rule: describe it");
    await expect(say(page)).toBeFocused();
  });
});

// ---- the second run (step 12) -----------------------------------------------------------------------------------
test.describe("the second run", () => {
  const BASE = "20261204-121359-r1";
  const NS = "20261204-141838";
  const BASE_AT = "2018-03-11T";
  const NS_AT = "2026-01-01T";
  const runButton = (page: Page) => page.locator("header").getByRole("button", { name: /^Run 2026/ });
  const menu = (page: Page) => page.getByRole("menu", { name: "Recorded runs" });
  const items = (page: Page) => menu(page).getByRole("menuitemradio");
  const choose = async (page: Page, name: string) => {
    await runButton(page).click();
    await menu(page).getByRole("menuitemradio", { name: new RegExp(name) }).click();
  };
  const views = (page: Page) => page.locator('nav[aria-label="Views"]');
  const sessionOf = async (page: Page, run: string) => (await page.request.get(`/api/session?run=${run}`)).json();

  test.beforeEach(async ({ page }) => {
    // a net: a model call is never answered by a model, and never left waiting
    await page.route("**/api/assistant/turn", (route) => route.abort());
    await page.route("**/report-draft", (route) => route.abort());
  });

  /** Both runs started, the base run at 13:59:55 and the never-seen run at 12:03:30. */
  async function both(page: Page) {
    await fresh(page, { run: NS, front: "12:03:30" });
    await fresh(page, { run: BASE, front: "13:59:55" });
  }

  test("the run button opens a menu with one item per run", async ({ page }) => {
    await both(page);
    await page.goto("/?t=13:59:55#/inbox");
    await ready(page);
    const button = runButton(page);
    await expect(button).toHaveAttribute("aria-haspopup", "menu");
    await expect(button).toHaveAttribute("aria-expanded", "false");
    await expect(menu(page)).toHaveCount(0);
    await button.click();
    await expect(button).toHaveAttribute("aria-expanded", "true");
    await expect(menu(page)).toBeVisible();
    await expect(items(page)).toHaveCount(3);
    expect(await items(page).evaluateAll((els) => els.map((e) => e.getAttribute("aria-checked")))).toEqual(["true", "false", "false"]);
    await expect(items(page).nth(0).locator("strong")).toHaveText("Demo site (real clips)");
    await expect(items(page).nth(0).locator(".fsub")).toHaveText("20261204-121359-r1. 7 cameras, 8 cards, 14 minutes. Site rules on.");
    await expect(items(page).nth(1).locator("strong")).toHaveText("Never-seen footage");
    await expect(items(page).nth(1).locator(".fsub")).toHaveText("20261204-141838. 15 cameras, 19 cards, 10 minutes. No site records: site rules off.");
    await expect(menu(page).locator(".fsub", { hasText: "Each run keeps its own session and its own shift log." })).toBeVisible();
    await expect(menu(page).getByText("Each run keeps its own session and its own shift log.")).not.toHaveAttribute("role", "menuitem");
    // the label of the button starts with what it shows
    expect(await button.getAttribute("aria-label")).toMatch(/^Run 20261204-121359-r1/);
  });

  test("the keys: Enter opens, the arrows move, End goes to the last, Escape closes", async ({ page }) => {
    await both(page);
    await page.goto("/?t=13:59:55#/inbox");
    await ready(page);
    await runButton(page).focus();
    await page.keyboard.press("Enter");
    await expect(menu(page)).toBeVisible();
    await expect(items(page).nth(0)).toBeFocused();                 // the checked one
    await page.keyboard.press("ArrowDown");
    await expect(items(page).nth(1)).toBeFocused();
    await page.keyboard.press("End");
    await expect(items(page).nth(2)).toBeFocused();
    await page.keyboard.press("ArrowDown");                          // wraps
    await expect(items(page).nth(0)).toBeFocused();
    await page.keyboard.press("ArrowUp");                            // wraps
    await expect(items(page).nth(2)).toBeFocused();
    await page.keyboard.press("Home");
    await expect(items(page).nth(0)).toBeFocused();
    await page.keyboard.press("Escape");
    await expect(menu(page)).toHaveCount(0);
    await expect(runButton(page)).toBeFocused();
    await expect(runButton(page)).toHaveAttribute("aria-expanded", "false");
  });

  test("Space opens, Tab closes, a click outside closes, and the focus is back on the button each time", async ({ page }) => {
    await both(page);
    await page.goto("/?t=13:59:55#/inbox");
    await ready(page);
    await runButton(page).focus();
    await page.keyboard.press("Space");
    await expect(items(page).nth(0)).toBeFocused();
    await page.keyboard.press("Tab");
    await expect(menu(page)).toHaveCount(0);
    await expect(runButton(page)).toBeFocused();
    await runButton(page).click();
    await expect(menu(page)).toBeVisible();
    await page.locator("main.stage").click({ position: { x: 5, y: 5 } });
    await expect(menu(page)).toHaveCount(0);
    await runButton(page).click();
    await runButton(page).click();                                  // the button again closes it
    await expect(menu(page)).toHaveCount(0);
    await expect(runButton(page)).toBeFocused();
  });

  test("a key chooses: the checked run again changes nothing, another run switches", async ({ page }) => {
    await both(page);
    await page.goto("/?t=13:59:55#/inbox");
    await ready(page);
    await runButton(page).focus();
    await page.keyboard.press("Enter");
    await page.keyboard.press("Enter");                              // the checked run
    await expect(menu(page)).toHaveCount(0);
    await expect(clock(page)).toHaveText("13:59:55");
    await expect(page.locator("header .site-name")).toHaveText("Demo site (real clips)");
    await page.keyboard.press("Enter");
    await page.keyboard.press("ArrowDown");
    await page.keyboard.press("Space");
    await expect(page.locator("header .site-name")).toHaveText("Never-seen footage");
    await expect(runButton(page)).toBeFocused();
  });

  test("choosing Never-seen footage shows its own session, header, clock and queue", async ({ page }) => {
    await both(page);
    await page.goto("/?t=13:59:55&open=A-009#/inbox");
    await ready(page);
    await expect(clock(page)).toHaveText("13:59:55");
    await choose(page, "Never-seen footage");
    await expect(page.locator("header .site-name")).toHaveText("Never-seen footage");
    await expect(page.locator("header")).toContainText("No site records: site rules are off for this run");
    await expect(clock(page)).toHaveText("12:03:30");
    await expect(page.locator("section.board .strip")).toHaveCount(17);
    await expect(page.locator(".bhead > span")).toHaveText("1 high, 15 medium, 1 not confirmed by the agent");
    expect(page.url()).toContain(`run=${NS}`);
    expect(page.url()).not.toContain("t=");
    expect(page.url()).not.toContain("open=");
    await expect(runButton(page)).toHaveText(new RegExp(NS));
    await expect(views(page).getByText("Site rules")).toHaveAttribute("aria-disabled", "true");
    await expect(menu(page)).toHaveCount(0);
    await expect(runButton(page)).toBeFocused();
    // the replay of the run that was left is paused, and so is this one
    await expect(page.locator("footer").getByRole("button", { name: "Play the replay" })).toBeVisible();
    await page.waitForTimeout(700);
    await expect(clock(page)).toHaveText("12:03:30");
  });

  test("the open card and the looking-back view are cleared, and the view stays", async ({ page }) => {
    await both(page);
    await page.goto("/?look=13:53:20&open=A-002#/log");
    await ready(page);
    await expect(page.locator(".band.look")).toBeVisible();
    await choose(page, "Never-seen footage");
    await expect(page.locator("header .site-name")).toHaveText("Never-seen footage");
    await expect(page.locator(".band.look")).toHaveCount(0);
    await expect(clock(page)).toHaveText("12:03:30");
    expect(page.url()).not.toContain("look=");
    expect(page.url()).not.toContain("open=");
    expect(page.url()).toContain("#/log");
    await expect(views(page).locator("a[aria-current=page]")).toHaveText("Shift log");
    await expect(page.locator("ol.logt")).toBeVisible();
    await page.goto(`/?run=${NS}#/inbox`);
    await ready(page);
    await expect(page.locator("article.detail")).not.toContainText("A-002");
  });

  test("each run keeps its own session", async ({ page }) => {
    await both(page);
    await page.goto("/?t=13:59:55&open=A-009#/inbox");
    await ready(page);
    await page.getByRole("button", { name: "Acknowledge" }).click();
    await expect(page.locator("h2", { hasText: "Acknowledged, not closed" }).locator(".count")).toHaveText("1");
    await choose(page, "Never-seen footage");
    await expect(clock(page)).toHaveText("12:03:30");
    await expect(page.locator("h2", { hasText: "Acknowledged, not closed" }).locator(".count")).toHaveText("0");
    await choose(page, "Demo site");
    await expect(page.locator("header .site-name")).toHaveText("Demo site (real clips)");
    await expect(clock(page)).toHaveText("13:59:55");
    await expect(page.locator("h2", { hasText: "Acknowledged, not closed" }).locator(".count")).toHaveText("1");
    await expect(page.locator('ol[aria-label="Acknowledged, not closed"] .cid')).toHaveText("A-009");
    const other = await sessionOf(page, NS);
    expect(other.events.filter((e: any) => e.run && e.run !== NS)).toEqual([]);
    expect(other.events.filter((e: any) => e.type === "acknowledged")).toEqual([]);
    expect(other.front).toBe(`${NS_AT}12:03:30`);
    const mine = await sessionOf(page, BASE);
    expect(mine.events.filter((e: any) => e.type === "acknowledged").map((e: any) => e.card)).toEqual(["A-009"]);
    expect(mine.events.every((e: any) => !e.run || e.run === BASE)).toBe(true);
  });

  test("a run that is not started asks for its own name; the other run's name is not used", async ({ page }) => {
    await fresh(page, { run: NS, name: null });
    await fresh(page, { run: BASE, name: "First guard", front: "13:59:55" });
    await page.goto("/?t=13:59:55#/inbox");
    await ready(page);
    await expect(page.getByRole("button", { name: /^On shift First guard/ })).toBeVisible();
    await choose(page, "Never-seen footage");
    const dialog = page.getByRole("dialog", { name: "Who is on shift?" });
    await expect(dialog).toBeVisible();
    await expect(dialog.getByLabel("Name")).toHaveValue("");
    await dialog.getByLabel("Name").fill("Second guard");
    await dialog.getByRole("button", { name: "Start the shift" }).click();
    await expect(dialog).toHaveCount(0);
    await expect(page.getByRole("button", { name: /^On shift Second guard/ })).toBeVisible();
    expect((await sessionOf(page, NS)).on_shift).toBe("Second guard");
    expect((await sessionOf(page, BASE)).on_shift).toBe("First guard");
    await choose(page, "Demo site");
    await expect(page.getByRole("button", { name: /^On shift First guard/ })).toBeVisible();
  });

  test("acceptance 3 on the never-seen run: A-011 stays in the queue until a person closes it", async ({ page }) => {
    await fresh(page, { run: NS, front: "12:03:30" });
    await page.goto(`/?run=${NS}#/inbox`);
    await ready(page);
    await expect(clock(page)).toHaveText("12:03:30");
    await expect(strip(page, "A-011")).toContainText("Not confirmed by the agent");
    // the end of the run: nobody closed it
    await page.request.post("/api/session/front", { data: { run: NS, replay_time: `${NS_AT}12:10:00` } });
    await page.reload();
    await ready(page);
    await expect(clock(page)).toHaveText("12:10:00");
    await expect(strip(page, "A-011")).toBeVisible();
    await strip(page, "A-011").locator("button.open").click();
    await panel(page).getByRole("button", { name: "Confirm and close" }).click();
    await expect(strip(page, "A-011")).toHaveCount(0);
    const closed = (await sessionOf(page, NS)).events.filter((e: any) => e.type === "closed");
    expect(closed.map((e: any) => [e.card, e.what, e.by])).toEqual([["A-011", "confirm", NAME]]);
  });

  test("acceptance 3 on the base run: A-002 and A-003 stay in the queue until a person closes them", async ({ page }) => {
    await fresh(page, { front: "13:59:55" });
    await page.goto("/?t=13:59:55#/inbox");
    await ready(page);
    await expect(strip(page, "A-002")).toBeVisible();
    await expect(strip(page, "A-003")).toBeVisible();
    await page.request.post("/api/session/front", { data: { run: BASE, replay_time: `${BASE_AT}14:04:00` } });
    await page.goto("about:blank");
    await page.goto("/#/inbox");
    await ready(page);
    await expect(clock(page)).toHaveText("14:04:00");
    await expect(strip(page, "A-002")).toBeVisible();
    await expect(strip(page, "A-003")).toBeVisible();
    await page.request.post("/api/cards/A-002/close", { data: { run: BASE, what: "real", reason: "Guard sent, handled on site", note: "", replay_time: `${BASE_AT}14:04:00` } });
    await page.reload();
    await ready(page);
    await expect(strip(page, "A-002")).toHaveCount(0);
    await expect(strip(page, "A-003")).toBeVisible();
  });

  test("site rules on the never-seen run: the address says why, the item does nothing, and no rule route is called", async ({ page }) => {
    await fresh(page, { run: NS, front: "12:03:30" });
    const calls: string[] = [];
    page.on("request", (r) => { if (r.url().includes("/api/rules")) calls.push(`${r.method()} ${new URL(r.url()).pathname}`); });
    await page.goto(`/?run=${NS}#/rules`);
    await ready(page);
    await expect(page.locator("main")).toContainText("Site rules are off for this run.");
    await expect(page.getByRole("button", { name: /Suggest a rule/ })).toHaveCount(0);
    await page.goto(`/?run=${NS}#/rules/new/1`);
    await expect(page.locator("main")).toContainText("Site rules are off for this run.");
    const before = page.url();
    await views(page).getByText("Site rules").click();
    expect(page.url()).toBe(before);
    expect(new Set(calls)).toEqual(new Set(["GET /api/rules"]));
  });

  test("on the never-seen run a card offers no Suggest a rule", async ({ page }) => {
    await fresh(page, { run: NS, front: "12:03:30" });
    await page.goto(`/?run=${NS}&t=12:03:30&open=A-015#/inbox`);
    await ready(page);
    await expect(panel(page)).toBeVisible();
    await expect(page.getByText("Suggest a rule")).toHaveCount(0);
  });

  test("switching to the never-seen run from the rules view shows the off box", async ({ page }) => {
    await both(page);
    await page.goto("/?t=13:59:55#/rules");
    await ready(page);
    await expect(page.getByRole("heading", { name: "Site rules" }).first()).toBeVisible();
    await choose(page, "Never-seen footage");
    await expect(page.locator("main")).toContainText("Site rules are off for this run.");
    await expect(page.locator("main")).not.toContainText("R-001");
    expect(page.url()).toContain("#/rules");
  });

  test("with one run listed the run is plain text and there is no menu button", async ({ page }) => {
    await page.route("**/api/settings", async (route) => {
      const response = await route.fetch();
      const body = await response.json();
      body.runs = body.runs.slice(0, 1);
      await route.fulfill({ response, json: body });
    });
    await fresh(page, { front: "13:59:55" });
    await page.goto("/?t=13:59:55#/inbox");
    await ready(page);
    await expect(page.locator("header")).toContainText("Recorded run 20261204-121359-r1");
    await expect(page.locator("header .right .fsub", { hasText: "Recorded run" })).toHaveText("Recorded run 20261204-121359-r1");
    await expect(page.locator("header button[aria-haspopup]")).toHaveCount(0);
    await expect(runButton(page)).toHaveCount(0);
  });

  test("the menu is its own layer: the header keeps its height", async ({ page }) => {
    await both(page);
    for (const width of [1280, 768, 360]) {
      await page.setViewportSize({ width, height: 900 });
      await page.goto("about:blank");
      await page.goto("/?t=13:59:55#/inbox");
      await ready(page);
      const header = page.locator("header");
      const closed = await header.boundingBox();
      const main = await page.locator("main.stage").boundingBox();
      await runButton(page).click();
      await expect(menu(page)).toBeVisible();
      const open = await header.boundingBox();
      expect(open!.height).toBe(closed!.height);
      expect((await page.locator("main.stage").boundingBox())!.y).toBe(main!.y);
      const box = await menu(page).boundingBox();
      expect(box!.y).toBeGreaterThanOrEqual(closed!.y + closed!.height - 1);   // under the button, over the page
      expect(box!.x).toBeGreaterThanOrEqual(0);
      expect(box!.x + box!.width).toBeLessThanOrEqual(width);
    }
  });

  test("the never-seen run's panel at 12:03:30 reads as the artboard does", async ({ page }) => {
    await fresh(page, { run: NS, front: "12:03:30" });
    await page.goto(`/?run=${NS}&t=12:03:30&open=A-015#/inbox`);
    await ready(page);
    const p = panel(page);
    await expect(p.locator("p.proc").first()).toContainText("What to do.");
    await expect(p).toContainText("Target: acknowledge within 60 s");
    await expect(strip(page, "A-001").locator(".over")).toHaveText("Overdue");
    await expect(checkRow(page, "Roster")).toContainText("No roster");
    await expect(checkRow(page, "Badge log")).toContainText("No door");
    await page.getByRole("button", { name: "Close with a reason" }).click();
    await expect(page.getByRole("form", { name: "Close this alert" })).toContainText("Close A-008 with the same reason");
  });
});

// ---- step 13: the unfolded replay bar, with a lane for each camera -------------------------------------------------------------------
test.describe("camera lanes", () => {
  const FIXTURE = "status-fixture";
  const NS = "20261204-141838";
  const bar = (page: Page) => page.locator("footer");
  const toggle = (page: Page) => bar(page).locator("button[aria-expanded]");
  const lanes = (page: Page) => bar(page).locator(".lanes .lane:not(.head):not(.play)");
  const lane = (page: Page, camera: string) => lanes(page).filter({ has: page.locator("strong", { hasText: camera }) });
  const group = (page: Page) => bar(page).getByRole("group", { name: "Replay speed" });
  /** The numbers of a style value such as "11.9%". */
  const pct = async (loc: Locator, prop: "left" | "width") => parseFloat(await loc.evaluate((el, p) => (el as HTMLElement).style.getPropertyValue(p), prop));
  const near = (got: number, want: number) => expect(Math.abs(got - want), `${got} should be within 0.1 of ${want}`).toBeLessThanOrEqual(0.1001);

  async function open(page: Page, path: string, run?: string) {
    await fresh(page, run ? { run } : {});
    await page.goto(path);
    await ready(page);
    await bar(page).locator(".lanes").waitFor();
  }

  test("Show cameras unfolds the bar: seven lanes, Fold to one line folds it, both are remembered", async ({ page }) => {
    await go(page, "/?t=13:59:55#/inbox");
    await expect(bar(page).locator(".lanes")).toHaveCount(0);
    await expect(toggle(page)).toHaveText("Show cameras");
    await toggle(page).click();
    await expect(toggle(page)).toHaveText("Fold to one line");
    await expect(toggle(page)).toHaveAttribute("aria-expanded", "true");
    await expect(bar(page)).not.toHaveClass(/\bfolded\b/);
    await expect(lanes(page)).toHaveCount(7);
    await expect(lanes(page).locator("> span:first-child strong")).toHaveText(["CAM-01", "CAM-02", "CAM-03", "CAM-04", "CAM-05", "CAM-06", "CAM-07"]);
    await expect(lanes(page).locator(".area")).toHaveText(
      [" Drop-off loop", " Car park", " Hall", " Staff room", " Waiting area", " Lobby", " Stairwell door"].map((t) => t.trim()),
    );
    await expect(bar(page).locator(".tape")).toHaveCount(0);
    await page.reload();
    await ready(page);
    await expect(toggle(page)).toHaveAttribute("aria-expanded", "true");
    await expect(lanes(page)).toHaveCount(7);
    await toggle(page).click();
    await expect(toggle(page)).toHaveAttribute("aria-expanded", "false");
    await expect(bar(page)).toHaveClass(/\bfolded\b/);
    await expect(bar(page).locator(".tape")).toHaveCount(1);
    await page.reload();
    await ready(page);
    await expect(toggle(page)).toHaveAttribute("aria-expanded", "false");
  });

  test("the transport: three rows of the artboard, and the head row of the lanes", async ({ page }) => {
    await open(page, "/?t=13:59:55&open=A-009&bar=open#/inbox");
    const rows = bar(page).locator(".transport > .ctl");
    await expect(rows).toHaveCount(3);
    await expect(rows.nth(0).getByRole("button")).toHaveText(["Previous alert", "Play", "Next alert"]);
    await expect(group(page).locator(".fsub")).toHaveText("Speed");
    await expect(rows.nth(2).getByRole("button")).toHaveText(["Fold to one line", "Reset session"]);
    await expect(bar(page).locator(".lane.head > span")).toHaveText(["Camera", /13:50.*14:04/, "Analysis"]);
    await expect(bar(page).locator(".lane.head .axis span")).toHaveText(["13:50", "13:52", "13:54", "13:56", "13:58", "14:00", "14:02", "14:04"]);
    await expect(bar(page).locator(".lane.play")).toHaveCount(1);
    await expect(bar(page).locator(".lanes")).toHaveAttribute("aria-hidden", "true");
  });

  test("at 13:59:55 with A-009 open: the bars, leads, marks and ticks sit where the artboard puts them", async ({ page }) => {
    await open(page, "/?t=13:59:55&open=A-009&bar=open#/inbox");
    await expect(page.locator("footer .lane.cur strong")).toHaveText("CAM-05");
    await expect(bar(page).locator(".lane.cur")).toHaveCount(1);
    const cam1 = lane(page, "CAM-01");
    await expect(cam1.locator(".bar")).toHaveCount(1);
    near(await pct(cam1.locator(".bar"), "left"), 11.9);
    near(await pct(cam1.locator(".bar"), "width"), 24.3);
    await expect(cam1.locator(".tick")).toHaveCount(1);
    near(await pct(cam1.locator(".tick"), "left"), 22.5);
    await expect(cam1.locator(".mk")).toHaveCount(1);
    near(await pct(cam1.locator(".mk"), "left"), 11.9);
    const cam3 = lane(page, "CAM-03");
    await expect(cam3.locator(".bar.dashed")).toHaveCount(1);
    await expect(cam3.locator(".tick")).toHaveCount(2);
    const cam5 = lane(page, "CAM-05");
    await expect(cam5.locator(".lead")).toHaveCount(1);
    near(await pct(cam5.locator(".lead"), "left"), 63.1);
    near(await pct(cam5.locator(".lead"), "width"), 6.2);
    near(await pct(cam5.locator(".mk"), "left"), 69.3);
    await expect(cam5.locator(".mk")).toHaveAttribute("data-shape", "diamond");
    const box = await cam5.locator(".mk svg").boundingBox();
    expect([box!.width, box!.height]).toEqual([18, 18]);
    const cam7 = lane(page, "CAM-07");
    await expect(cam7.locator(".mk")).toHaveCount(1);
    await expect(cam7.locator(".mk")).toHaveAttribute("data-shape", "dashed");
    near(await pct(cam7.locator(".mk"), "left"), 90.1);
    await expect(lanes(page).locator(".an")).toHaveText(Array(7).fill("On"));
    await expect(lane(page, "CAM-06").locator(".mk, .bar, .gap, .tick, .lead")).toHaveCount(0);
    // the children of a track come in the order of the artboard: gaps, bars, leads, marks, ticks
    const order = await cam1.locator(".track").evaluate((t) => Array.from(t.children).map((c) => c.classList[0]));
    expect(order).toEqual(["bar", "mk", "tick"]);
    // the now line stands at the front: 595 of 840 seconds
    near(await pct(bar(page).locator(".lane.play .now"), "left"), 70.8);
    await expect(bar(page).locator(".lane.play .now.look")).toHaveCount(0);
  });

  test("the screen reader sentence names every camera and ends with the analysis", async ({ page }) => {
    await open(page, "/?t=13:59:55&open=A-009&bar=open#/inbox");
    const words = (await bar(page).locator("p.sr").textContent())!;
    expect(words.startsWith("Run timeline by camera, 13:50 to 14:04.")).toBe(true);
    for (const part of ["CAM-01: 1 high.", "CAM-02: 2 high.", "CAM-03: 1 explained by records.", "CAM-05: 1 medium.", "CAM-06: none.", "CAM-07: 1 ahead."]) expect(words).toContain(part);
    expect(words.endsWith("Analysis is on for all 7 cameras.")).toBe(true);
  });

  test("the speed group: 1x is pressed, 16x runs the clock faster", async ({ page }) => {
    await open(page, "/?t=13:50:05&bar=open#/inbox");
    const buttons = group(page).getByRole("button");
    await expect(buttons).toHaveText(["1×", "4×", "16×"]);
    await expect(buttons.nth(0)).toHaveAttribute("aria-pressed", "true");
    await expect(buttons.nth(0)).toHaveClass(/\bon\b/);
    await expect(buttons.nth(2)).toHaveAttribute("aria-pressed", "false");
    await buttons.nth(2).click();
    await expect(buttons.nth(2)).toHaveAttribute("aria-pressed", "true");
    await expect(buttons.nth(2)).toHaveClass(/\bon\b/);
    await expect(buttons.nth(0)).toHaveAttribute("aria-pressed", "false");
    await expect(buttons.nth(0)).not.toHaveClass(/\bon\b/);
    await bar(page).getByRole("button", { name: "Play the replay" }).click();
    await page.waitForTimeout(1500);
    const seconds = (hms: string) => hms.split(":").reduce((n, p) => n * 60 + Number(p), 0);
    const now = seconds((await page.locator("header .clock").textContent())!);
    expect(now - seconds("13:50:05")).toBeGreaterThanOrEqual(16);       // at 1 times it would be one or two
    await bar(page).getByRole("button", { name: "Pause the replay" }).click();
  });

  test("Previous alert and Next alert work from the unfolded bar, and the dashed line is on the lanes while looking back", async ({ page }) => {
    await fresh(page, { front: "13:59:55" });
    await page.goto("/?bar=open&t=13:59:55#/inbox");
    await ready(page);
    const clockNow = page.locator("header .clock");
    await bar(page).getByRole("button", { name: "Go to the previous alert" }).click();
    await expect(clockNow).toHaveText("13:59:53");
    await expect(bar(page).locator(".lane.play .now.look")).toHaveCount(1);
    near(await pct(bar(page).locator(".lane.play .now.look"), "left"), (593 / 840) * 100);
    near(await pct(bar(page).locator(".lane.play .now:not(.look)"), "left"), 70.8);
    await expect(bar(page).getByRole("button", { name: "Return to the front" })).toBeVisible();
    await expect(bar(page).locator("p.sr")).toContainText("You are looking back at 13:59:53. The replay front is at 13:59:55.");
    await bar(page).getByRole("button", { name: "Go to the previous alert" }).click();
    await expect(clockNow).toHaveText("13:59:42");
    await bar(page).getByRole("button", { name: "Go to the next alert" }).click();
    await expect(clockNow).toHaveText("13:59:53");
    await bar(page).getByRole("button", { name: "Return to the front" }).click();
    await expect(clockNow).toHaveText("13:59:55");
    await expect(bar(page).locator(".lane.play .now.look")).toHaveCount(0);
  });

  test("a press on a lane does what it does on the tape: ahead moves the front, behind looks back, a mark looks at its time", async ({ page }) => {
    await fresh(page, { front: "13:55:00" });
    await page.goto("/?bar=open&t=13:55:00#/inbox");
    await ready(page);
    const clockNow = page.locator("header .clock");
    const track = lane(page, "CAM-06").locator(".track");
    const box = (await track.boundingBox())!;
    await track.click({ position: { x: (box.width * 756.5) / 840, y: 8 } });   // second 756, 14:02:36
    const seconds = (hms: string) => hms.split(":").reduce((n, p) => n * 60 + Number(p), 0);
    expect(seconds((await clockNow.textContent())!)).toBeGreaterThan(seconds("14:01:00"));
    await expect(bar(page).getByRole("button", { name: "Return to the front" })).toHaveCount(0);
    // behind the front: looking back at 13:52:00 (second 120 of 840)
    await track.click({ position: { x: (box.width * 120.5) / 840, y: 8 } });
    await expect(clockNow).toHaveText("13:52:00");
    await expect(bar(page).getByRole("button", { name: "Return to the front" })).toBeVisible();
    // a mark of CAM-01 looks at its own time: the first of its marks, 13:51:40
    await lane(page, "CAM-01").locator(".mk").first().click();
    await expect(clockNow).toHaveText("13:51:40");
  });

  test("on the camera status fixture CAM-06 and CAM-07 show a gap and their state", async ({ page }) => {
    await open(page, `/?run=${FIXTURE}&t=13:59:55&bar=open#/inbox`, FIXTURE);
    const cam6 = lane(page, "CAM-06"), cam7 = lane(page, "CAM-07");
    await expect(cam6.locator(".gap")).toHaveCount(1);
    near(await pct(cam6.locator(".gap"), "left"), 52.0);
    await expect(cam6.locator(".an")).toHaveText("Degraded");
    await expect(cam7.locator(".gap")).toHaveCount(1);
    near(await pct(cam7.locator(".gap"), "left"), 64.0);
    await expect(cam7.locator(".an")).toHaveText("Not judged");
    await expect(lane(page, "CAM-01").locator(".an")).toHaveText("On");
    const words = (await bar(page).locator("p.sr").textContent())!;
    expect(words.endsWith("CAM-06 is degraded and CAM-07 is not judged. Analysis is on for the other 5 cameras.")).toBe(true);
    // the first child of a track is the gap, before the bars and the marks
    expect(await cam7.locator(".track").evaluate((t) => t.children[0].className)).toBe("gap");
  });

  test("bar=open in the address unfolds the bar whatever was remembered", async ({ page }) => {
    await page.addInitScript(() => localStorage.setItem("gs.bar", "folded"));
    await open(page, "/?t=13:59:55&bar=open#/inbox");
    await expect(toggle(page)).toHaveAttribute("aria-expanded", "true");
    await expect(lanes(page)).toHaveCount(7);
  });

  test("the band's Show cameras unfolds the lanes", async ({ page }) => {
    await fresh(page, { run: FIXTURE });
    await page.goto(`/?run=${FIXTURE}&t=13:59:55#/inbox`);
    await ready(page);
    await expect(bar(page).locator(".lanes")).toHaveCount(0);
    await page.locator(".band.cam").getByRole("button", { name: "Show cameras" }).click();
    await expect(lanes(page)).toHaveCount(7);
  });

  test("on the never-seen run the lanes list its 15 cameras and no two marks of a lane are closer than 14 px", async ({ page }) => {
    await open(page, `/?run=${NS}&t=12:03:30&bar=open#/inbox`, NS);
    const count = await lanes(page).count();
    expect(count).toBe(15);
    const faults = await lanes(page).evaluateAll((rows) => rows.flatMap((row) => {
      const xs = Array.from(row.querySelectorAll(".mk")).map((m) => m.getBoundingClientRect()).map((r) => r.left + r.width / 2).sort((a, b) => a - b);
      return xs.flatMap((x, i) => (i > 0 && x - xs[i - 1] < 13.9 ? [`${row.querySelector("strong")?.textContent}: ${(x - xs[i - 1]).toFixed(1)} px`] : []));
    }));
    expect(faults).toEqual([]);
  });
});

// ---- step 13: the new-alert notice and screen readers --------------------------------------------------------------------------------
test.describe("the new-alert notice and screen readers", () => {
  const band = (page: Page) => page.locator(".band.high");
  /** The text a screen reader reads from the band: everything that is not inside an aria-hidden element. */
  const spoken = (page: Page) => band(page).evaluate((root) => {
    const read = (node: Node): string => {
      if (node.nodeType === Node.TEXT_NODE) return node.textContent ?? "";
      if (!(node instanceof Element) || node.getAttribute("aria-hidden") === "true") return "";
      return Array.from(node.childNodes).map(read).join(" ");
    };
    return read(root).replace(/\s+/g, " ").trim();
  });

  test("the band's spoken text names the alert's own time and does not change while the replay plays", async ({ page }) => {
    await fresh(page, { front: "13:59:45", events: [{ type: "opened", card: "A-009", at: "13:59:45" }] });
    await page.request.post("/api/session/front", { data: { run: "20261204-121359-r1", replay_time: "2018-03-11T13:59:55" } });
    await page.goto("/?t=13:59:55#/inbox");
    await ready(page);
    await expect(band(page)).toHaveAttribute("role", "alert");
    const first = await spoken(page);
    expect(first).toContain("New high alert at 13:59:53. Person on the floor, CAM-04 Staff room.");
    expect(first).not.toMatch(/ago/);
    // what a person sees is the same as before: the seconds since the alert
    await expect(band(page).locator(".msg strong")).toHaveText("New high alert, 2 s ago.");
    await page.locator("footer").getByRole("button", { name: "Play the replay" }).click();
    await expect(band(page).locator(".msg strong")).toHaveText("New high alert, 4 s ago.", { timeout: 6000 });
    expect(await spoken(page)).toBe(first);
  });

  test("with several new alerts the spoken text names the count and the newest one's time, and stays the same", async ({ page }) => {
    await fresh(page, { front: "13:59:55" });
    await page.goto("/?t=13:59:55#/inbox");
    await ready(page);
    const first = await spoken(page);
    expect(first).toContain("5 new high alerts. The newest came at 13:59:53: Person on the floor, CAM-04 Staff room.");
    await page.locator("footer").getByRole("button", { name: "Play the replay" }).click();
    await expect(band(page).locator(".msg")).toHaveText(/The newest, [3-9] s ago:/, { timeout: 6000 });
    expect(await spoken(page)).toBe(first);
  });
});

// A view must never be taller than its content plus the frame (the header, the bands and the replay bar).
// The window is a laptop's: each size is a block of its own.
test.describe("no empty space to scroll", () => {
  const VIEWS: { name: string; path: string; rows?: number; prepare: (page: Page) => Promise<void> }[] = [
    // the log lists the session start and two alert rows (A-001 at 13:50:11, A-002 at 13:51:23): three rows at 13:51:30
    { name: "the shift log with three rows", path: "/?t=13:51:30#/log", rows: 3, prepare: (page) => fresh(page, { front: "13:51:30" }) },
    { name: "the wishes with no wishes", path: "/?t=13:50:05#/rules/wishes", prepare: (page) => fresh(page, { front: "13:50:05" }) },
    { name: "the quiet Inbox", path: "/?t=13:50:05#/inbox", prepare: (page) => fresh(page, { front: "13:50:05" }) },
  ];
  for (const size of LAPTOPS) {
    test.describe(size.name, () => {
      test.use({ viewport: { width: size.width, height: size.height } });
      for (const view of VIEWS) {
        test(view.name, async ({ page }) => {
          await view.prepare(page);
          await page.goto(view.path);
          await ready(page);
          if (view.rows !== undefined) await expect(page.locator(".logt li:not(.hd)")).toHaveCount(view.rows);
          const found = await checkScroll(page);
          expect(found.emptyEnds).toEqual([]);
          // where what is drawn fits in the window (always at 1440x900 and 1512x982) the page does not scroll at all
          if (size.height >= 900) expect(found.pageNeeds).toBeLessThanOrEqual(size.height);
          if (found.pageNeeds <= size.height) expect(found.pageScrolls, `needs ${found.pageNeeds} px of ${size.height}`).toBe(false);
        });
      }
    });
  }
});

test.describe("one scroll bar at a time", () => {
  for (const size of LAPTOPS) {
    test.describe(size.name, () => {
      test.use({ viewport: { width: size.width, height: size.height } });
      // A-009 acknowledged at 14:00:40, then the close form opened with the button
      const opened = async (page: Page) => {
        await fresh(page, { front: "14:00:40", events: [{ type: "acknowledged", card: "A-009", at: "14:00:40" }] });
        await page.goto("/?t=14:00:40&open=A-009#/inbox");
        await ready(page);
        await page.getByRole("button", { name: "Close with a reason" }).click();
        await expect(page.getByRole("form", { name: "Close this alert" })).toBeVisible();
      };

      test("with the close form open the page and the panel do not both scroll", async ({ page }) => {
        await opened(page);
        const found = await checkScroll(page);
        expect(found.nested).toEqual([]);
        expect(found.emptyEnds).toEqual([]);
        if (size.height >= 900) {
          // the window fits the stage: the page stays still, the panel scrolls inside and ends inside the window
          expect(found.pageScrolls, "the page scrolls").toBe(false);
          const panel = await page.locator("article.detail").evaluate((el) => {
            const box = el.getBoundingClientRect(), body = el.querySelector(".dbody")!;      // the scrolling part of the panel
            return { scrolls: body.scrollHeight > body.clientHeight + 1, bottom: box.bottom, top: box.top, doc: document.documentElement.scrollHeight, win: window.innerHeight };
          });
          expect(panel.scrolls, "the panel scrolls inside").toBe(true);
          expect(panel.bottom).toBeLessThanOrEqual(panel.win);
          expect(panel.top).toBeGreaterThanOrEqual(0);
          expect(panel.doc).toBe(panel.win);
        }
      });

      test("with the close form open and a long note the page and the panel do not both scroll", async ({ page }) => {
        await visit(page, states.find((s) => s.name === "alert-close-form-laptop")!, "light");
        await expect(page.getByLabel(/^Note/)).toHaveValue(/Step 12/);
        const found = await checkScroll(page);
        expect(found.nested).toEqual([]);
        expect(found.emptyEnds).toEqual([]);
      });
    });
  }
});

// ---- the report: the guard's note and the model's summary ---------------------------------------------------

test.describe("the report shows the note and only a real summary", () => {
  const SENT = "Guard sent, handled on site";
  const DRAFT = {
    title: "Unattended bag", summary: "A person left a black bag by the bench at 13:58:59. The guard was asked to check it.",
    timeline: [], context_checked: [], open_points: [], flags: [], checks: "All times and cameras match the evidence.",
  };
  const report = (page: Page) => panel(page).locator("section.report");
  const noteRow = (page: Page) => report(page).locator("dl.kv").first().locator("dd").nth(8);
  for (const size of LAPTOPS) {
    test.describe(size.name, () => {
      test.use({ viewport: { width: size.width, height: size.height } });
      const opened = async (page: Page, closes: Parameters<typeof fresh>[1]["closes"] = []) => {
        await fresh(page, { front: "14:00:40", events: [{ type: "acknowledged", card: "A-009", at: "14:00:40" }], closes });
        await page.goto("/?t=14:00:40&open=A-009#/inbox");
        await ready(page);
      };

      test("before a draft: no Summary box, no Checks box, no word Empty; the optional line and the button", async ({ page }) => {
        await page.route("**/report-draft", (route) => route.abort());     // the net: no model is reached from a test
        await opened(page);
        await panel(page).getByRole("button", { name: "Close with a reason" }).click();
        await expect(report(page)).toBeVisible();
        await report(page).getByRole("button", { name: "Report draft", exact: true }).click();      // folded while the form is open
        await expect(report(page).locator("h4", { hasText: "Summary" })).toHaveCount(0);
        await expect(report(page).locator("h4", { hasText: "Checks" })).toHaveCount(0);
        await expect(report(page)).not.toContainText("Empty");
        await expect(report(page)).not.toContainText("Filled in after a draft");
        await expect(report(page).locator(".slot")).toHaveCount(0);
        await expect(report(page)).toContainText("Optional: draft a summary with the model, about 1 cent.");
        await expect(report(page).getByRole("button", { name: "Draft the report" })).toBeVisible();
        await expect(report(page).locator("dl.kv").first().locator("dt").nth(8)).toHaveText("Guard's note");
        await expect(noteRow(page)).toHaveText("Set when you close");
      });

      test("after a draft: the heading, the text, the checks and Draft it again", async ({ page }) => {
        await page.route("**/report-draft", (route) => route.fulfill({ json: DRAFT }));
        await opened(page);
        await panel(page).getByRole("button", { name: "Close with a reason" }).click();
        await report(page).getByRole("button", { name: "Report draft", exact: true }).click();      // folded while the form is open
        await report(page).getByRole("button", { name: "Draft the report" }).click();
        await expect(report(page).locator("h4", { hasText: /^Summary, written by the model$/ })).toBeVisible();
        await expect(report(page).locator(".slot")).toHaveText(DRAFT.summary);
        await expect(report(page).locator("h4", { hasText: /^Checks$/ }).locator("xpath=..")).toContainText(DRAFT.checks);
        await expect(report(page).getByRole("button", { name: "Draft it again" })).toBeVisible();
        await expect(report(page)).toContainText("About 1 cent each time.");
        await expect(report(page)).not.toContainText("Optional: draft a summary");
      });

      test("after a close with a note the row Guard's note shows it, and the timeline keeps its line", async ({ page }) => {
        await opened(page, [{ card: "A-009", what: "real", reason: SENT, note: "A cleaner moved the bag.", at: "14:00:40" }]);
        await expect(report(page)).toBeVisible();
        await expect(report(page).locator("dl.kv").first().locator("dt").nth(8)).toHaveText("Guard's note");
        await expect(noteRow(page)).toHaveText("A cleaner moved the bag.");
        await expect(report(page).locator("dl.kv.times dd").last()).toHaveText(`Closed by ${NAME}: ${SENT} (A cleaner moved the bag).`);
        await expect(report(page).locator("h4", { hasText: "Summary" })).toHaveCount(0);
        await expect(report(page)).not.toContainText("Empty");
      });

      test("after a close without a note the row says No note.", async ({ page }) => {
        await opened(page, [{ card: "A-009", what: "real", reason: SENT, at: "14:00:40" }]);
        await expect(noteRow(page)).toHaveText("No note.");
      });

      test("a false alarm keeps its sentence and shows no report", async ({ page }) => {
        await opened(page, [{ card: "A-009", what: "false_alarm", reason: "Camera mistake", note: "A shadow.", at: "14:00:40" }]);
        await expect(report(page)).toHaveText(/No report for a false alarm\. Your reason is kept in the shift log\./);
        await expect(report(page).locator("h4")).toHaveCount(0);
      });
    });
  }
});

// ---- after "Close this alert": the panel goes to its top and says what was done -------------------------------

test.describe("after Close this alert", () => {
  const SENT = "Guard sent, handled on site";
  const form = (page: Page) => page.getByRole("form", { name: "Close this alert" });
  const closeButton = (page: Page) => panel(page).getByRole("button", { name: "Close this alert", exact: true });
  const closedLine = (page: Page) => panel(page).getByRole("status").filter({ hasText: /^Closed by|^Closed at/ });
  const report = (page: Page) => panel(page).locator("section.report");
  const nextCard = async (page: Page) => {
    const first = page.locator(`${FIRST_BAY} li.strip`).first();
    const card = (await first.locator(".cid").textContent())!.trim();
    const title = (await first.locator("button.open").textContent())!.trim();
    return { card, title, name: `Next alert: ${card}, ${title}` };
  };
  /** Where the panel and the window are scrolled to. */
  const scrolled = (page: Page) => page.evaluate(() => {
    const box = document.querySelector("article.detail")!;
    const top = box.getBoundingClientRect().top;
    return { panel: document.querySelector("article.detail .dbody")!.scrollTop, window: window.scrollY, top, inside: top >= 0 && top < window.innerHeight };
  });
  const scrollDown = (page: Page) => page.evaluate(() => {
    document.querySelector("article.detail .dbody")!.scrollTop = 100000;
    window.scrollTo(0, 100000);
  });

  async function a009(page: Page) {
    await fresh(page, { front: "14:00:40", events: [{ type: "acknowledged", card: "A-009", at: "14:00:40" }] });
    await page.goto("/?t=14:00:40&open=A-009#/inbox");
    await ready(page);
    await page.waitForSelector("section.board .strip");
  }

  test.beforeEach(async ({ page }) => {
    await page.route("**/report-draft", (route) => route.abort());     // the net: no model is reached from a test
  });

  for (const size of LAPTOPS) {
    test.describe(size.name, () => {
      test.use({ viewport: { width: size.width, height: size.height } });

      test("a real incident: the panel goes to its top, the line has the focus, the report is under it, Next alert opens the next card", async ({ page }) => {
        await a009(page);
        const next = await nextCard(page);
        await panel(page).getByRole("button", { name: "Close with a reason" }).click();
        await form(page).getByLabel("Reason", { exact: true }).selectOption(SENT);
        await scrollDown(page);
        const before = await scrolled(page);
        expect(before.panel + before.window, "the panel and the page are scrolled before the close").toBeGreaterThan(0);
        await closeButton(page).click();

        const line = closedLine(page);
        await expect(line).toHaveText(`Closed by ${NAME} at 14:00:40: ${SENT}.`);
        await expect(line).toBeFocused();
        await expect(line).toHaveAttribute("tabindex", "-1");
        const after = await scrolled(page);
        expect(after.panel, "the panel is at its top").toBe(0);
        expect(after.inside, `the panel's top is at ${after.top}`).toBe(true);
        await expect(line).toBeInViewport();

        // the block sits directly under the head, the report directly under the line, and the report is drawn once
        // the row holds the line and, to its right (or under it when the panel is narrow), the Next alert button; the report follows the row
        const row = line.locator("xpath=..");
        expect(await row.evaluate((el) => el.previousElementSibling === null && el.parentElement?.previousElementSibling?.classList.contains("dhead"))).toBe(true);
        expect(await row.evaluate((el) => el.nextElementSibling?.matches("section.report"))).toBe(true);
        expect(await line.evaluate((el) => el.previousElementSibling === null && el.nextElementSibling?.classList.contains("btns"))).toBe(true);
        await expect(report(page)).toHaveCount(1);
        await expect(report(page).locator("dl.kv").first().locator("dd").nth(7)).toHaveText(`A real incident, closed by ${NAME}`);
        const where = await page.evaluate(() => {
          const row = document.querySelector("article.detail .closedrow")!.getBoundingClientRect();
          const report = document.querySelector("article.detail section.report")!.getBoundingClientRect();
          const button = document.querySelector("article.detail .closedrow button")!.getBoundingClientRect();
          const panel = document.querySelector("article.detail")!.getBoundingClientRect();
          return { gap: report.top - row.bottom, button, panel, win: window.innerHeight, winW: window.innerWidth };
        });
        expect(where.gap).toBeGreaterThanOrEqual(0);
        expect(where.gap, "the report is directly under the row").toBeLessThanOrEqual(40);
        // the Next alert button is in reach: inside the window and inside the panel, without scrolling
        expect(where.button.top).toBeGreaterThanOrEqual(Math.max(0, where.panel.top));
        expect(where.button.bottom).toBeLessThanOrEqual(Math.min(where.win, where.panel.bottom));
        expect(where.button.left).toBeGreaterThanOrEqual(where.panel.left);
        expect(where.button.right).toBeLessThanOrEqual(Math.min(where.winW, where.panel.right));
        await expect(panel(page).getByRole("button", { name: next.name, exact: true })).toBeInViewport({ ratio: 1 });
        await expect(panel(page).locator("section.report")).not.toHaveCount(2);

        // Next alert: its words are the strip it opens, and it opens that card like a click on the strip
        const button = panel(page).getByRole("button", { name: next.name, exact: true });
        await expect(button).toHaveText(next.name);
        await expect(button).not.toHaveAttribute("aria-disabled", "true");
        await expect(panel(page)).not.toContainText("No other alert is waiting.");
        await button.scrollIntoViewIfNeeded();
        await button.click();
        await expect(panel(page).locator("h2.atitle")).toHaveText(next.title);
        await expect(panel(page).locator(".dhead .who")).toContainText(next.card);
        await expect(strip(page, next.card).getByRole("button").first()).toHaveAttribute("aria-current", "true");
        const opened = await lines(page, "opened");
        expect(opened[opened.length - 1].card).toBe(next.card);
        await expect(closedLine(page)).toHaveCount(0);
      });

      test("a false alarm: the same block, with the short No report block under the line", async ({ page }) => {
        await a009(page);
        await panel(page).getByRole("button", { name: "Close with a reason" }).click();
        await form(page).getByRole("radio", { name: /A false alarm/ }).check();
        await form(page).getByLabel("Reason", { exact: true }).selectOption("Camera mistake");
        await scrollDown(page);
        await closeButton(page).click();
        await expect(closedLine(page)).toHaveText(`Closed by ${NAME} at 14:00:40: Camera mistake.`);
        await expect(closedLine(page)).toBeFocused();
        expect((await scrolled(page)).panel).toBe(0);
        expect((await scrolled(page)).inside).toBe(true);
        await expect(report(page)).toHaveCount(1);
        expect(await closedLine(page).evaluate((el) => el.parentElement?.nextElementSibling?.matches("section.report"))).toBe(true);
        await expect(report(page).locator("p")).toHaveText("No report for a false alarm. Your reason is kept in the shift log.");
        await expect(panel(page).getByRole("button", { name: /^Next alert/ })).toBeVisible();
      });

      test("a reason with a note gives the note in brackets", async ({ page }) => {
        await a009(page);
        await panel(page).getByRole("button", { name: "Close with a reason" }).click();
        await form(page).getByLabel("Reason", { exact: true }).selectOption("Other, see the note");
        await form(page).getByLabel("Note").fill("A cleaner moved the bag.");
        await closeButton(page).click();
        await expect(closedLine(page)).toHaveText(`Closed by ${NAME} at 14:00:40: Other, see the note (A cleaner moved the bag).`);
      });

      test("Confirm and close: the line ends Explanation confirmed.", async ({ page }) => {
        await fresh(page, { front: "13:59:55" });
        await page.goto("/?t=13:59:55&open=A-001#/inbox");
        await ready(page);
        await page.waitForSelector("section.board .strip");
        await scrollDown(page);
        await panel(page).getByRole("button", { name: "Confirm and close" }).click();
        await expect(closedLine(page)).toHaveText(`Closed by ${NAME} at 13:59:55: Explanation confirmed.`);
        await expect(closedLine(page)).toBeFocused();
        expect((await scrolled(page)).panel).toBe(0);
        expect((await scrolled(page)).inside).toBe(true);
        expect(await closedLine(page).evaluate((el) => el.parentElement?.nextElementSibling?.matches("section.report"))).toBe(true);
        await expect(report(page).locator("p")).toHaveText("No report for a false alarm. Your reason is kept in the shift log.");
      });

      test("with every card closed Next alert is off and says why", async ({ page }) => {
        const at = "14:00:30";
        const closes = ["A-001", "A-002", "A-003", "A-007", "A-008", "A-009", "A-010"].map((card) =>
          card === "A-001" ? { card, what: "confirm", reason: "Explanation confirmed", at } : { card, what: "real", reason: SENT, at });
        await fresh(page, { front: at, closes });
        await page.goto("/?t=14:00:30&open=A-009#/inbox");
        await ready(page);
        await expect(page.locator("section.board .strip")).toHaveCount(0);
        await expect(closedLine(page)).toHaveText(`Closed by ${NAME} at ${at}: ${SENT}.`);
        const button = panel(page).getByRole("button", { name: /^Next alert/ });
        await expect(button).toHaveText("Next alert");
        await expect(button).toHaveAttribute("aria-disabled", "true");
        await expect(panel(page).getByText("No other alert is waiting.")).toBeVisible();
        const before = (await lines(page, "opened")).length;
        await button.click({ force: true });
        await page.waitForTimeout(200);
        expect((await lines(page, "opened")).length).toBe(before);
        await expect(panel(page).locator("h2.atitle")).toHaveText("Unattended object");
      });

      test("a card that was already closed when it is opened shows the block without taking the focus", async ({ page }) => {
        await fresh(page, { front: "14:00:40", events: [{ type: "acknowledged", card: "A-009", at: "14:00:40" }],
          closes: [{ card: "A-009", what: "real", reason: SENT, at: "14:00:40" }] });
        await page.goto("/?t=14:00:40&open=A-009#/inbox");
        await ready(page);
        await expect(closedLine(page)).toHaveText(`Closed by ${NAME} at 14:00:40: ${SENT}.`);
        await expect(closedLine(page)).not.toBeFocused();
      });
    });
  }
});

// ---- the alert panel on a laptop: two columns when they fit, a bar for the close buttons, a report that folds -------------------------

test.describe("the alert panel on a laptop", () => {
  const SENT = "Guard sent, handled on site";
  const SIZES = [...LAPTOPS, { name: "1340x900", width: 1340, height: 900 }, { name: "1920x1080", width: 1920, height: 1080 }];
  const form = (page: Page) => page.getByRole("form", { name: "Close this alert" });
  const report = (page: Page) => panel(page).locator("section.report");
  const fold = (page: Page) => report(page).getByRole("button", { name: "Report draft", exact: true });
  /** The close and cancel buttons of the open form, wherever they are drawn (in the form, or in the bar of the panel). */
  const closeButton = (page: Page) => panel(page).getByRole("button", { name: "Close this alert", exact: true });
  const cancelButton = (page: Page) => panel(page).getByRole("button", { name: "Cancel", exact: true });

  const columns = (page: Page) => page.evaluate(() => {
    const box = (sel: string) => { const r = document.querySelector(sel)!.getBoundingClientRect(); return { left: r.left, top: r.top, right: r.right, bottom: r.bottom, width: r.width }; };
    return { left: box(".detail .two > .left"), right: box(".detail .two > .right") };
  });

  async function a009(page: Page, width: number, height: number) {
    await page.setViewportSize({ width, height });
    await fresh(page, { front: "14:00:40", events: [{ type: "acknowledged", card: "A-009", at: "14:00:40" }] });
    await page.goto("/?t=14:00:40&open=A-009#/inbox");
    await ready(page);
    await page.waitForSelector("section.board .strip");
  }

  test.beforeEach(async ({ page }) => {
    await page.route("**/report-draft", (route) => route.abort());     // the net: no model is reached from a test
  });

  for (const size of SIZES) {
    test.describe(size.name, () => {
      test.use({ viewport: { width: size.width, height: size.height } });
      test("with A-009 open the panel has two columns side by side", async ({ page }) => {
        await a009(page, size.width, size.height);
        const { left, right } = await columns(page);
        expect(Math.abs(left.top - right.top), "the two columns start at the same height").toBeLessThanOrEqual(1);
        expect(right.left, "the right column is to the right").toBeGreaterThan(left.left + 100);
        expect(left.right, "they do not touch").toBeLessThanOrEqual(right.left - 24);
        expect(left.width, "the left column is 340 to 400 px").toBeGreaterThanOrEqual(339.5);
        expect(left.width).toBeLessThanOrEqual(400.5);
        expect(right.width, "the right column is at least 320 px").toBeGreaterThanOrEqual(319.5);
        expect(right.left - left.right, "the gap is 24 to 28 px").toBeGreaterThanOrEqual(23.5);
        expect(right.left - left.right).toBeLessThanOrEqual(28.5);
      });

      test("Nearby comes after the log of this alert, in the document and on the screen", async ({ page }) => {
        await a009(page, size.width, size.height);
        const where = await page.evaluate(() => {
          const log = document.querySelector("#l1")!, near = document.querySelector("#n1")!;
          const a = log.getBoundingClientRect(), b = near.getBoundingClientRect();
          return {
            after: !!(log.compareDocumentPosition(near) & Node.DOCUMENT_POSITION_FOLLOWING),
            below: b.top >= a.bottom - 1,
            sameColumn: Math.abs(a.left - b.left) <= 1,
            inRight: !!near.closest(".two > .right"),
          };
        });
        expect(where).toEqual({ after: true, below: true, sameColumn: true, inRight: true });
      });

      test("with the close form open the buttons are in reach and inside the panel", async ({ page }) => {
        await a009(page, size.width, size.height);
        await panel(page).getByRole("button", { name: "Close with a reason" }).click();
        await expect(form(page)).toBeVisible();
        await page.evaluate(() => { document.querySelectorAll(".detail, .detail .dbody").forEach((el) => { el.scrollTop = 0; }); window.scrollTo(0, 0); });
        const where = async () => page.evaluate(() => {
          const panelBox = document.querySelector(".detail")!.getBoundingClientRect();
          const find = (name: string) => Array.from(document.querySelectorAll<HTMLButtonElement>(".detail button")).find((b) => b.textContent!.trim() === name)!;
          const one = (name: string) => {
            const button = find(name), r = button.getBoundingClientRect();
            return {
              inWindow: r.top >= 0 && r.bottom <= window.innerHeight && r.left >= 0 && r.right <= window.innerWidth,
              inPanel: r.top >= panelBox.top && r.bottom <= panelBox.bottom && r.left >= panelBox.left && r.right <= panelBox.right,
              inForm: !!button.closest("form"),
              inBody: !!button.closest(".dbody"),
              owner: button.getAttribute("form") !== null ? document.getElementById(button.getAttribute("form")!)?.tagName ?? null : button.closest("form")?.tagName ?? null,
            };
          };
          return { close: one("Close this alert"), cancel: one("Cancel") };
        });
        // the panel scrolls inside: the buttons are in a bar under its scrolling part, tied to the form by the form attribute
        const found = await where();
        for (const b of [found.close, found.cancel]) {
          expect(b.inWindow, "inside the window").toBe(true);
          expect(b.inPanel, "inside the panel").toBe(true);
          expect(b.inForm, "outside the form element").toBe(false);
          expect(b.inBody, "outside the scrolling part").toBe(false);
        }
        expect(found.close.owner).toBe("FORM");
        // and they stay there when the scrolling part is scrolled to its end
        await page.locator(".detail .dbody").evaluate((el) => { el.scrollTop = el.scrollHeight; });
        expect(await where()).toEqual(found);
      });

      test("the close button of the bar closes the card, and Cancel closes the form with the focus on its button", async ({ page }) => {
        await a009(page, size.width, size.height);
        await panel(page).getByRole("button", { name: "Close with a reason" }).click();
        await cancelButton(page).click();
        await expect(form(page)).toHaveCount(0);
        await expect(closeButton(page)).toHaveCount(0);
        await expect(panel(page).getByRole("button", { name: "Close with a reason" })).toBeFocused();
        await panel(page).getByRole("button", { name: "Close with a reason" }).click();
        await expect(closeButton(page)).toHaveAttribute("aria-disabled", "true");
        await form(page).getByLabel("Reason", { exact: true }).selectOption(SENT);
        await expect(closeButton(page)).not.toHaveAttribute("aria-disabled", "true");
        await closeButton(page).click();
        await expect(panel(page).getByRole("status").filter({ hasText: /^Closed by/ })).toHaveText(`Closed by ${NAME} at 14:00:40: ${SENT}.`);
        await expect(closeButton(page)).toHaveCount(0);
        expect(await panel(page).locator(".dbar > *").count(), "the bar is empty after the close").toBe(0);
      });

      test("the report is folded while the form is open, opens and folds again, and is open after a close", async ({ page }) => {
        await a009(page, size.width, size.height);
        await expect(report(page)).toHaveCount(0);
        await panel(page).getByRole("button", { name: "Close with a reason" }).click();
        await expect(fold(page)).toHaveAttribute("aria-expanded", "false");
        const id = await fold(page).getAttribute("aria-controls");
        expect(id).toBeTruthy();
        await expect(page.locator(`[id="${id}"]`)).toBeHidden();
        await expect(report(page).locator("dl.kv").first()).toBeHidden();
        await fold(page).click();
        await expect(fold(page)).toHaveAttribute("aria-expanded", "true");
        await expect(page.locator(`[id="${id}"]`)).toBeVisible();
        await expect(report(page).locator("dl.kv").first()).toBeVisible();
        await fold(page).click();
        await expect(fold(page)).toHaveAttribute("aria-expanded", "false");
        await expect(report(page).locator("dl.kv").first()).toBeHidden();
        // the keyboard works too
        await fold(page).focus();
        await page.keyboard.press("Enter");
        await expect(fold(page)).toHaveAttribute("aria-expanded", "true");
        await form(page).getByLabel("Reason", { exact: true }).selectOption(SENT);
        await closeButton(page).click();
        await expect(panel(page).getByRole("status").filter({ hasText: /^Closed by/ })).toBeVisible();
        await expect(fold(page)).toHaveAttribute("aria-expanded", "true");
        await expect(report(page).locator("dl.kv").first()).toBeVisible();
        // a person can fold it there too
        await fold(page).click();
        await expect(fold(page)).toHaveAttribute("aria-expanded", "false");
      });
    });
  }

  test("below the width where two columns fit, the panel is one column", async ({ page }) => {
    await page.setViewportSize({ width: 760, height: 900 });
    await fresh(page, { front: "13:59:55" });
    await page.goto("/?t=13:59:55&open=A-009#/inbox");
    await ready(page);
    const { left, right } = await columns(page);
    expect(right.top).toBeGreaterThanOrEqual(left.bottom - 1);
    expect(Math.abs(right.left - left.left)).toBeLessThanOrEqual(1);
  });

  test("the two columns follow the panel's width, not the window's: a window of 1560 px with the queue open has them, and so does 1559", async ({ page }) => {
    for (const width of [1559, 1560, 1561]) {
      await page.setViewportSize({ width, height: 1000 });
      await fresh(page, { front: "13:59:55" });
      await page.goto("/?t=13:59:55&open=A-009#/inbox");
      await ready(page);
      const { left, right } = await columns(page);
      expect(Math.abs(left.top - right.top), `at ${width}`).toBeLessThanOrEqual(1);
      expect(right.left, `at ${width}`).toBeGreaterThan(left.right);
    }
  });
});

// ---- below 1340 px, opening a card shows it ----------------------------------------------------------------------

test.describe("below 1340 px, opening a card shows it", () => {
  const SIDES = [
    { name: "1260x700", width: 1260, height: 700 }, { name: "1280x720", width: 1280, height: 720 },
    { name: "1100x700", width: 1100, height: 700 }, { name: "1339x900", width: 1339, height: 900 },
  ];
  const OVER = [{ name: "1099x700", width: 1099, height: 700 }, { name: "390x800", width: 390, height: 800 }];
  const queue = (page: Page) => page.locator("section.board");
  const title = (page: Page) => panel(page).locator("h2.atitle");
  const back = (page: Page) => panel(page).getByRole("button", { name: "Back to the queue", exact: true });
  const openA009 = async (page: Page, width: number, height: number) => {
    await page.setViewportSize({ width, height });
    await fresh(page, { front: "13:59:55" });
    await page.goto("/?t=13:59:55#/inbox");
    await ready(page);
    await page.waitForSelector("section.board .strip");
  };
  /** Where things are, in the window. */
  const where = (page: Page) => page.evaluate(() => {
    const rect = (sel: string) => { const el = document.querySelector(sel); if (!el) return null; const r = el.getBoundingClientRect(); return { left: r.left, right: r.right, top: r.top, bottom: r.bottom, width: r.width }; };
    return {
      pageY: window.scrollY, pageScrolls: document.documentElement.scrollHeight > window.innerHeight + 1, win: window.innerHeight,
      winWidth: window.innerWidth, board: rect("section.board"), detail: rect("article.detail"), title: rect("article.detail h2.atitle"),
    };
  });

  test.beforeEach(async ({ page }) => {
    await page.route("**/report-draft", (route) => route.abort());     // the net: no model is reached from a test
  });

  for (const size of SIDES) {
    test.describe(`${size.name}: the queue and the panel sit side by side`, () => {
      test.use({ viewport: { width: size.width, height: size.height } });

      test("opening A-009 shows its panel in the window, beside the queue, and the page does not scroll", async ({ page }) => {
        await openA009(page, size.width, size.height);
        await strip(page, "A-009").locator("button.open").click();
        await expect(title(page)).toHaveText("Unattended object");
        const at = await where(page);
        expect(at.pageScrolls, "the page does not scroll").toBe(false);
        expect(at.pageY).toBe(0);
        expect(at.title!.top, "the title is inside the window").toBeGreaterThanOrEqual(0);
        expect(at.title!.bottom).toBeLessThanOrEqual(at.win);
        expect(at.detail!.bottom, "the panel ends inside the window").toBeLessThanOrEqual(at.win);
        expect(at.detail!.left, "the panel is beside the queue").toBeGreaterThanOrEqual(at.board!.right);
        expect(Math.abs(at.detail!.top - at.board!.top), "on the same row").toBeLessThanOrEqual(1);
        expect(at.board!.width, "the queue keeps its strips readable").toBeGreaterThanOrEqual(419.5);
        expect(at.detail!.right).toBeLessThanOrEqual(at.winWidth);
        const found = await checkScroll(page);
        expect(found.pageScrolls).toBe(false);
        expect(found.nested).toEqual([]);
        expect(found.emptyEnds).toEqual([]);
        await expect(page.getByRole("button", { name: "Back to the queue" })).toHaveCount(0);
      });

      test("with no card open the empty block sits beside the queue", async ({ page }) => {
        await openA009(page, size.width, size.height);
        await expect(panel(page)).toContainText("No alert is open");
        const at = await where(page);
        expect(at.pageScrolls).toBe(false);
        expect(at.detail!.left).toBeGreaterThanOrEqual(at.board!.right);
        expect(Math.abs(at.detail!.top - at.board!.top)).toBeLessThanOrEqual(1);
        expect(at.detail!.right).toBeLessThanOrEqual(at.winWidth);
        expect(at.detail!.width, "the block has room for its text").toBeGreaterThanOrEqual(300);
      });

      test("the queue and the panel scroll inside, each with the page still", async ({ page }) => {
        await page.setViewportSize({ width: size.width, height: size.height });
        await fresh(page, { front: "14:00:40", events: [{ type: "acknowledged", card: "A-009", at: "14:00:40" }] });
        await page.goto("/?t=14:00:40&open=A-009#/inbox");
        await ready(page);
        await panel(page).getByRole("button", { name: "Close with a reason" }).click();
        await expect(page.getByRole("form", { name: "Close this alert" })).toBeVisible();
        const found = await checkScroll(page);
        expect(found.pageScrolls).toBe(false);
        expect(found.nested).toEqual([]);
        expect(found.emptyEnds).toEqual([]);
        // the buttons of the close form stay in the window, in the bar of the panel
        for (const name of ["Close this alert", "Cancel"]) {
          const box = await panel(page).getByRole("button", { name, exact: true }).boundingBox();
          expect(box!.y + box!.height, `${name} is inside the window`).toBeLessThanOrEqual(size.height);
        }
      });
    });
  }

  for (const size of OVER) {
    test.describe(`${size.name}: the panel takes the stage`, () => {
      test.use({ viewport: { width: size.width, height: size.height } });

      test("opening A-009 hides the queue; the title is in view and has the focus", async ({ page }) => {
        await openA009(page, size.width, size.height);
        await expect(queue(page)).toBeVisible();
        await strip(page, "A-009").locator("button.open").click();
        await expect(title(page)).toHaveText("Unattended object");
        await expect(queue(page)).toHaveCount(0);
        await expect(title(page)).toBeFocused();
        const at = await where(page);
        expect(at.title!.top, "the title is in view").toBeGreaterThanOrEqual(0);
        expect(at.title!.bottom).toBeLessThanOrEqual(at.win);
        expect(at.detail!.left, "the panel has the whole width").toBeLessThanOrEqual(24.5);
        expect(at.detail!.right).toBeGreaterThanOrEqual(at.winWidth - 24.5);
        expect(at.detail!.right).toBeLessThanOrEqual(at.winWidth);
        expect(await title(page).getAttribute("tabindex")).toBe("-1");
        // the first button of the panel goes back, and it comes before the head
        const first = await panel(page).evaluate((el) => {
          const button = el.querySelector("button")!, head = el.querySelector(".dhead")!;
          return { text: button.textContent!.trim(), before: !!(button.compareDocumentPosition(head) & Node.DOCUMENT_POSITION_FOLLOWING) };
        });
        expect(first).toEqual({ text: "Back to the queue", before: true });
      });

      test("Back to the queue shows the queue again with the focus on the strip of the card", async ({ page }) => {
        await openA009(page, size.width, size.height);
        await strip(page, "A-009").locator("button.open").click();
        await expect(queue(page)).toHaveCount(0);
        await back(page).click();
        await expect(queue(page)).toBeVisible();
        await expect(strip(page, "A-009").locator("button.open")).toBeFocused();
        await expect(panel(page)).toContainText("No alert is open");
        await expect(back(page)).toHaveCount(0);
        expect(new URL(page.url()).searchParams.get("open"), "no card is open in the address").toBeNull();
        // the card opens again, and then the keyboard goes back
        await strip(page, "A-009").locator("button.open").click();
        await expect(title(page)).toBeFocused();
        await back(page).focus();
        await page.keyboard.press("Enter");
        await expect(strip(page, "A-009").locator("button.open")).toBeFocused();
      });

      test("a card opened from the middle of a long queue shows its panel at the top of the page", async ({ page }) => {
        await openA009(page, size.width, size.height);
        await strip(page, "A-001").scrollIntoViewIfNeeded();
        await page.evaluate(() => window.scrollTo(0, document.documentElement.scrollHeight));
        await strip(page, "A-001").locator("button.open").click();
        await expect(title(page)).toHaveText(/./);
        await expect(title(page)).toBeFocused();
        const at = await where(page);
        expect(at.title!.top).toBeGreaterThanOrEqual(0);
        expect(at.title!.bottom).toBeLessThanOrEqual(at.win);
        expect(at.detail!.top, "the panel's top is in the window").toBeGreaterThanOrEqual(-1);
        expect(at.detail!.top).toBeLessThan(at.win);
      });

      test("the page scrolls as a whole and the close buttons stay in the form", async ({ page }) => {
        await page.setViewportSize({ width: size.width, height: size.height });
        await fresh(page, { front: "14:00:40", events: [{ type: "acknowledged", card: "A-009", at: "14:00:40" }] });
        await page.goto("/?t=14:00:40&open=A-009#/inbox");
        await ready(page);
        await panel(page).getByRole("button", { name: "Close with a reason" }).click();
        const found = await checkScroll(page);
        expect(found.pageScrolls).toBe(true);
        expect(found.nested).toEqual([]);
        expect(found.emptyEnds).toEqual([]);
        expect(await panel(page).locator(".dbar").count(), "no bar: the buttons stay in the form").toBe(0);
        await expect(page.getByRole("form", { name: "Close this alert" }).getByRole("button", { name: "Close this alert", exact: true })).toBeVisible();
      });
    });
  }

  test("a window too short for a usable stage (under 640 px) lets the page scroll, and opening a card still shows it", async ({ page }) => {
    await page.setViewportSize({ width: 1300, height: 480 });
    await fresh(page, { front: "13:59:55" });
    await page.goto("/?t=13:59:55#/inbox");
    await ready(page);
    await page.waitForSelector("section.board .strip");
    const before = await checkScroll(page);
    expect(before.pageScrolls, "the page scrolls").toBe(true);
    expect(before.nested).toEqual([]);
    await strip(page, "A-009").locator("button.open").click();
    await expect(title(page)).toBeFocused();
    await expect(queue(page)).toHaveCount(0);
    const at = await where(page);
    expect(at.title!.top).toBeGreaterThanOrEqual(0);
    expect(at.title!.bottom).toBeLessThanOrEqual(at.win);
    const found = await checkScroll(page);
    expect(found.nested).toEqual([]);
    expect(found.emptyEnds).toEqual([]);
  });

  test("the queue is drawn beside the panel only while the stage keeps 320 px of height; otherwise the page scrolls and nothing scrolls inside", async ({ page }) => {
    // the frame (header, bands, replay bar) takes a different height at each width and with the replay bar unfolded
    const seen = new Set<string>();
    for (const [width, height, bar] of [[1100, 700, ""], [1100, 640, ""], [1260, 700, ""], [1260, 700, "&bar=open"], [1339, 640, ""], [1339, 560, ""], [1440, 480, ""], [1600, 600, "&bar=open"], [1100, 900, "&bar=open"]] as const) {
      await page.setViewportSize({ width, height });
      await fresh(page, { front: "13:59:55" });
      await page.goto(`/?t=13:59:55&open=A-009${bar}#/inbox`);
      await ready(page);
      await expect(title(page)).toHaveText("Unattended object");
      const at = await where(page);
      const found = await checkScroll(page);
      const label = `${width}x${height}${bar}`;
      expect(found.nested, label).toEqual([]);
      expect(found.emptyEnds, label).toEqual([]);
      if (at.board) {
        seen.add("side");
        expect(at.board.bottom - at.board.top, `${label}: the stage is high enough`).toBeGreaterThanOrEqual(320);
        expect(at.pageScrolls, `${label}: the window does not scroll`).toBe(false);
      } else {
        seen.add("alone");
        expect(at.pageScrolls || at.detail!.bottom <= at.win, `${label}: the card shows alone`).toBe(true);
      }
    }
    expect([...seen].sort(), "both layouts were met").toEqual(["alone", "side"]);
  });

  test("when the frame grows the queue goes and the page scrolls; when it shrinks again the queue returns beside the panel", async ({ page }) => {
    await page.setViewportSize({ width: 1100, height: 640 });
    await fresh(page, { front: "13:59:55" });
    await page.goto("/?t=13:59:55&open=A-009#/inbox");
    await ready(page);
    await expect(queue(page)).toBeVisible();
    const folded = (await where(page)).board!;
    expect(folded.bottom - folded.top).toBeGreaterThanOrEqual(320);
    // the replay bar unfolds (about 60 px more): the stage is then too low for two boxes
    await page.getByRole("button", { name: "Show cameras" }).click();
    await expect(queue(page)).toHaveCount(0);
    await expect(back(page)).toBeVisible();
    await page.setViewportSize({ width: 1100, height: 900 });
    await expect(queue(page)).toBeVisible();
    await expect(back(page)).toHaveCount(0);
  });

  test("a window resized across 1100 px follows: the queue returns beside the panel", async ({ page }) => {
    await openA009(page, 1200, 800);
    await strip(page, "A-009").locator("button.open").click();
    await expect(queue(page)).toBeVisible();
    await page.setViewportSize({ width: 1000, height: 800 });
    await expect(queue(page)).toHaveCount(0);
    await expect(back(page)).toBeVisible();
    await page.setViewportSize({ width: 1200, height: 800 });
    await expect(queue(page)).toBeVisible();
    await expect(back(page)).toHaveCount(0);
  });
});

// The header is one row at 1280 px and wider with the normal content (the run 20261204-121359-r1, the name "Guard on duty").
// Nothing is removed: every control stays and every accessible name starts with its visible text.
test.describe("the header in one row", () => {
  const HEADER_HEIGHT_MAX = 64;   // a 44 px button plus the header's padding (the design measures about 60 px)
  const SIZES = [...LAPTOPS, { width: 1920, height: 1080, name: "1920x1080" }];
  const oneRun = async (page: Page) => {
    await page.route("**/api/settings", async (route) => {
      const response = await route.fetch();
      const body = await response.json();
      body.runs = body.runs.slice(0, 1);
      await route.fulfill({ response, json: body });
    });
  };
  /** The header's height, and the top and bottom of each of its parts: the three blocks of the header, and what is in the right block. */
  const rowOf = (page: Page) => page.locator("header").evaluate((header) => {
    const box = header.getBoundingClientRect();
    const part = (e: Element) => {
      const r = e.getBoundingClientRect();
      return { what: (e.textContent ?? "").trim().slice(0, 24), top: Math.round(r.top - box.top), bottom: Math.round(r.bottom - box.top) };
    };
    const blocks = [...header.children].map(part);
    const right = [...header.querySelectorAll(".right > *")].map(part);
    return { height: box.height, width: box.width, scrollWidth: header.scrollWidth, blocks, right };
  });

  for (const size of SIZES) {
    test.describe(size.name, () => {
      test.use({ viewport: { width: size.width, height: size.height } });

      for (const runs of ["three runs", "one run"]) {
        test(`with ${runs} the header is one row`, async ({ page }) => {
          if (runs === "one run") await oneRun(page);
          await fresh(page, { front: "13:59:55" });
          await page.goto("/?t=13:59:55#/inbox");
          await ready(page);
          const found = await rowOf(page);
          expect(found.height, `the header is ${found.height} px high`).toBeLessThanOrEqual(HEADER_HEIGHT_MAX);
          expect(found.scrollWidth).toBeLessThanOrEqual(found.width + 1);
          // every part sits in the one row: each one starts above the bottom edge of every other one
          for (const group of [found.blocks, found.right]) {
            const lowest = Math.max(...group.map((p) => p.top));
            const highest = Math.min(...group.map((p) => p.bottom));
            expect(lowest, `the parts of the header: ${JSON.stringify(group.map((p) => [p.what, p.top, p.bottom]))}`).toBeLessThan(highest);
          }
        });
      }

      test("every control of the header is there, with an accessible name that starts with its visible text", async ({ page }) => {
        await fresh(page, { front: "13:59:55" });
        await page.goto("/?t=13:59:55#/inbox");
        await ready(page);
        const header = page.locator("header");
        await expect(header.locator("strong.site-name")).toHaveText("Demo site (real clips)");
        // the visible label is short; a screen reader still hears the whole of it
        await expect(header.locator(".live")).toBeVisible();
        // the whole label where it fits (1300 px and wider), the short one below; a screen reader always hears the whole of it
        const shown = (await page.viewportSize())!.width >= 1300 ? "Replay, not live" : "Not live";
        await expect(header.locator(".live [aria-hidden]:visible")).toHaveText(shown);
        await expect(header.locator(".live .sr")).toHaveText("Replay, not live");
        await expect(header.locator(".clock")).toHaveAttribute("aria-label", "Replay time 13:59:55");
        await expect(header.getByRole("link", { name: /^Inbox/ })).toBeVisible();
        await expect(header.getByRole("link", { name: "Shift log" })).toBeVisible();
        await expect(header.getByRole("link", { name: "Site rules" })).toBeVisible();
        await expect(header.getByRole("button", { name: /^Run 20261204-121359-r1\. Recorded run\. Choose another run$/ })).toBeVisible();
        await expect(header.getByRole("button", { name: "On shift Guard on duty. Change the name" })).toBeVisible();
        await expect(header.getByRole("switch", { name: /^Images/ })).toBeVisible();
        await expect(header.getByRole("switch", { name: /^Sound/ })).toBeVisible();
        await expect(header.getByRole("button", { name: "Light" })).toBeVisible();
        await expect(header.getByRole("button", { name: "Dark" })).toBeVisible();
        // the visible text of each button is the start of its accessible name
        const pairs = await header.locator("button, a.fbtn").evaluateAll((els) => els.map((e) => ({
          visible: (e.textContent ?? "").replace(/\s+/g, " ").trim(),
          name: (e.getAttribute("aria-label") ?? e.textContent ?? "").replace(/\s+/g, " ").trim(),
        })));
        expect(pairs.length).toBe(10);   // addition 1, item 6: the Cameras link is the tenth
        for (const p of pairs) expect(p.name.startsWith(p.visible), `"${p.name}" does not start with "${p.visible}"`).toBe(true);
      });
    });
  }

  test("a name of 60 characters may still wrap, and the header stays inside the window", async ({ page }) => {
    await page.setViewportSize({ width: 1280, height: 720 });
    await fresh(page, { front: "13:59:55", name: "Maximiliane Alexandra Bartholomew-Christopherson, night crew" });
    await page.goto("/?t=13:59:55#/inbox");
    await ready(page);
    const found = await rowOf(page);
    expect(found.scrollWidth).toBeLessThanOrEqual(found.width + 1);
    await expect(page.locator("header").getByRole("button", { name: /^On shift Maximiliane/ })).toBeVisible();
  });
});

test.describe("a reason beside every button that is off", () => {
  const SENT = "Guard sent, handled on site";
  const LOOKING = "Rules cannot be changed while you are looking back.";
  const AWAY = "Off while looking back. Return to the front to act.";

  /** What a button is, off or on, and the words its aria-describedby names, with where the button and those words are on screen. */
  const seen = (button: Locator) => button.evaluate((b) => {
    const ids = (b.getAttribute("aria-describedby") ?? "").split(/\s+/).filter(Boolean);
    const lines = ids.map((id) => document.getElementById(id)).filter((e): e is HTMLElement => e !== null);
    const box = (e: Element) => { const r = e.getBoundingClientRect(); return { top: r.top, bottom: r.bottom, left: r.left, right: r.right, width: r.width, height: r.height }; };
    return {
      off: b.getAttribute("aria-disabled") === "true", ids, title: b.getAttribute("title"),
      text: lines.map((l) => (l.textContent ?? "").replace(/\s+/g, " ").trim()).join(" "),
      lines: lines.map(box), button: box(b),
      width: window.innerWidth, height: window.innerHeight,
    };
  });

  /** The button is off, its description holds `text`, and where the line is drawn it stands beside the button (or just under it) and in the window. */
  async function expectReason(button: Locator, text: string | RegExp, how: { drawn?: boolean } = {}) {
    const found = await seen(button);
    expect(found.off, "the button is off").toBe(true);
    expect(found.ids.length, "aria-describedby names a line").toBeGreaterThan(0);
    if (typeof text === "string") expect(found.text).toBe(text); else expect(found.text).toMatch(text);
    if (how.drawn !== false) {
      for (const line of found.lines) {
        expect(line.width, "the line is drawn").toBeGreaterThan(8);
        expect(line.height, "the line is drawn").toBeGreaterThan(8);
        expect(line.top, "the line is beside the button, or just under it").toBeLessThan(found.button.bottom + 30);
        expect(line.bottom).toBeGreaterThan(found.button.top - 16);
        expect(line.left).toBeGreaterThanOrEqual(0);
        expect(line.right).toBeLessThanOrEqual(found.width + 1);
      }
    }
    return found;
  }

  /** The button is on: it has no off mark, no description, and the words are gone from the page. */
  async function expectOn(button: Locator, page: Page, text: string) {
    await expect(button).not.toHaveAttribute("aria-disabled", "true");
    await expect(button).not.toHaveAttribute("aria-describedby", /./);
    await expect(page.getByText(text, { exact: true })).toHaveCount(0);
  }

  const dialog = (page: Page) => page.getByRole("dialog", { name: "Who is on shift?" });
  const nameField = (page: Page) => dialog(page).getByLabel("Name", { exact: true });

  test("Start the shift: 'Type a name first.' while the name is empty", async ({ page }) => {
    await fresh(page, { name: null });
    await page.goto("/#/inbox");
    await ready(page);
    const button = dialog(page).getByRole("button", { name: "Start the shift" });
    await expectReason(button, "Type a name first.");
    await nameField(page).fill("Ada");
    await expectOn(button, page, "Type a name first.");
    await nameField(page).fill("   ");
    await expectReason(button, "Type a name first.");
  });

  test("Change the name: 'Type a name first.' once the field is emptied", async ({ page }) => {
    await fresh(page, { front: "13:59:55" });
    await page.goto("/?t=13:59:55#/inbox");
    await ready(page);
    await page.locator("header").getByRole("button", { name: /^On shift/ }).click();
    const button = dialog(page).getByRole("button", { name: "Change the name" });
    await expectOn(button, page, "Type a name first.");
    await nameField(page).fill("");
    await expectReason(button, "Type a name first.");
    await nameField(page).fill("Ada");
    await expectOn(button, page, "Type a name first.");
  });

  test.describe("Ask the assistant", () => {
    const ask = (page: Page) => page.getByRole("button", { name: "Ask the assistant" });
    const held: Route[] = [];
    test.afterEach(async () => { for (const route of held.splice(0)) await route.abort().catch(() => undefined); });

    test("'Type what is normal on this site first.' while the box is empty", async ({ page }) => {
      await fresh(page, { front: "13:59:55" });
      await page.route("**/api/assistant/turn", (route) => route.abort());    // the net: no model is reached from a test
      await page.goto("/?t=13:59:55#/rules/new/1");
      await ready(page);
      await expectReason(ask(page), "Type what is normal on this site first.");
      await page.getByLabel("What is normal on this site?").fill("People are in the hall on Sunday, that is normal");
      await expectOn(ask(page), page, "Type what is normal on this site first.");
      await page.getByLabel("What is normal on this site?").fill("");
      await expectReason(ask(page), "Type what is normal on this site first.");
    });

    test("while the assistant writes, the line that says so is its reason", async ({ page }) => {
      await fresh(page, { front: "13:59:55" });
      await page.route("**/api/assistant/turn", (route) => { held.push(route); });
      await page.goto("/?t=13:59:55#/rules/new/1");
      await ready(page);
      await page.getByLabel("What is normal on this site?").fill("People are in the hall on Sunday, that is normal");
      await ask(page).click();
      await expectReason(ask(page), /^The assistant is writing a draft\./);
    });

    test("while looking back, the note of the view is its reason", async ({ page }) => {
      await fresh(page, { front: "13:59:55" });
      await page.goto("/?look=13:53:20#/rules/new/1");
      await ready(page);
      await expectReason(ask(page), new RegExp(`^${LOOKING}`), { drawn: false });   // the note stands at the top of the view
    });
  });

  test.describe("Close this alert", () => {
    const sizes = [...LAPTOPS, { name: "1000x700", width: 1000, height: 700 }];
    const closeButton = (page: Page) => panel(page).getByRole("button", { name: "Close this alert", exact: true });
    const OTHER = "Write a note first: the reason is “Other, see the note”.";

    for (const size of sizes) {
      test(`${size.name}: the line is beside the button, in the bar or in the form, and follows what is missing`, async ({ page }) => {
        await page.setViewportSize({ width: size.width, height: size.height });
        await fresh(page, { front: "14:00:40", events: [{ type: "acknowledged", card: "A-009", at: "14:00:40" }] });
        await page.route("**/report-draft", (route) => route.abort());
        await page.goto("/?t=14:00:40&open=A-009#/inbox");
        await ready(page);
        await panel(page).getByRole("button", { name: "Close with a reason" }).click();
        const form = page.getByRole("form", { name: "Close this alert" });
        await form.waitFor();
        const button = closeButton(page);
        await button.scrollIntoViewIfNeeded();

        const found = await expectReason(button, "Choose a reason first.");
        // the window holds both the button and its line; where the panel scrolls inside they are in the bar, else in the form
        expect(found.button.bottom).toBeLessThanOrEqual(found.height);
        expect(found.lines[0].bottom).toBeLessThanOrEqual(found.height);
        const inBar = await button.evaluate((b) => b.closest(".dbar") !== null);
        expect(inBar, "the buttons are in the bar of the panel where the panel scrolls inside").toBe(size.width >= 1100);
        expect(await page.locator(`#${found.ids[0]}`).evaluate((l) => l.closest(".dbar") !== null)).toBe(inBar);

        await form.getByLabel("Reason", { exact: true }).selectOption("Other, see the note");
        await expectReason(button, OTHER);
        await form.getByLabel(/^Note/).fill("A cleaner's bag.");
        await expectOn(button, page, OTHER);
        await form.getByLabel(/^Note/).fill("");
        await expectReason(button, OTHER);
        await form.getByLabel("Reason", { exact: true }).selectOption(SENT);
        await expectOn(button, page, OTHER);
        await expect(page.getByText("Choose a reason first.", { exact: true })).toHaveCount(0);
        await form.getByLabel("Reason", { exact: true }).selectOption("");
        await expectReason(button, "Choose a reason first.");
      });
    }
  });

  test("Treat as an alert: 'Write why it is not right first.' while the box is empty", async ({ page }) => {
    await fresh(page, { front: "13:59:55" });
    await page.goto("/?t=13:59:55&open=A-001#/inbox");
    await ready(page);
    await panel(page).getByRole("button", { name: "Not right, treat as an alert" }).click();
    const button = page.getByRole("form", { name: "Not right" }).getByRole("button", { name: "Treat as an alert" });
    await expectReason(button, "Write why it is not right first.");
    await page.getByLabel("Why is it not right?").fill("The badge was not used.");
    await expectOn(button, page, "Write why it is not right first.");
    await page.getByLabel("Why is it not right?").fill("  ");
    await expectReason(button, "Write why it is not right first.");
  });

  test("Switch on R-004: 'Tick the box first.' until the box is ticked", async ({ page }) => {
    await visit(page, states.find((s) => s.name === "new-rule-4")!, "light");
    const button = page.getByRole("button", { name: "Switch on R-004" });
    await page.getByRole("checkbox", { name: /^I have looked at/ }).waitFor();   // the test has answered: the box is there
    await expectReason(button, "Tick the box first.");
    await page.getByRole("checkbox", { name: /^I have looked at/ }).check();
    await expectOn(button, page, "Tick the box first.");
    await page.getByRole("checkbox", { name: /^I have looked at/ }).uncheck();
    await expectReason(button, "Tick the box first.");
    // "Reset session and replay" is ready once the rule is on, and the line under it says so
    await expectReason(page.getByRole("button", { name: "Reset session and replay" }), /^Ready once the rule is on\./, { drawn: false });
  });

  test("Go to Switch on: while the test runs, the line that says so is its reason", async ({ page }) => {
    await visit(page, states.find((s) => s.name === "new-rule-3-running")!, "light");
    await expectReason(page.getByRole("button", { name: "Go to Switch on" }), /^Testing R-004 on 11 recorded alerts\./);
  });

  test("Test on the recorded alerts: 'The rule is not allowed. See why above.' for a refused draft", async ({ page }) => {
    await visit(page, states.find((s) => s.name === "new-rule-2-refused")!, "light");
    const button = page.getByRole("button", { name: "Test on the recorded alerts" });
    await expectReason(button, "The rule is not allowed. See why above.");
    const warn = await page.getByRole("alert").filter({ hasText: "This rule is not allowed." }).evaluate((e) => e.getBoundingClientRect().bottom);
    expect(warn, "the refusal is above the button").toBeLessThanOrEqual((await seen(button)).button.top);
    await visit(page, states.find((s) => s.name === "new-rule-2")!, "light");
    await expectOn(page.getByRole("button", { name: "Test on the recorded alerts" }), page, "The rule is not allowed. See why above.");
  });

  test.describe("the replay bar", () => {
    const named = (page: Page, name: string) => page.locator("footer").getByRole("button", { name, exact: true });
    async function expectSpoken(button: Locator, text: string) {
      const found = await seen(button);
      expect(found.off).toBe(true);
      expect(found.text).toBe(text);
      expect(found.title).toBe(text);
      expect(found.lines[0].width, "the description is for a screen reader only: no room for a drawn line").toBeLessThanOrEqual(1);
    }
    async function expectQuiet(button: Locator) {
      await expect(button).not.toHaveAttribute("aria-disabled", "true");
      await expect(button).not.toHaveAttribute("aria-describedby", /./);
      await expect(button).not.toHaveAttribute("title", /./);
    }
    for (const [what, quiet, end] of [["the folded bar", "inbox-quiet", "inbox-at-end"], ["the unfolded bar", "quiet-lanes", "inbox-at-end-lanes"]]) {
      test(`${what}: 'No earlier alert.' and 'No alert ahead.' are the description and the title`, async ({ page }) => {
        await visit(page, states.find((s) => s.name === quiet)!, "light");
        await expectSpoken(named(page, "Go to the previous alert"), "No earlier alert.");
        await expectQuiet(named(page, "Go to the next alert"));
        await visit(page, states.find((s) => s.name === end)!, "light");
        await expectSpoken(named(page, "Go to the next alert"), "No alert ahead.");
        await expectQuiet(named(page, "Go to the previous alert"));
      });
    }
  });

  test("the header's name button, while looking back, says why in its description and title", async ({ page }) => {
    await fresh(page, { front: "13:59:55" });
    await page.goto("/?look=13:53:20#/inbox");
    await ready(page);
    const button = page.locator("header").getByRole("button", { name: /^On shift/ });
    const found = await seen(button);
    expect(found.off).toBe(true);
    expect(found.text).toBe(AWAY);
    expect(found.title).toBe(AWAY);
    await expect(button).toHaveAccessibleName("On shift Guard on duty. Change the name");
  });

  for (const name of ["rules-looking-back", "rule-open-looking-back", "rule-edit-looking-back"]) {
    test(`${name}: every button that is off points at the note of the view`, async ({ page }) => {
      await visit(page, states.find((s) => s.name === name)!, "light");
      const off = page.locator('main button[aria-disabled="true"]');
      await expect(off.first()).toBeVisible();
      for (const button of await off.all()) {
        const found = await seen(button);
        expect(found.text, await button.textContent() ?? "").toMatch(new RegExp(`^${LOOKING}`));
      }
      await expect(page.getByText(LOOKING)).toBeVisible();
    });
  }

  test("the buttons of the panel: the line of the view is their reason", async ({ page }) => {
    await visit(page, states.find((s) => s.name === "looking-back")!, "light");
    const off = panel(page).locator('button[aria-disabled="true"]');
    expect(await off.count()).toBeGreaterThan(0);
    for (const button of await off.all()) expect((await seen(button)).text).toBe(AWAY);
    // a card that is closed: the buttons that were not used are off, and the line under the steps says the card is closed
    for (const name of ["alert-closed", "alert-closed-confirmed"]) {
      await visit(page, states.find((s) => s.name === name)!, "light");
      const dead = panel(page).locator('.part button[aria-disabled="true"]');
      expect(await dead.count(), name).toBeGreaterThan(0);
      for (const button of await dead.all()) expect((await seen(button)).text).toBe("This alert is closed.");
    }
    await visit(page, states.find((s) => s.name === "alert-being-checked")!, "light");
    const wait = panel(page).getByRole("button", { name: /^Close with a reason/ });
    expect((await seen(wait)).text).toBe("Close is off until the agent's result is in.");
  });

  test("Draft the report: while the model writes, its line is the reason", async ({ page }) => {
    await visit(page, states.find((s) => s.name === "report-draft-running")!, "light");
    await expectReason(page.getByRole("button", { name: "Draft the report" }), /^The model is writing the report text\./);
  });

  test("Next alert of a closed card: 'No other alert is waiting.' with every card closed", async ({ page }) => {
    await visit(page, states.find((s) => s.name === "alert-closed-none-left")!, "light");
    await expectReason(panel(page).getByRole("button", { name: "Next alert", exact: true }), "No other alert is waiting.");
  });
});

// The head of the Shift log (title, sentence, filters) and its table share one right edge: both stop at the table's
// maximum width, 1360 px, and below that both take the full width.
test.describe("the Shift log's right edge", () => {
  const SIZES = ["1260x700", "1280x720", "1440x900", "1512x982", "1920x1080", "2560x1080"].map(parseSize);
  for (const size of SIZES) {
    test.describe(size.name, () => {
      test.use({ viewport: { width: size.width, height: size.height } });
      test("the last filter chip and the table end at the same place", async ({ page }) => {
        await fresh(page, { front: "13:51:30" });
        await page.goto("/?t=13:51:30#/log");
        await ready(page);
        const edges = await page.evaluate(() => {
          const chips = document.querySelectorAll('[aria-label="Show"] button');
          const last = chips[chips.length - 1].getBoundingClientRect();
          const table = document.querySelector("ol.logt")!.getBoundingClientRect();
          const head = document.querySelector(".vhead")!.getBoundingClientRect();
          return { chip: last.right, table: table.right, head: head.right, tableWidth: table.width, headWidth: head.width };
        });
        expect(Math.abs(edges.chip - edges.table), JSON.stringify(edges)).toBeLessThanOrEqual(1);
        expect(Math.abs(edges.head - edges.table), JSON.stringify(edges)).toBeLessThanOrEqual(1);
        expect(edges.headWidth).toBeLessThanOrEqual(1360.5);
      });

      test("the Site rules views keep their full-width head: only the Shift log is held to its table", async ({ page }) => {
        await fresh(page, { front: "13:51:30" });
        await page.goto("/?t=13:51:30#/rules");
        await ready(page);
        const edges = await page.evaluate(() => {
          const main = document.querySelector("main")!;
          const pad = parseFloat(getComputedStyle(main).paddingRight);
          return { head: document.querySelector(".vhead")!.getBoundingClientRect().right, end: main.getBoundingClientRect().right - pad };
        });
        expect(Math.abs(edges.head - edges.end), JSON.stringify(edges)).toBeLessThanOrEqual(1);
      });
    });
  }
});

// ---- the open alert does not jump ----------------------------------------------------------------------------
// A strip added, moved or removed, or a band that appears or goes, does not move the open alert on screen; the focus follows
// the guard's answer; and the keys A, C and N do nothing while an answer form is open.
test.describe("the open alert does not jump", () => {
  const SENT = "Guard sent, handled on site";
  const NOTE = "A cleaner stood by the bag.";
  const SIZES = ["1260x700", "1440x900"].map(parseSize);
  const form = (page: Page) => page.getByRole("form", { name: "Close this alert" });
  const notRightForm = (page: Page) => page.getByRole("form", { name: "Not right" });
  const closeButton = (page: Page) => panel(page).getByRole("button", { name: "Close this alert", exact: true });
  const closedLine = (page: Page) => panel(page).getByRole("status").filter({ hasText: /^Closed by/ });
  const highBand = (page: Page) => page.locator(".band.high");
  const replayButton = (page: Page, name: "Play the replay" | "Pause the replay") => page.locator("footer").getByRole("button", { name });
  /** A click that leaves the focus where it is (a script's click, not a pointer's). */
  const press = (locator: Locator) => locator.evaluate((el: HTMLElement) => el.click());
  /** Where an element is on screen, and how the window, the panel and the queue are scrolled. */
  const where = (locator: Locator) => locator.evaluate((el) => ({
    top: el.getBoundingClientRect().top,
    page: window.scrollY,
    panel: document.querySelector("article.detail .dbody")?.scrollTop ?? null,
    side: document.querySelector(".gs")?.classList.contains("side") ?? null,
    bands: Array.from(document.querySelectorAll(".band")).map((b) => `${b.className} ${Math.round(b.getBoundingClientRect().height)}`),
    header: document.querySelector("header")?.getBoundingClientRect().height ?? null,
    hold: document.querySelector(".gs > .hold")?.getBoundingClientRect().height ?? null,
  }));

  test.beforeEach(async ({ page }) => {
    await page.route("**/report-draft", (route) => route.abort());     // the net: no model is reached from a test
  });

  for (const size of SIZES) {
    test.describe(size.name, () => {
      test.use({ viewport: { width: size.width, height: size.height } });

      test("a new alert that arrives while the guard types the note moves nothing and keeps the text and the focus", async ({ page }) => {
        // A-009 acknowledged at 13:59:50: no band yet. A-010 becomes a new high alert at 13:59:53: the band appears and a strip is added.
        await fresh(page, { front: "13:59:50", events: [{ type: "acknowledged", card: "A-009", at: "13:59:50" }] });
        await page.goto("/?t=13:59:50&open=A-009#/inbox");
        await ready(page);
        await page.waitForSelector("section.board .strip");
        await expect(highBand(page)).toHaveCount(0);
        const strips = await page.locator("section.board .strip").count();
        await panel(page).getByRole("button", { name: "Close with a reason" }).click();
        const note = form(page).getByLabel("Note");
        await note.click();
        await page.keyboard.type(NOTE);
        const before = await where(note);
        await press(replayButton(page, "Play the replay"));
        await expect(highBand(page)).toBeVisible({ timeout: 8000 });
        await press(replayButton(page, "Pause the replay"));
        await expect(page.locator("section.board .strip")).toHaveCount(strips + 1);
        await expect(highBand(page).locator(".msg")).toContainText("Person on the floor");
        const after = await where(note);
        expect(Math.abs(after.top - before.top), JSON.stringify({ before, after })).toBeLessThanOrEqual(1);
        await expect(note).toHaveValue(NOTE);
        await expect(note).toBeFocused();
      });

      test("Acknowledge keeps the panel's title in place and gives the focus to Close with a reason; Close gives it to the Closed by line", async ({ page }) => {
        await fresh(page, { front: "13:59:55" });
        await page.goto("/?t=13:59:55&open=A-009#/inbox");
        await ready(page);
        await page.waitForSelector("section.board .strip");
        const title = panel(page).locator("h2.atitle");
        const before = await where(title);
        await panel(page).getByRole("button", { name: "Acknowledge" }).click();
        await expect(page.locator('ol[aria-label="Acknowledged, not closed"] .cid')).toHaveText("A-009");
        const after = await where(title);
        expect(Math.abs(after.top - before.top), JSON.stringify({ before, after })).toBeLessThanOrEqual(1);
        await expect(panel(page).getByRole("button", { name: "Close with a reason" })).toBeFocused();

        await page.keyboard.press("Enter");
        await form(page).getByLabel("Reason", { exact: true }).selectOption(SENT);
        await closeButton(page).click();
        await expect(closedLine(page)).toHaveText(`Closed by ${NAME} at 13:59:55: ${SENT}.`);
        await expect(closedLine(page)).toBeFocused();
      });

      test("the key A gives the focus to Close with a reason too", async ({ page }) => {
        await fresh(page, { front: "13:59:55" });
        await page.goto("/?t=13:59:55&open=A-009#/inbox");
        await ready(page);
        await page.waitForSelector("section.board .strip");
        const title = panel(page).locator("h2.atitle");
        const before = await where(title);
        await page.evaluate(() => (document.activeElement as HTMLElement | null)?.blur());
        await page.keyboard.press("a");
        await expect(page.locator('ol[aria-label="Acknowledged, not closed"] .cid')).toHaveText("A-009");
        await expect(panel(page).getByRole("button", { name: "Close with a reason" })).toBeFocused();
        const after = await where(title);
        expect(Math.abs(after.top - before.top), JSON.stringify({ before, after })).toBeLessThanOrEqual(1);
      });

      test("Hide this notice holds the space of the band while the card stays open; another card gives it back", async ({ page }) => {
        await fresh(page, { front: "13:59:55" });
        await page.goto("/?t=13:59:55&open=A-009#/inbox");
        await ready(page);
        await page.waitForSelector("section.board .strip");
        const title = panel(page).locator("h2.atitle");
        const queueHead = page.locator("section.board .bhead h2");
        const before = { title: await where(title), queue: await where(queueHead) };
        await highBand(page).getByRole("button", { name: "Hide this notice" }).click();
        await expect(highBand(page)).toHaveCount(0);
        const after = { title: await where(title), queue: await where(queueHead) };
        expect(Math.abs(after.title.top - before.title.top), JSON.stringify({ before, after })).toBeLessThanOrEqual(1);
        expect(Math.abs(after.queue.top - before.queue.top), "the queue stays too").toBeLessThanOrEqual(1);
        expect(after.title.hold).toBeGreaterThan(40);
        await strip(page, "A-008").locator("button.open").click();
        await expect(title).toHaveText("Person on the floor");
        expect((await where(title)).hold, "the held space is given back").toBe(0);
      });

      test("A, C and N do nothing while the close form or the Not right form is open, wherever the focus is", async ({ page }) => {
        // A-009 not acknowledged: the close form can be opened before Acknowledge, so the key A would still act
        await fresh(page, { front: "13:59:55" });
        await page.goto("/?t=13:59:55&open=A-009#/inbox");
        await ready(page);
        await page.waitForSelector("section.board .strip");
        await panel(page).getByRole("button", { name: "Close with a reason" }).click();
        const radio = form(page).getByRole("radio", { name: /A real incident/ });
        await expect(radio).toBeFocused();
        const nothingChanged = async () => {
          await page.waitForTimeout(400);
          expect(await lines(page, "acknowledged")).toEqual([]);
          expect(await lines(page, "closed")).toEqual([]);
          await expect(form(page)).toBeVisible();
          await expect(radio).toBeChecked();
          await expect(page.locator('ol[aria-label="Acknowledged, not closed"]')).toHaveCount(0);
        };
        for (const key of ["a", "c", "n"]) await page.keyboard.press(key);
        await nothingChanged();
        await expect(radio).toBeFocused();
        // on a button of the form, and on nothing at all
        await panel(page).getByRole("button", { name: "Cancel" }).focus();
        for (const key of ["a", "c", "n"]) await page.keyboard.press(key);
        await nothingChanged();
        await page.evaluate(() => (document.activeElement as HTMLElement | null)?.blur());
        for (const key of ["a", "c", "n"]) await page.keyboard.press(key);
        await nothingChanged();

        // the Not right form of A-001, the focus on nothing: C would confirm and close
        await page.goto("/?t=13:59:55&open=A-001#/inbox");
        await ready(page);
        await panel(page).getByRole("button", { name: "Not right, treat as an alert" }).click();
        await expect(notRightForm(page)).toBeVisible();
        await page.evaluate(() => (document.activeElement as HTMLElement | null)?.blur());
        for (const key of ["a", "c", "n"]) await page.keyboard.press(key);
        await page.waitForTimeout(400);
        expect(await lines(page, "closed")).toEqual([]);
        expect(await lines(page, "reopened")).toEqual([]);
        await expect(notRightForm(page)).toBeVisible();
      });
    });
  }

  // below 1100 px an open card takes the stage alone and the page scrolls as a whole: the window is scrolled instead
  test.describe("1099x700, where the page scrolls as a whole", () => {
    test.use({ viewport: { width: 1099, height: 700 } });

    test("a new alert that arrives while the guard types the note moves nothing", async ({ page }) => {
      await fresh(page, { front: "13:59:50", events: [{ type: "acknowledged", card: "A-009", at: "13:59:50" }] });
      await page.goto("/?t=13:59:50&open=A-009#/inbox");
      await ready(page);
      await expect(panel(page).locator("h2.atitle")).toHaveText("Unattended object");
      await expect(page.locator(".gs")).not.toHaveClass(/\bside\b/);
      await expect(highBand(page)).toHaveCount(0);
      await panel(page).getByRole("button", { name: "Close with a reason" }).click();
      const note = form(page).getByLabel("Note");
      await note.click();
      await page.keyboard.type(NOTE);
      const before = await where(note);
      expect(before.page, "the page is scrolled down to the note").toBeGreaterThan(0);
      await press(replayButton(page, "Play the replay"));
      await expect(highBand(page)).toBeVisible({ timeout: 8000 });
      await press(replayButton(page, "Pause the replay"));
      const after = await where(note);
      expect(Math.abs(after.top - before.top), JSON.stringify({ before, after })).toBeLessThanOrEqual(1);
      await expect(note).toHaveValue(NOTE);
      await expect(note).toBeFocused();
    });

    test("Acknowledge keeps the panel's title in place and gives the focus to Close with a reason", async ({ page }) => {
      await fresh(page, { front: "13:59:55" });
      await page.goto("/?t=13:59:55&open=A-009#/inbox");
      await ready(page);
      await expect(highBand(page)).toBeVisible();
      const title = panel(page).locator("h2.atitle");
      await expect(title).toHaveText("Unattended object");
      const before = await where(title);
      await panel(page).getByRole("button", { name: "Acknowledge" }).click();
      await expect(panel(page).locator(".pills .pill")).toHaveText(`Acknowledged by ${NAME} at 13:59:55`);
      await expect(highBand(page)).toHaveCount(0);
      const after = await where(title);
      expect(Math.abs(after.top - before.top), JSON.stringify({ before, after })).toBeLessThanOrEqual(1);
      await expect(panel(page).getByRole("button", { name: "Close with a reason" })).toBeFocused();
    });
  });
});

// ---- the end of the recording ---------------------------------------------------------------------------

// The replay bar says "End of the recording" once the front has reached the end of the run and the guard is not looking back,
// and offers "Replay from the start", which asks through the Reset session dialog. The line is also Play's reason.
for (const size of [...LAPTOPS, parseSize("1920x1080")]) {
  for (const bar of ["folded", "open"] as const) {
    test.describe(`the end of the recording, ${bar} bar, ${size.name}`, () => {
      test.use({ viewport: { width: size.width, height: size.height } });

      const footer = (page: Page) => page.locator("footer");
      const line = (page: Page) => footer(page).getByText("End of the recording", { exact: true });
      const again = (page: Page) => footer(page).getByRole("button", { name: "Replay from the start" });
      const dialog = (page: Page) => page.getByRole("alertdialog", { name: "Reset this session?" });
      const barQuery = bar === "open" ? "&bar=open" : "";
      /** The run's end and a second before it, as the clock shows them, read from the model. */
      async function ends(page: Page) {
        const { model } = await session(page);
        const at = (s: number) => new Date(Date.parse(model.run.start + "Z") + s * 1000).toISOString().slice(11, 19);
        return { end: at(model.run.duration_s), before: at(model.run.duration_s - 1), start: at(0) };
      }
      async function atEnd(page: Page, query = "") {
        const { end } = await ends(page);
        await fresh(page, { front: end });
        await page.goto(`/?${query}${barQuery}#/inbox`);
        await ready(page);
        await expect(clock(page)).toHaveText(end);
        // Measure only once the fonts are in: until then the header is two rows (112 px), and with the bar grown at the end
        // and the new-alert band the stage is under its 320 px floor at 1280x720, so for that moment the page scrolls as a whole.
        await page.evaluate(() => document.fonts.ready);
        await page.waitForFunction(() => document.fonts.status === "loaded");
      }

      test("with the front at the end the bar says End of the recording, and Play is off with that line as its reason", async ({ page }) => {
        await atEnd(page);
        await expect(line(page)).toBeVisible();
        const play = footer(page).getByRole("button", { name: "Play the replay" });
        await expect(play).toHaveAttribute("aria-disabled", "true");
        const id = await play.getAttribute("aria-describedby");
        expect(id).toBeTruthy();
        await expect(page.locator(`[id="${id}"]`)).toHaveText("End of the recording");
        await expect(page.locator(`[id="${id}"]`)).toBeVisible();
        await expect(again(page)).toBeVisible();
        // the line and the button are inside the bar, and the bar still lies inside the window
        const box = (await footer(page).boundingBox())!;
        for (const part of [line(page), again(page)]) {
          const b = (await part.boundingBox())!;
          expect(b.x).toBeGreaterThanOrEqual(box.x - 0.5);
          expect(b.x + b.width).toBeLessThanOrEqual(box.x + box.width + 0.5);
          expect(b.y).toBeGreaterThanOrEqual(box.y - 0.5);
          expect(b.y + b.height).toBeLessThanOrEqual(box.y + box.height + 0.5);
        }
        expect(box.x + box.width).toBeLessThanOrEqual(size.width + 0.5);
      });

      test("line and button are on one row, and the one-line bar is no taller than a second before the end", async ({ page }) => {
        await atEnd(page);
        await expect(line(page)).toBeVisible();
        const now = (await footer(page).boundingBox())!;
        // the line and the button are on one row
        const [a, b] = [(await line(page).boundingBox())!, (await again(page).boundingBox())!];
        expect(Math.abs(a.y + a.height / 2 - (b.y + b.height / 2)), JSON.stringify({ a, b })).toBeLessThan(a.height);
        // a second before the end, on a page that is left first, so it does not report its front over the new session
        await page.goto("about:blank");
        const { before } = await ends(page);
        await fresh(page, { front: before });
        await page.goto(`/?${barQuery.slice(1)}#/inbox`);
        await ready(page);
        await expect(clock(page)).toHaveText(before);
        const was = (await footer(page).boundingBox())!;
        // the unfolded bar is a column of rows that grows by the one row of the line; the one-line bar must not wrap
        if (bar === "folded") expect(now.height, `bar ${was.height} px before the end, ${now.height} px at the end`).toBeLessThanOrEqual(was.height + 1);
      });

      test("Replay from the start opens the Reset session dialog; Cancel leaves everything as it was", async ({ page }) => {
        await atEnd(page);
        const { end } = await ends(page);
        const written = (await session(page)).events.length;
        await again(page).click();
        await expect(dialog(page)).toBeVisible();
        await expect(dialog(page).getByRole("button")).toHaveText(["Reset session", "Cancel"]);
        await dialog(page).getByRole("button", { name: "Cancel" }).click();
        await expect(dialog(page)).toHaveCount(0);
        await expect(again(page)).toBeFocused();
        await expect(clock(page)).toHaveText(end);
        await expect(line(page)).toBeVisible();
        expect((await session(page)).events.length).toBe(written);
      });

      test("confirming starts a new session at the start, playing", async ({ page }) => {
        await atEnd(page);
        await again(page).click();
        await dialog(page).getByRole("button", { name: "Reset session" }).click();
        await expect(dialog(page)).toHaveCount(0);
        await expect(clock(page)).toHaveText(/^13:50:0\d$/);
        await expect(footer(page).getByRole("button", { name: "Pause the replay" })).toBeVisible();
        await expect(line(page)).toHaveCount(0);
        await expect(again(page)).toHaveCount(0);
        const now = await session(page);
        expect(now.events.map((e: any) => e.type)).toEqual(["session_start"]);
      });

      test("one second before the end there is no line, and Play is on", async ({ page }) => {
        const { before } = await ends(page);
        await fresh(page, { front: before });
        await page.goto(`/?${barQuery.slice(1)}#/inbox`);
        await ready(page);
        await expect(clock(page)).toHaveText(before);
        await expect(footer(page).getByRole("button", { name: "Play the replay" })).not.toHaveAttribute("aria-disabled", "true");
        await expect(line(page)).toHaveCount(0);
        await expect(again(page)).toHaveCount(0);
      });

      test("while looking back from the end there is no line; returning to the front brings it back", async ({ page }) => {
        const { end } = await ends(page);
        await fresh(page, { front: end });
        await page.goto(`/?look=13:53:20${barQuery}#/inbox`);
        await ready(page);
        await expect(page.locator(".band.look")).toBeVisible();
        await expect(line(page)).toHaveCount(0);
        await expect(again(page)).toHaveCount(0);
        await footer(page).getByRole("button", { name: "Return to the front" }).click();
        await expect(line(page)).toBeVisible();
      });
    });
  }
}
