import { expect, test, type Page } from "@playwright/test";
import { ready, states, visit } from "./states";

const FIRST_BAY = 'section.board ol.list:not([aria-label="Acknowledged, not closed"])';

async function go(page: Page, path: string) {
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
