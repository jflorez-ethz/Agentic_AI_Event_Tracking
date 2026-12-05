import { expect, test } from "@playwright/test";
import { ready, states, withTheme } from "./states";

test("the screen asks no other host for anything", async ({ page }) => {
  const outside: string[] = [];
  await page.route("**/*", (route) => {
    const url = new URL(route.request().url());
    if (url.hostname !== "127.0.0.1") {
      outside.push(route.request().url());
      return route.abort();
    }
    return route.continue();
  });
  for (const state of states) {
    for (const theme of ["light", "dark"]) {
      await page.goto(withTheme(state.path, theme));
      await ready(page);
      if (state.setup) await state.setup(page);
    }
  }
  expect(outside).toEqual([]);
});
