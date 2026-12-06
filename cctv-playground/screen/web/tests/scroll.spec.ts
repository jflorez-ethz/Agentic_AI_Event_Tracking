// checkScroll must bite: a page with a tall empty box in `main`, and an inner scroller with an empty tail, are both found.
import { expect, test } from "@playwright/test";
import { checkScroll } from "./scroll";
import { states, visit } from "./states";

const state = (name: string) => states.find((s) => s.name === name)!;

test("the scroll check finds nothing on a page that fits", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await visit(page, state("rules-wishes-empty"), "light");
  const found = await checkScroll(page);
  expect(found).toMatchObject({ pageScrolls: false, emptyEnds: [], nested: [] });
});

test("the scroll check finds a tall empty box at the end of main when the page scrolls", async ({ page }) => {
  await page.setViewportSize({ width: 1260, height: 700 });
  await visit(page, state("rules-wishes-empty"), "light");
  const before = await checkScroll(page);
  expect(before.emptyEnds).toEqual([]);   // with the header in one row this view fits 700 px: the box below is what makes the page scroll
  await page.addStyleTag({ content: "main.stage::after{content:'';display:block;flex:none;height:1500px}" });
  const found = await checkScroll(page);
  expect(found.pageScrolls).toBe(true);
  expect(found.emptyEnds.filter((x) => x.startsWith("page: main ends"))).toHaveLength(1);
});

test("the scroll check finds an empty tail inside a box that scrolls", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await visit(page, state("alert-object"), "light");
  expect((await checkScroll(page)).emptyEnds).toEqual([]);
  await page.addStyleTag({ content: ".board::after{content:'';display:block;flex:none;height:1500px}" });
  const found = await checkScroll(page);
  expect(found.pageScrolls).toBe(false);
  expect(found.emptyEnds).toHaveLength(1);
  expect(found.emptyEnds[0]).toContain('class="board"');
});

test("the scroll check finds a bordered box that is far taller than what is in it", async ({ page }) => {
  await page.setViewportSize({ width: 1260, height: 700 });
  await visit(page, state("rules-wishes-empty"), "light");
  await page.addStyleTag({ content: ".split>.wide>.card{min-height:1500px}" });
  const found = await checkScroll(page);
  expect(found.pageScrolls).toBe(true);
  expect(found.emptyEnds.filter((x) => x.startsWith("page: main ends"))).toHaveLength(1);
});

test("the scroll check finds a box placed outside the flow that reaches past the end of the screen", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 840 });
  await visit(page, state("alert-object"), "light");
  expect(await checkScroll(page)).toMatchObject({ pageScrolls: false, emptyEnds: [] });
  // the text for screen readers is placed outside the flow: with no positioned box around it, its place below the fold stretches the page
  await page.addStyleTag({ content: ".gs .stage,.gs .board,.gs .detail,.gs .dbody{position:static!important}" });
  const found = await checkScroll(page);
  expect(found.pageScrolls).toBe(true);
  expect(found.emptyEnds).toEqual([expect.stringContaining("placed outside the flow reaches")]);
});

// ---- one scroll bar at a time (item 2) ----------------------------------------------------------------------------------------------------

test("the scroll check finds nothing nested when only the page scrolls, or only the panel scrolls", async ({ page }) => {
  // 1099x700: the page scrolls as a whole, the panel is as tall as its content
  await page.setViewportSize({ width: 1099, height: 700 });
  await visit(page, state("alert-close-form"), "light");
  expect(await checkScroll(page)).toMatchObject({ pageScrolls: true, nested: [] });
  // 1440x900: the page fits, the panel scrolls inside
  await page.setViewportSize({ width: 1440, height: 900 });
  await visit(page, state("alert-close-form"), "light");
  expect(await checkScroll(page)).toMatchObject({ pageScrolls: false, nested: [] });
  expect(await page.locator("article.detail .dbody").evaluate((el) => el.scrollHeight > el.clientHeight + 1)).toBe(true);   // the scrolling part of the panel
});

test("the scroll check finds a box that scrolls inside while the page scrolls too", async ({ page }) => {
  await page.setViewportSize({ width: 1260, height: 700 });
  await visit(page, state("alert-object"), "light");
  const before = await checkScroll(page);
  expect(before.pageScrolls).toBe(false);
  expect(before.nested).toEqual([]);
  // the stage is made taller than the window, so the page scrolls, and the panel is held to 300 px: its body scrolls inside
  await page.addStyleTag({ content: "main.stage{min-height:1400px!important}article.detail{max-height:300px!important}" });
  const found = await checkScroll(page);
  expect(found.pageScrolls).toBe(true);
  // (the queue is as tall as the stage and scrolls too: the check names it)
  expect(found.nested).toHaveLength(2);
  expect(found.nested.filter((x) => x.includes('class="dbody"'))).toHaveLength(1);
});

test("the scroll check names every box that scrolls inside while the page scrolls, one entry each", async ({ page }) => {
  await page.setViewportSize({ width: 1260, height: 700 });
  await visit(page, state("alert-object"), "light");
  await page.addStyleTag({ content: "main.stage{min-height:1400px!important}article.detail,section.board{max-height:300px!important}" });
  const found = await checkScroll(page);
  expect(found.nested).toHaveLength(2);
  expect(found.nested.join(" ")).toContain('class="board"');
  expect(found.nested.join(" ")).toContain('class="dbody"');
});

test("the scroll check finds the page that grows because the panel's hidden text reaches past it", async ({ page }) => {
  // the fault of item 2: at 1512x982 with the close form open the page was 1222 px tall while the panel scrolled inside
  await page.setViewportSize({ width: 1512, height: 982 });
  await visit(page, state("alert-close-form"), "light");
  expect(await checkScroll(page)).toMatchObject({ pageScrolls: false, nested: [], emptyEnds: [] });
  await page.addStyleTag({ content: ".gs .stage,.gs .board,.gs .detail,.gs .dbody{position:static!important}" });
  const found = await checkScroll(page);
  expect(found.pageScrolls).toBe(true);
  expect(found.nested.join(" ")).toContain('class="dbody"');
});
