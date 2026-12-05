import AxeBuilder from "@axe-core/playwright";
import { expect, test } from "@playwright/test";
import { ready, states, withTheme } from "./states";

for (const state of states) {
  for (const theme of ["light", "dark"]) {
    test(`axe finds no violation: ${state.name}, ${theme}`, async ({ page }) => {
      await page.goto(withTheme(state.path, theme));
      await ready(page);
      if (state.setup) await state.setup(page);
      const result = await new AxeBuilder({ page }).analyze();
      expect(result.violations.map((v) => `${v.id}: ${v.nodes.map((n) => n.target.join(" ")).join(", ")}`)).toEqual([]);
    });
  }
}
