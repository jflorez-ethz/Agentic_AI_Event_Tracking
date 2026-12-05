import type { Page } from "@playwright/test";

export interface ScreenState {
  name: string;
  path: string;
  /** Runs before the page loads (to answer a request itself). */
  before?: (page: Page) => Promise<void>;
  /** Runs after the page has drawn. */
  setup?: (page: Page) => Promise<void>;
}

/** The sessions of both sample runs, to find the longest title and sentence. */
async function allModels(page: Page): Promise<any[]> {
  const settings = await (await page.request.get("/api/settings")).json();
  const models = [];
  for (const run of settings.runs) models.push((await (await page.request.get(`/api/session?run=${run.id}`)).json()).model);
  return models;
}

function longest(values: unknown[]): string {
  return values.filter((v): v is string => typeof v === "string").reduce((a, b) => (b.length > a.length ? b : a), "");
}

/** Every string under a key called `sentence`, anywhere in the model. */
function sentencesOf(node: unknown, out: unknown[] = []): unknown[] {
  if (Array.isArray(node)) node.forEach((x) => sentencesOf(x, out));
  else if (node && typeof node === "object") {
    for (const [key, value] of Object.entries(node)) {
      if (key === "sentence") out.push(value);
      else sentencesOf(value, out);
    }
  }
  return out;
}

/**
 * The inbox with the longest title and sentence of both runs on every card, and 30 strips in the queue.
 * The copies get new ids and appear at 0, so all of them are on screen at once.
 */
export async function longContent(page: Page): Promise<void> {
  const models = await allModels(page);
  const title = longest(models.flatMap((m) => m.cards.flatMap((c: any) => c.alerts.map((a: any) => a.title))));
  const sentence = longest(models.flatMap((m) => sentencesOf(m)));
  await page.route("**/api/session**", async (route) => {
    const response = await route.fetch();
    const body = await response.json();
    const cards: any[] = body.model.cards;
    const longTitle = `${title}, ${title}`, longSentence = `${sentence} ${sentence}`;
    cards[0].alerts[0].title = longTitle;
    const originals = [...cards];
    // 30 strips on screen at the state's time (13:59:55, second 595): the card that is still ahead is not one of them
    const shown = () => cards.filter((c) => c.appears_at <= 595).length;
    for (let i = 0; shown() < 30; i++) {
      const copy = structuredClone(originals[i % originals.length]);
      copy.id = `A-${101 + i}`;
      copy.alerts[0].id = copy.id;
      copy.appears_at = 0;
      for (const a of copy.alerts) { a.detected_at = 0; a.resolved_at = 0; }
      cards.push(copy);
    }
    // A strip shows the sentence of its card's latest alert, and a strip that says who explained it has no room for it.
    // So the long sentence goes on every alert of every card, and the long title on every card: the worst case on every strip.
    // `saw` is the same sentence for the panel of the open card.
    for (const card of cards) {
      card.alerts[0].title = longTitle;
      for (const a of card.alerts) { a.sentence = longSentence; a.saw = longSentence; a.person_check = null; }
    }
    await route.fulfill({ response, json: body });
  });
}

/** The Images switch off, as the browser would have remembered it. A page is new for every test, so this does not leak. */
async function imagesOff(page: Page): Promise<void> {
  await page.addInitScript(() => localStorage.setItem("gs.images", "off"));
}

// Every screen and state that the browser tests walk through. Later steps add to this list.
export const states: ScreenState[] = [
  { name: "shell", path: "/#/inbox" },
  { name: "inbox-1359", path: "/?t=13:59:55#/inbox" },
  { name: "inbox-quiet", path: "/?t=13:50:05#/inbox" },
  { name: "inbox-long-content", path: "/?t=13:59:55#/inbox", before: longContent },
  // the alert panel: the four kinds, a hidden image, a run without site records, the longest words
  { name: "alert-object", path: "/?t=13:59:55&open=A-009#/inbox" },
  { name: "alert-fall", path: "/?t=14:00:20&open=A-010#/inbox" },
  { name: "alert-followups", path: "/?t=13:59:55&open=A-002#/inbox" },
  { name: "alert-explained-rule", path: "/?t=13:59:55&open=A-001#/inbox" },
  { name: "alert-being-checked", path: "/?t=13:51:30&open=A-002#/inbox" },
  { name: "alert-images-off", path: "/?t=13:59:55&open=A-009#/inbox", before: imagesOff },
  { name: "alert-never-seen", path: "/?run=20261204-141838&t=12:03:30&open=A-015#/inbox" },
  { name: "alert-long-content", path: "/?t=13:59:55&open=A-001#/inbox", before: longContent },
];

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

/** Go to a state: its `before`, the page, then its `setup`. An answer set by an earlier state is dropped first. */
export async function visit(page: Page, state: ScreenState, theme: string): Promise<void> {
  await page.unroute("**/api/session**");
  if (state.before) await state.before(page);
  await page.goto(withTheme(state.path, theme));
  await ready(page);
  if (state.setup) await state.setup(page);
}
