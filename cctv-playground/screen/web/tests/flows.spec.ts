import { expect, test, type Page } from "@playwright/test";
import { fresh } from "./session";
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
    await go(page, "/?t=13:59:55&open=A-009#/inbox");
    const img = panel(page).locator(".figs img");
    await expect(img).toHaveAttribute("alt", "CAM-05 at 13:58:50, the place the camera flagged");
    await expect(img).toHaveAttribute("src", /^\/api\/media\/CAM-05\?run=20261204-121359-r1&card=A-009&kind=still$/);
    await expect.poll(() => img.evaluate((el: HTMLImageElement) => el.naturalWidth)).toBeGreaterThan(0);
    const video = panel(page).locator(".figs video");
    await expect(video).toHaveAttribute("aria-label", "CAM-05, 13:58:45 to 13:59:15");
    await expect(video).toHaveAttribute("src", /kind=clip$/);
    await expect(video).toHaveAttribute("controls", "");
    await expect(video).toHaveAttribute("preload", "none");
    await expect(panel(page).locator(".figs .ph")).toHaveCount(0);
    expect(asked.every((url) => !url.includes("/Users/") && !url.includes("images=off"))).toBe(true);

    await page.unroute("**/api/media/**");
    await page.route("**/api/media/**", (route) => route.fulfill({ status: 404, json: { reason: "missing" } }));
    await page.reload();
    await ready(page);
    await expect(panel(page).locator(".figs .ph").first()).toHaveText(MISSING);
  });

  test("the headings and the open strip", async ({ page }) => {
    await go(page, "/?t=13:59:55&open=A-009#/inbox");
    await expect(page.locator("h1")).toHaveCount(1);
    const p = panel(page);
    await expect(p.locator("h2")).toHaveCount(1);
    await expect(p.locator("h2")).toHaveText("Unattended object");
    await expect(p.locator("h3")).toHaveText(["Your part", "What was checked", "Nearby", "Log of this alert"]);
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
  const closeButton = (page: Page) => form(page).getByRole("button", { name: "Close this alert" });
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
    await expect(report(page)).toContainText("Incident report A-009: Unattended object. The facts below come from the run files. No model wrote any of it.");
    const fields = report(page).locator("dl.kv").first();
    await expect(fields.locator("dt")).toHaveText(["Incident id", "Site", "Camera and zone", "Event type", "First seen (site time)", "Priority", "Agent verdict", "Decision"]);
    await expect(fields.locator("dd")).toHaveText(["CAM-05-hint-0053", "Demo site (real clips)", "CAM-05, Waiting area", "Unattended object", "13:58:50", "Medium", "Sent to the guard", "Set when you close"]);
    await expect(report(page).locator("dl.kv.times dt")).toHaveText(["13:58:50", "13:59:30", "13:59:42"]);
    await expect(report(page).locator("dl.kv.times dd")).toHaveText(["Camera first saw it.", "Sent to the agent.", "Shown to the guard."]);
    await expect(report(page)).toContainText("Second look at the clip, 13:58:45 to 13:59:15.");
    await expect(report(page)).toContainText("Set when you close: the logged action, or none.");
    await expect(report(page).locator(".slot")).toHaveText(["Empty. The report can go out with the facts alone.", "Filled in after a draft: every time and camera in the text is compared with the facts."]);
    await expect(report(page)).toContainText(`Reviewed by: ${NAME}. Draft: needs sign-off by the reviewer.`);
    await expect(report(page)).toContainText("Calls a model through the local server, about 1 cent. A checker then compares the text with the facts.");
    // an acknowledge changes the timeline, and a close the decision and the action
    await form(page).getByLabel("Reason", { exact: true }).selectOption(SENT);
    await closeButton(page).click();
    await expect(report(page).locator("dl.kv").first().locator("dd").last()).toHaveText(`A real incident, closed by ${NAME}`);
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
    await report(page).getByRole("button", { name: "Draft the report" }).click();
    await expect(report(page).locator(".slot").first()).toHaveText(DRAFT.summary);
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
    await expect(form(page).getByRole("alert")).toHaveText("A-009 is already closed.");
    await expect(form(page)).toBeVisible();
    await expect(strip(page, "A-009")).toHaveCount(1);
    expect(await closedLines(page)).toEqual([]);
  });

  test("Cancel closes the form and gives the focus back to the button", async ({ page }) => {
    await a009(page);
    await panel(page).getByRole("button", { name: "Close with a reason" }).click();
    await form(page).getByRole("button", { name: "Cancel" }).click();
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
    await expect(band(page).locator(".msg strong")).toHaveText(/^New high alert, \d+ s ago\.$/, { timeout: 15_000 });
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
