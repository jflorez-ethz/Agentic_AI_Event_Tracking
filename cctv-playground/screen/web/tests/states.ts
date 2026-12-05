import type { Page } from "@playwright/test";

export interface ScreenState {
  name: string;
  path: string;
  setup?: (page: Page) => Promise<void>;
}

// Every screen and state that the browser tests walk through. Later steps add to this list.
export const states: ScreenState[] = [{ name: "shell", path: "/#/inbox" }];

/** The path of a state with `theme=<theme>` in its query (before the hash). */
export function withTheme(path: string, theme: string): string {
  const [before, hash] = path.split("#");
  const sep = before.includes("?") ? "&" : "?";
  return `${before}${sep}theme=${theme}${hash === undefined ? "" : `#${hash}`}`;
}

/** Wait until the screen has drawn its settings and the fonts are in. */
export async function ready(page: Page): Promise<void> {
  await page.waitForSelector("main.stage");
  await page.evaluate(() => document.fonts.ready);
}
