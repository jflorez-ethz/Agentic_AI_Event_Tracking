// Every view loads with no error in the browser's console: no request that fails, no missing file.
// The browser asks for an icon by itself on every page load, so a missing icon shows here too.
import { expect, test } from "@playwright/test";
import { fresh } from "./session";
import { ready } from "./states";

const VIEWS = [
  "/#/inbox",
  "/?t=13:59:55&open=A-009#/inbox",
  "/#/log",
  "/#/rules",
  "/#/rules/wishes",
  "/#/rules/new/1",
  "/?run=20261204-141838#/inbox",
];

for (const path of VIEWS) {
  test(`no console error: ${path}`, async ({ page }) => {
    const errors: string[] = [];
    page.on("console", (m) => { if (m.type() === "error") errors.push(`${m.text()} (${m.location()?.url ?? ""})`); });
    page.on("pageerror", (e) => errors.push(`page error: ${e.message}`));
    await fresh(page, { run: path.includes("run=") ? "20261204-141838" : undefined, front: path.includes("run=") ? "12:01:00" : "13:59:55" });
    await page.goto(path);
    await ready(page);
    await page.waitForTimeout(800);   // the icon is asked for after the page has loaded
    expect(errors).toEqual([]);
  });
}

test("the page names its icon, and the icon is served", async ({ page }) => {
  await page.goto("/#/inbox");
  const href = await page.locator('link[rel="icon"]').getAttribute("href");
  expect(href).toBeTruthy();
  const answer = await page.request.get(new URL(href!, page.url()).toString());
  expect(answer.status()).toBe(200);
  expect(answer.headers()["content-type"]).toContain("image/svg+xml");
});
