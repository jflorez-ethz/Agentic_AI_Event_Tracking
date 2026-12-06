import { expect, test } from "@playwright/test";
import { contrastPairs } from "./contrast";
import { states, visit } from "./states";

// Every visible text against the ground behind it: 4.5 to 1, or 3 to 1 for large text. A pair under its limit is fixed
// with the right token for that ground, never with a new colour. A state with a layer is measured as the page is.
for (const state of states) {
  for (const theme of ["light", "dark"]) {
    test(`contrast: ${state.name}, ${theme}`, async ({ page }) => {
      await visit(page, state, theme);
      expect(await contrastPairs(page)).toEqual([]);
    });
  }
}

test("the audit does find a pair that is under its limit", async ({ page }) => {
  await visit(page, states.find((s) => s.name === "inbox-1359")!, "light");
  await page.addStyleTag({ content: ".strip .cid{color:#d0d0d0 !important}" });
  const pairs = await contrastPairs(page);
  expect(pairs.length).toBeGreaterThan(0);
  expect(pairs[0]).toMatchObject({ need: 4.5 });
});
