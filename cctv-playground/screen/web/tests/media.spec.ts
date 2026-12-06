/**
 * Addition 1, items 1 to 4: the pictures on a card. No dataset footage: the server's sample has none, so the tests
 * stand in for the session's media facts and answer the media route themselves, with a tiny clip made by ffmpeg
 * under .test-data (never committed) or with bytes that are no picture at all.
 */
import { expect, test, type Page } from "@playwright/test";
import { mediaFacts } from "./footage";
import { fresh } from "./session";
import { ready } from "./states";

const MISSING = "No image. The video file of this camera is not on this machine. Everything else on the card is from the run files.";
const UNPLAYABLE = "No image. The file is on this machine, but it is outside the project folder or in a format a browser cannot play. Everything else on the card is from the run files.";

const panel = (page: Page) => page.locator("article.detail");

async function go(page: Page, path: string) {
  await fresh(page, { run: new URL(path, "http://x").searchParams.get("run") ?? undefined });
  await page.goto(path);
  await ready(page);
  await page.waitForSelector("section.board");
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
