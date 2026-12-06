import { expect, test } from "@playwright/test";
import { checkOverlap } from "./overlap";
import { checkScroll } from "./scroll";
import { sizesFrom } from "./sizes";
import { states, visit } from "./states";

// SIZES: "full", "fast" (the default) or a comma list of WxH. THEMES: a comma list.
const SIZES = sizesFrom(process.env.SIZES);
const THEMES = (process.env.THEMES ?? "light").split(",").map((x) => x.trim());

for (const state of states) {
  for (const theme of THEMES) {
    test(`no overlap: ${state.name}, ${theme}`, async ({ page }) => {
      const faults: string[] = [];
      for (const { width, height, name } of SIZES) {
        await page.setViewportSize({ width, height });
        await visit(page, state, theme);
        await page.evaluate(() => document.fonts.ready);
        const res = await checkOverlap(page, state.layer);
        const where = `${state.name} ${theme} ${name}`;
        for (const item of res.overlaps) faults.push(`${where}: overlap ${item}`);
        for (const item of res.clipped) faults.push(`${where}: cut text ${item}`);
        for (const item of res.off) faults.push(`${where}: text past the right edge ${item}`);
        for (const item of res.ellipsisOutsideFact) faults.push(`${where}: shortened text outside a fact line "${item}"`);
        if (res.pageScrollX) faults.push(`${where}: the page scrolls sideways`);
        const scroll = await checkScroll(page);
        for (const item of scroll.emptyEnds) faults.push(`${where}: empty space to scroll: ${item}`);
        for (const item of scroll.nested) faults.push(`${where}: a second scroll bar: ${item}`);
      }
      expect(faults).toEqual([]);
    });
  }
}
