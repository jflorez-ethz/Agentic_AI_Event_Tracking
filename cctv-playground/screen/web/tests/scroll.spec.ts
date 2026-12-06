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
  expect(before).toMatchObject({ pageScrolls: true, emptyEnds: [] });   // the page scrolls because its content is taller than 700 px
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
  await page.setViewportSize({ width: 1440, height: 900 });
  await visit(page, state("alert-object"), "light");
  expect(await checkScroll(page)).toMatchObject({ pageScrolls: false, emptyEnds: [] });
  // the text for screen readers is placed outside the flow: with no positioned box around it, its place below the fold stretches the page
  await page.addStyleTag({ content: ".gs .stage,.gs .board,.gs .detail{position:static!important}" });
  const found = await checkScroll(page);
  expect(found.pageScrolls).toBe(true);
  expect(found.emptyEnds).toEqual([expect.stringContaining("placed outside the flow reaches")]);
});
