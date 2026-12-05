import { expect, test } from "@playwright/test";
import { checkOverlap } from "./overlap";
import { ready, states, withTheme } from "./states";

const list = (name: string, fallback: string) => (process.env[name] ?? fallback).split(",").map((x) => Number(x.trim()));
const WIDTHS = list("WIDTHS", "360,768,1280,1920");
const HEIGHTS = list("HEIGHTS", "1080");
const THEMES = (process.env.THEMES ?? "light").split(",").map((x) => x.trim());

for (const state of states) {
  for (const theme of THEMES) {
    test(`no overlap: ${state.name}, ${theme}`, async ({ page }) => {
      const faults: string[] = [];
      for (const height of HEIGHTS) {
        for (const width of WIDTHS) {
          await page.setViewportSize({ width, height });
          await page.goto(withTheme(state.path, theme));
          await ready(page);
          if (state.setup) await state.setup(page);
          await page.evaluate(() => document.fonts.ready);
          const res = await checkOverlap(page);
          const where = `${state.name} ${theme} ${width}x${height}`;
          for (const item of res.overlaps) faults.push(`${where}: overlap ${item}`);
          for (const item of res.clipped) faults.push(`${where}: cut text ${item}`);
          for (const item of res.off) faults.push(`${where}: text past the right edge ${item}`);
          for (const item of res.ellipsisOutsideFact) faults.push(`${where}: shortened text outside a fact line "${item}"`);
          if (res.pageScrollX) faults.push(`${where}: the page scrolls sideways`);
        }
      }
      expect(faults).toEqual([]);
    });
  }
}
