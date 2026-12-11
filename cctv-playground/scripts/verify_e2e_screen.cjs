const assert = require("node:assert/strict");
const { createHash } = require("node:crypto");
const { readFile } = require("node:fs/promises");
const { createRequire } = require("node:module");
const path = require("node:path");

const fromWeb = createRequire(path.join(process.cwd(), "package.json"));
const { chromium } = fromWeb("playwright");
const { expect } = fromWeb("@playwright/test");
const [url, checksFile] = process.argv.slice(2);
const tester = "E2E tester";

function digest(bytes) {
  return createHash("sha256").update(bytes).digest("hex");
}

async function verify() {
  const { cameras, case: cardCase } = JSON.parse(await readFile(checksFile, "utf8"));
  const address = new URL(url);
  const run = address.searchParams.get("run");
  const sessionUrl = new URL(`/api/session?run=${encodeURIComponent(run)}`, address);
  const browser = await chromium.launch({ channel: "chromium" });
  try {
    const page = await browser.newPage({ viewport: { width: 1440, height: 900 } });
    page.setDefaultTimeout(12000);
    await page.goto(url);
    const dialog = page.getByRole("dialog", { name: "Who is on shift?" });
    await dialog.getByLabel("Name").fill(tester);
    await dialog.getByRole("button", { name: "Start the shift" }).click();
    await expect(dialog).toBeHidden();
    const session = await page.request.get(sessionUrl.href);
    assert(session.ok());
    const { model } = await session.json();
    assert.equal(model.run.id, run);
    assert.deepEqual(model.cameras.map(camera => camera.id).sort(), cameras.sort());
    if (!cardCase) {
      assert.deepEqual(model.cards, []);
      await expect(page.getByText(`No alerts. All ${cameras.length} cameras are being analysed.`)).toBeVisible();
      console.log(`Passed: run ${run} shows an empty inbox for ${cameras.length} camera(s).`);
      return;
    }

    const { card, title, camera, clip, guard_visible: guardVisible } = cardCase;
    await expect(page.getByRole("heading", { name: title, exact: true })).toBeVisible();
    const panel = page.locator("main article").filter({ has: page.getByRole("heading", { name: title, exact: true }) });
    await expect(panel).toContainText(camera);
    await expect(panel).toContainText(`card ${card}`);
    const pause = page.getByRole("button", { name: "Pause the replay" });
    if (await pause.isVisible() && await pause.isEnabled()) await pause.click();

    if (clip) {
      const video = panel.locator("video");
      await expect(video).toBeVisible();
      const mediaUrl = new URL(await video.getAttribute("src"), address);
      assert.equal(mediaUrl.searchParams.get("run"), run);
      assert.equal(mediaUrl.searchParams.get("card"), card);
      const media = await page.request.get(mediaUrl.href);
      assert(media.ok(), `The guard screen failed to serve the evidence clip (${media.status()}).`);
      assert.equal(digest(await media.body()), digest(await readFile(clip)));
      await expect.poll(() => video.evaluate(el => el.videoWidth)).toBeGreaterThan(0);
      await video.evaluate(async el => {
        el.currentTime = 0;
        await el.play();
      });
      await expect.poll(() => video.evaluate(el => el.currentTime)).toBeGreaterThan(0);
      console.log(`Passed: ${card} played the evidence clip from run ${run}.`);
    }

    if (!guardVisible) {
      console.log(`Passed: ${card} can be reviewed in the inbox.`);
      return;
    }

    await page.getByRole("button", { name: "Acknowledge" }).click();
    await expect(page.getByText(`Acknowledged by ${tester}`, { exact: false }).first()).toBeVisible();
    await page.getByRole("link", { name: "Shift log" }).click();
    await expect(page.locator("main")).toContainText(card);
    await expect(page.locator("main")).toContainText(tester);
    const updated = await page.request.get(sessionUrl.href);
    assert(updated.ok());
    const { events } = await updated.json();
    assert(events.some(event => event.type === "acknowledged" && event.card === card && event.by === tester));
    console.log(`Passed: ${card} acknowledgement appears in the shift log.`);
  } finally {
    await browser.close();
  }
}

verify().catch(error => {
  console.error(error);
  process.exitCode = 1;
});
