import AxeBuilder from "@axe-core/playwright";
import { expect, test } from "@playwright/test";
import { states, visit } from "./states";

for (const state of states) {
  for (const theme of ["light", "dark"]) {
    test(`axe finds no violation: ${state.name}, ${theme}`, async ({ page }) => {
      await visit(page, state, theme);
      const result = await new AxeBuilder({ page }).analyze();
      expect(result.violations.map((v) => `${v.id}: ${v.nodes.map((n) => n.target.join(" ")).join(", ")}`)).toEqual([]);
    });
  }
}
