import type { Page } from "@playwright/test";
import { fresh } from "./session";

export interface ScreenState {
  name: string;
  path: string;
  /** Runs before the page loads: a fresh session, and (to answer a request itself) a route. */
  before?: (page: Page) => Promise<void>;
  /** Runs after the page has drawn. */
  setup?: (page: Page) => Promise<void>;
  /** A selector. When set, the overlap check looks only at what is inside it (a dialog is its own layer). */
  layer?: string;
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
    if (route.request().method() !== "GET") return route.fallback(); // only the answer that holds the model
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

/** Run these in order. */
const then = (...steps: ((page: Page) => Promise<void>)[]) => async (page: Page) => { for (const step of steps) await step(page); };
const started = (page: Page) => fresh(page);
const withRun = (run: string) => (page: Page) => fresh(page, { run });

/** The Acknowledge button of the open alert. */
const acknowledge = (page: Page) => page.getByRole("button", { name: "Acknowledge" }).click();
const headerName = (page: Page) => page.locator("header").getByRole("button", { name: /^On shift/ });

/** A card acknowledged at 13:59:50, with the front at 13:59:55. The server refuses an event behind the front, so the front moves last. */
async function acknowledgedA009(page: Page): Promise<void> {
  await fresh(page, { front: "13:59:50", events: [{ type: "acknowledged", card: "A-009", at: "13:59:50" }] });
  await page.request.post("/api/session/front", { data: { run: "20261204-121359-r1", replay_time: "2018-03-11T13:59:55" } });
}

// Every screen and state that the browser tests walk through. Later steps add to this list.
// Each starts with a fresh session, so no state depends on another.
export const states: ScreenState[] = [
  { name: "shell", path: "/#/inbox", before: started },
  { name: "inbox-1359", path: "/?t=13:59:55#/inbox", before: started },
  { name: "inbox-quiet", path: "/?t=13:50:05#/inbox", before: started },
  { name: "inbox-long-content", path: "/?t=13:59:55#/inbox", before: then(started, longContent) },
  // the alert panel: the four kinds, a hidden image, a run without site records, the longest words
  { name: "alert-object", path: "/?t=13:59:55&open=A-009#/inbox", before: started },
  { name: "alert-fall", path: "/?t=14:00:20&open=A-010#/inbox", before: started },
  { name: "alert-followups", path: "/?t=13:59:55&open=A-002#/inbox", before: started },
  { name: "alert-explained-rule", path: "/?t=13:59:55&open=A-001#/inbox", before: started },
  { name: "alert-being-checked", path: "/?t=13:51:30&open=A-002#/inbox", before: started },
  { name: "alert-images-off", path: "/?t=13:59:55&open=A-009#/inbox", before: then(started, imagesOff) },
  { name: "alert-never-seen", path: "/?run=20261204-141838&t=12:03:30&open=A-015#/inbox", before: withRun("20261204-141838") },
  { name: "alert-long-content", path: "/?t=13:59:55&open=A-001#/inbox", before: then(started, longContent) },
  // the session: who is on shift, an acknowledged alert, the two notices, a strip waiting for the agent
  { name: "name-prompt", path: "/#/inbox", before: (page) => fresh(page, { name: null }), layer: ".dialog" },
  { name: "name-change", path: "/?t=13:59:55#/inbox", before: started, setup: async (page) => {
      await headerName(page).click();
      await page.getByRole("dialog", { name: "Who is on shift?" }).waitFor();
    }, layer: ".dialog" },
  { name: "alert-acknowledged", path: "/?open=A-009#/inbox", before: acknowledgedA009 },
  { name: "notice-refused", path: "/?t=13:59:55&open=A-009#/inbox",
    before: async (page) => {
      await fresh(page);
      await page.route("**/api/events", (route) => route.fulfill({ status: 409, json: { error: "This is before the front (13:59:55). Nothing was logged." } }));
    },
    setup: async (page) => { await acknowledge(page); await page.locator(".band.off").waitFor(); } },
  { name: "notice-server-down", path: "/?t=13:59:55&open=A-009#/inbox", before: started,
    setup: async (page) => {
      await page.route("**/api/**", (route) => route.abort());
      await acknowledge(page);
      await page.locator(".band.off").waitFor();
    } },
  { name: "strip-agent-adding-context", path: "/#/inbox", before: (page) => fresh(page, { front: "13:59:54" }) },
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

/** Go to a state: its `before`, the page, then its `setup`. A route set by an earlier state is dropped first. */
export async function visit(page: Page, state: ScreenState, theme: string): Promise<void> {
  await page.unrouteAll({ behavior: "ignoreErrors" });
  // leave the last page first: the same address with the same hash would only be a jump inside it, not a new load
  await page.goto("about:blank");
  if (state.before) await state.before(page);
  await page.goto(withTheme(state.path, theme));
  await ready(page);
  if (state.setup) await state.setup(page);
}
