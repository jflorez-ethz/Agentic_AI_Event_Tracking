import type { Page, Route } from "@playwright/test";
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
export async function longContent(page: Page, longAreas = false): Promise<void> {
  const models = await allModels(page);
  const title = longest(models.flatMap((m) => m.cards.flatMap((c: any) => c.alerts.map((a: any) => a.title))));
  const sentence = longest(models.flatMap((m) => sentencesOf(m)));
  await page.route("**/api/session**", async (route) => {
    if (route.request().method() !== "GET") return route.fallback(); // only the answer that holds the model
    const response = await route.fetch();
    const body = await response.json();
    const cards: any[] = body.model.cards;
    if (longAreas) {   // the unfolded bar: the longest area name of the run, doubled, on every camera
      const area = `${longest(body.model.cameras.map((c: any) => c.area))}, ${longest(body.model.cameras.map((c: any) => c.area))}`;
      for (const camera of body.model.cameras) camera.area = area;
      for (const card of cards) card.area = area;
    }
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

/** The Sound switch off, as the browser would have remembered it. */
async function soundOff(page: Page): Promise<void> {
  await page.addInitScript(() => localStorage.setItem("gs.sound", "off"));
}

/** Move the front of the session on the server. */
const moveFront = (hms: string) => (page: Page) =>
  page.request.post("/api/session/front", { data: { run: "20261204-121359-r1", replay_time: `2018-03-11T${hms}` } }).then(() => undefined);

/**
 * A session in which the guard opened, acknowledged and closed A-009 (14:00:00, 14:00:10, 14:00:30), with the front at `front`.
 * The three lines are written first, because a line behind the front is refused.
 */
export const guardLines = (front = "14:02:40", name = "Guard on duty") => async (page: Page) => {
  await fresh(page, {
    name,
    events: [{ type: "opened", card: "A-009", at: "14:00:00" }, { type: "acknowledged", card: "A-009", at: "14:00:10" }],
    closes: [{ card: "A-009", what: "real", reason: "Guard sent, handled on site", at: "14:00:30" }],
  });
  await moveFront(front)(page);
};

/** A session with A-009 opened at 13:59:45 and the front at 13:59:55: one new high alert, A-010. */
const bandOneNewHigh = async (page: Page) => {
  await fresh(page, { front: "13:59:45", events: [{ type: "opened", card: "A-009", at: "13:59:45" }] });
  await moveFront("13:59:55")(page);
};

/** A name of 60 characters, to test the longest case of the "Who" column. */
export const LONG_NAME = "Maximiliane Alexandra Bartholomew-Christopherson, night crew";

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

const SENT = "Guard sent, handled on site";
/** A-009 acknowledged at 14:00:40, with the front there. */
const ackedA009 = (page: Page) => fresh(page, { front: "14:00:40", events: [{ type: "acknowledged", card: "A-009", at: "14:00:40" }] });
/** A note of about 600 characters: a guard who writes down everything that was seen and done. */
const LONG_NOTE = Array.from({ length: 12 }, (_, i) => `Step ${i + 1}: the guard walked to the waiting area, looked at the bag by the bench and wrote down what was seen.`).join(" ");
const closeForm = async (page: Page) => {
  await page.getByRole("button", { name: "Close with a reason" }).click();
  await page.getByRole("form", { name: "Close this alert" }).waitFor();
};
/** The report is folded while the close form is open: this opens it. */
const unfoldReport = (page: Page) => page.getByRole("button", { name: "Report draft", exact: true }).click();
/** The route of the report draft, answered by the test: a draft, a refusal, or no answer for a while. */
/** Requests that a state left unanswered. They are aborted before the next visit: a route that is removed while a request
 *  waits on it would let that request go on to the server. */
const unanswered: Route[] = [];
const draftAnswer = (status: number, json: unknown, never = false) => async (page: Page) => {
  await page.route("**/report-draft", async (route) => {
    // "never": the request is left unanswered, as a model that is still writing
    if (never) unanswered.push(route);
    else await route.fulfill({ status, json });
  });
};
export const DRAFTED = {
  title: "Unattended bag in the waiting area",
  summary: "A person left a black bag by the bench at 13:58:59. The guard was asked to check it.",
  timeline: [{ time: "13:58:50", what: "The camera first saw it." }],
  context_checked: ["A second look at the clip, 13:58:45 to 13:59:15."],
  open_points: ["Whose bag it is."],
  flags: [],
  checks: "All times and cameras match the evidence.",
};
const draftIt = async (page: Page) => {
  await closeForm(page);
  await unfoldReport(page);
  await page.getByRole("button", { name: "Draft the report" }).click();
};


// ---- site rules ----------------------------------------------------------------------------------------------------------------------------
const BASE_RUN = "20261204-121359-r1";
const NEVER_SEEN = "20261204-141838";
/** A fresh session with the front at 13:59:55 and the starter rules. */
const rulesFresh = (page: Page) => fresh(page, { front: "13:59:55" });
const SAVE_FAILED = "The rule file could not be written: the disk is full. The rules in use have not changed.";

/** Both runs started: the base run at 13:59:55 and the never-seen run at 12:03:30. */
async function bothRuns(page: Page): Promise<void> {
  await fresh(page, { run: NEVER_SEEN, front: "12:03:30" });
  await fresh(page, { run: BASE_RUN, front: "13:59:55" });
}

/** R-001 switched off from the run start, so the agent explains A-001. The front moves to 13:59:55 last. */
async function r001Off(page: Page): Promise<void> {
  await fresh(page);
  const rules = await (await page.request.get(`/api/rules?run=${BASE_RUN}`)).json();
  const r001 = rules.rules.find((r: any) => r.rule.id === "R-001").rule;
  await page.request.post("/api/rules/save", { data: { run: BASE_RUN, rule: { ...r001, status: "off" }, replay_time: "2018-03-11T13:50:00" } });
  await moveFront("13:59:55")(page);
}

/** The settings answer lists the first run only: the header shows the run as text. */
async function oneRun(page: Page): Promise<void> {
  await page.route("**/api/settings", async (route) => {
    const response = await route.fetch();
    const body = await response.json();
    body.runs = body.runs.slice(0, 1);
    await route.fulfill({ response, json: body });
  });
}

/** The edit form of R-002 changed into the car-park rule: the check allows it and the test warns. */
async function carParkEdit(page: Page): Promise<void> {
  await page.getByRole("checkbox", { name: "Lobby" }).uncheck();
  await page.getByRole("checkbox", { name: "Waiting area" }).uncheck();
  await page.getByRole("checkbox", { name: "Car park" }).check();
  await page.getByRole("button", { name: "Check and test" }).click();
  await page.getByRole("button", { name: "Switch on the edited rule" }).waitFor();
}

/** The answer of GET /api/rules with 12 rules, and the name and the words of each 200 characters long. */
async function longRules(page: Page): Promise<void> {
  const words = "A rule about a quiet corner of the site that is watched all day and night by cameras and records that a person can check ".repeat(2).slice(0, 200).trim();
  await page.route("**/api/rules?*", async (route) => {
    if (route.request().method() !== "GET") return route.fallback();
    const response = await route.fetch();
    const body = await response.json();
    const first = body.rules;
    for (let i = 0; first.length < 12; i++) {
      const copy = structuredClone(first[i % 3]);
      copy.rule.id = `R-${String(100 + i).padStart(3, "0")}`;
      first.push(copy);
    }
    for (const row of first) {
      row.rule.name = words;
      row.rule.words = words;
      row.plain.words = words;
      row.plain.does = words;
      row.summary = `${words} ${row.summary}`;
    }
    await route.fulfill({ response, json: body });
  });
}

/** The check of a rule says no, as a draft that the rules no longer allow. */
async function refuseCheck(page: Page): Promise<void> {
  await page.route("**/api/rules/check", async (route) => {
    const response = await route.fetch();
    const body = await response.json();
    await route.fulfill({ response, json: { ...body, ok: false, rule: null, problems: ["A rule cannot explain a person on the floor."] } });
  });
}

/** The answer to the test of a rule is held back, as a test that is still running. */
async function testHeld(page: Page): Promise<void> {
  await page.route("**/api/rules/test", async (route) => { unanswered.push(route); });
}


// ---- New rule (the four steps) ---------------------------------------------------------------------------------------------------------------
/** The front of the states of New rule, as a string for the server. */
const AT = "2018-03-11T13:59:55";

/** A fresh session with the draft that "Suggest a rule" makes from A-003 (R-004), or from `rule` when it is given. */
async function draftFresh(page: Page, rule?: Record<string, unknown>): Promise<void> {
  await rulesFresh(page);
  const made = rule
    ? await page.request.post("/api/rules/save", { data: { run: BASE_RUN, rule, replay_time: AT } })
    : await page.request.post("/api/rules/suggest", { data: { run: BASE_RUN, card: "A-003", replay_time: AT } });
  if (!made.ok()) throw new Error(`the draft was not made: ${await made.text()}`);
}

/** A draft of the car-park rule, then its switch-on. */
async function ruleOn(page: Page): Promise<void> {
  await draftFresh(page);
  const found = await (await page.request.get(`/api/rules?run=${BASE_RUN}`)).json();
  const draft = found.rules.find((r: any) => r.rule.id === "R-004").rule;
  await page.request.post("/api/rules/save", { data: { run: BASE_RUN, rule: { ...draft, status: "active" }, replay_time: AT } });
}

/** The rule that matches no alert: the staff room on a Sunday afternoon. */
const STAFF_ROOM = {
  name: "Staff room: quiet on Sunday", status: "draft", then: "explain", kinds: ["after_hours_person"], areas: ["Staff room"],
  when: { days: ["sun"], from: "13:00", to: "15:00" }, words: "The staff room is quiet on Sunday afternoon.", source: "user",
};

/** A draft whose name and words are 200 characters long. */
const LONG = "A rule about a quiet corner of the site that is watched all day and night by cameras and records that a person can check ".repeat(2).slice(0, 200).trim();

const tickAndSwitchOn = async (page: Page) => {
  await page.getByRole("checkbox", { name: /^I have looked at/ }).check();
  await page.getByRole("button", { name: "Switch on R-004" }).click();
};

// ---- the assistant (step 11) -----------------------------------------------------------------------------------------------------------------
// No state reaches a model: every turn is answered here, or held back and aborted before the next visit (a route that is removed
// while a request waits on it would let that request go on to the server, which runs with --no-model as a second guard).
const ASK_TEXT = "People are in the hall on Sunday afternoons when it is booked, that is normal";
const HALL_REPLY = "I proposed a rule for the hall. It is a draft and is not saved.";

/** The car-park rule as the assistant would propose it: a draft, source assistant, checked by the server. */
async function proposed(page: Page, name = "Car park: open on Sunday afternoon") {
  const raw = { name, status: "draft", then: "explain", kinds: ["after_hours_person", "after_hours_activity"], areas: ["Car park"],
    when: { days: ["sun"], from: "13:00", to: "15:00" }, words: "The car park is open on Sunday from 13:00 to 15:00.", source: "assistant" };
  const checked = await (await page.request.post("/api/rules/check", { data: { run: BASE_RUN, rule: raw } })).json();
  return { rule: checked.rule, plain: checked.plain, summary: "Explains 2 of 11 alerts: A-003, A-007. Saves 2 agent calls.",
    warnings: ["It explains 2 alerts that the recorded run sent to the guard: A-003, A-007."] };
}

const assistantAnswer = (extra: Record<string, unknown> = {}, reply = HALL_REPLY) =>
  ({ reply, proposals: [], wishes: [], cost_usd: 0.0012, requests: 2, turns: [{ person: ASK_TEXT, assistant: reply }], ...extra });

/** The route of the assistant's turn, answered by the state: an answer, a refusal, or no answer for a while ("never"). */
const turnAnswer = (status: number, json: unknown, never = false) => async (page: Page) => {
  await page.route("**/api/assistant/turn", async (route) => {
    if (never) unanswered.push(route);
    else await route.fulfill({ status, json });
  });
};
const askIt = async (page: Page) => {
  await page.getByLabel("What is normal on this site?").fill(ASK_TEXT);
  await page.getByRole("button", { name: "Ask the assistant" }).click();
};

// Every screen and state that the browser tests walk through. Later steps add to this list.
// Each starts with a fresh session, so no state depends on another.
export const states: ScreenState[] = [
  { name: "shell", path: "/#/inbox", before: started },
  { name: "inbox-1359", path: "/?t=13:59:55#/inbox", before: started },
  { name: "inbox-quiet", path: "/?t=13:50:05#/inbox", before: started },
  // the end of the recording: no alert is ahead, so the replay bar's Next alert is off
  { name: "inbox-at-end", path: "/?t=14:02:40#/inbox", before: (page) => fresh(page, { front: "14:02:40" }) },
  { name: "inbox-at-end-lanes", path: "/?t=14:02:40&bar=open#/inbox", before: (page) => fresh(page, { front: "14:02:40" }) },
  // the front at the end of the base run: the bar says "End of the recording", Play is off, and "Replay from the start" is offered
  { name: "replay-at-end", path: "/?t=14:04:00#/inbox", before: (page) => fresh(page, { front: "14:04:00" }) },
  { name: "replay-at-end-lanes", path: "/?t=14:04:00&bar=open#/inbox", before: (page) => fresh(page, { front: "14:04:00" }) },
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
  // the name field cleared: "Change the name" is off and says why (item 9 of the fix batch)
  { name: "name-change-empty", path: "/?t=13:59:55#/inbox", before: started, setup: async (page) => {
      await headerName(page).click();
      await page.getByRole("dialog", { name: "Who is on shift?" }).waitFor();
      await page.getByLabel("Name", { exact: true }).fill("");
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
  // closing: the form, the report beside it, a closed card, and the explained card's two answers
  { name: "alert-close-form", path: "/?t=14:00:40&open=A-009#/inbox", before: ackedA009, setup: closeForm },
  // the same form with the report unfolded: the facts beside the form
  { name: "alert-close-form-report-open", path: "/?t=14:00:40&open=A-009#/inbox", before: ackedA009,
    setup: async (page) => { await closeForm(page); await unfoldReport(page); await page.locator("section.report dl.kv").first().waitFor(); } },
  { name: "alert-close-form-other", path: "/?t=14:00:40&open=A-009#/inbox", before: ackedA009,
    setup: async (page) => { await closeForm(page); await page.getByLabel("Reason", { exact: true }).selectOption("Other, see the note"); } },
  // the close form with a long note: the panel grows, and at the laptop sizes only one thing scrolls (item 2 of the fix batch)
  { name: "alert-close-form-laptop", path: "/?t=14:00:40&open=A-009#/inbox", before: ackedA009,
    setup: async (page) => {
      await closeForm(page);
      await page.getByLabel("Reason", { exact: true }).selectOption("Other, see the note");
      await page.getByLabel(/^Note/).fill(LONG_NOTE);
    } },
  // a card closed in the page: the panel is at its top, the "Closed by" line has the focus and the report is under it
  { name: "alert-closed", path: "/?t=14:00:40&open=A-009#/inbox", before: ackedA009,
    setup: async (page) => {
      await closeForm(page);
      await page.getByLabel("Reason", { exact: true }).selectOption(SENT);
      await page.locator("article.detail").getByRole("button", { name: "Close this alert", exact: true }).click();
      await page.getByRole("status").filter({ hasText: /^Closed by/ }).waitFor();
      await page.locator("section.report dl.kv").first().waitFor();       // the facts of the report are in
    } },
  // the same card, opened after it was closed (a page load: nothing takes the focus)
  { name: "alert-closed-loaded", path: "/?t=14:00:40&open=A-009#/inbox",
    before: (page) => fresh(page, { front: "14:00:40", events: [{ type: "acknowledged", card: "A-009", at: "14:00:40" }],
      closes: [{ card: "A-009", what: "real", reason: SENT, at: "14:00:40" }] }) },
  // a false alarm: the short No report block under the line
  { name: "alert-closed-false-alarm", path: "/?t=14:00:40&open=A-009#/inbox", before: ackedA009,
    setup: async (page) => {
      await closeForm(page);
      await page.getByRole("radio", { name: /A false alarm/ }).check();
      await page.getByLabel("Reason", { exact: true }).selectOption("Camera mistake");
      await page.locator("article.detail").getByRole("button", { name: "Close this alert", exact: true }).click();
      await page.getByRole("status").filter({ hasText: /^Closed by/ }).waitFor();
    } },
  // Confirm and close of an explained card
  { name: "alert-closed-confirmed", path: "/?t=13:59:55&open=A-001#/inbox", before: started,
    setup: async (page) => {
      await page.getByRole("button", { name: "Confirm and close" }).click();
      await page.getByRole("status").filter({ hasText: /^Closed by/ }).waitFor();
    } },
  // every card closed: Next alert is off, and says why
  { name: "alert-closed-none-left", path: "/?t=14:00:30&open=A-009#/inbox",
    before: (page) => fresh(page, { front: "14:00:30",
      closes: ["A-001", "A-002", "A-003", "A-007", "A-008", "A-009", "A-010"].map((card) =>
        card === "A-001" ? { card, what: "confirm", reason: "Explanation confirmed", at: "14:00:30" } : { card, what: "real", reason: SENT, at: "14:00:30" }) }) },
  { name: "report-false-alarm", path: "/?t=14:00:40&open=A-009#/inbox", before: ackedA009,
    setup: async (page) => { await closeForm(page); await page.getByRole("radio", { name: /A false alarm/ }).check(); } },
  { name: "report-after-draft", path: "/?t=14:00:40&open=A-009#/inbox",
    before: async (page) => { await ackedA009(page); await draftAnswer(200, DRAFTED)(page); }, setup: draftIt },
  { name: "report-draft-running", path: "/?t=14:00:40&open=A-009#/inbox",
    before: async (page) => { await ackedA009(page); await draftAnswer(200, DRAFTED, true)(page); },
    setup: async (page) => { await draftIt(page); await page.getByRole("status").filter({ hasText: "The model is writing" }).waitFor(); } },
  { name: "report-draft-failed", path: "/?t=14:00:40&open=A-009#/inbox",
    before: async (page) => { await ackedA009(page); await draftAnswer(502, { error: "The report text was not drafted. RuntimeError: The service did not answer." })(page); },
    setup: draftIt },
  { name: "alert-not-right-form", path: "/?t=13:59:55&open=A-001#/inbox", before: started,
    setup: async (page) => { await page.getByRole("button", { name: "Not right, treat as an alert" }).click(); await page.getByLabel("Why is it not right?").waitFor(); } },
  { name: "alert-not-right", path: "/?t=13:59:55&open=A-001#/inbox",
    before: (page) => fresh(page, { front: "13:59:55", closes: [{ card: "A-001", what: "not_right", reason: "Nobody booked the hall today.", at: "13:59:55" }] }) },
  { name: "alert-close-same-camera", path: "/?run=20261204-141838&t=12:03:30&open=A-015#/inbox", before: withRun("20261204-141838"), setup: closeForm },
  // looking back: the band, the tall tape with its two flags, the panel off; the reset dialog
  { name: "looking-back", path: "/?look=13:53:20&open=A-002#/inbox", before: (page) => fresh(page, { front: "13:59:55" }) },
  { name: "looking-back-flags-close", path: "/?look=13:59:50#/inbox", before: (page) => fresh(page, { front: "13:59:55" }) },
  { name: "reset-dialog", path: "/?t=13:59:55#/inbox", before: (page) => fresh(page, { front: "13:59:55" }),
    setup: async (page) => {
      await page.getByRole("button", { name: /^Reset session/ }).click();
      await page.getByRole("alertdialog", { name: "Reset this session?" }).waitFor();
    }, layer: ".dialog" },
  // the shift log and the new-alert band
  { name: "shift-log", path: "/?t=14:02:40#/log", before: guardLines() },
  { name: "shift-log-filter-empty", path: "/?t=14:02:40#/log", before: guardLines(),
    setup: async (page) => { await page.getByRole("button", { name: "Rule changes" }).click(); await page.getByText("Nothing to show for this filter yet.").waitFor(); } },
  { name: "band-new-high", path: "/?t=13:59:55#/inbox", before: bandOneNewHigh },
  { name: "band-several-sound-off", path: "/?t=13:59:55#/inbox", before: then(started, soundOff) },
  { name: "shift-log-long-content", path: "/?t=13:59:55#/log", before: async (page) => { await fresh(page, { name: LONG_NAME, front: "13:59:55" }); await longContent(page); } },
  // the camera status: the band on the fixture run (CAM-06 degraded, CAM-07 not judged), on the inbox and on the log with its filter
  { name: "camera-status", path: "/?run=status-fixture&t=13:59:55&open=A-009#/inbox", before: withRun("status-fixture") },
  { name: "camera-status-log", path: "/?run=status-fixture&t=13:59:55#/log", before: withRun("status-fixture"),
    setup: async (page) => { await page.getByRole("button", { name: "Cameras", exact: true }).click(); await page.locator("ol.logt .what", { hasText: "CAM-06 Lobby is degraded" }).waitFor(); } },
  // site rules: the list, one rule, the edit form, the wishes, and each box of Rules-States.html
  { name: "rules-list", path: "/?t=13:59:55#/rules", before: rulesFresh },
  { name: "rule-open", path: "/?t=13:59:55#/rules/R-001", before: rulesFresh,
    setup: async (page) => { await page.getByText("R-001 explains 3 alerts and changes no other.").waitFor(); } },
  { name: "rule-open-testing", path: "/?t=13:59:55#/rules/R-001", before: async (page) => { await rulesFresh(page); await testHeld(page); },
    setup: async (page) => { await page.getByRole("status").filter({ hasText: "Testing R-001 on 11 recorded alerts." }).waitFor(); } },
  { name: "rule-open-no-match", path: "/?t=13:59:55#/rules/R-002", before: rulesFresh,
    setup: async (page) => { await page.getByText("It matches no alert of this run.", { exact: true }).waitFor(); } },
  { name: "rule-open-video-question", path: "/?t=13:59:55#/rules/R-003", before: rulesFresh,
    setup: async (page) => { await page.getByText("This rule asks the video a question.").waitFor(); } },
  { name: "rule-edit", path: "/?t=13:59:55#/rules/R-002/edit", before: rulesFresh },
  { name: "rule-edit-refused", path: "/?t=13:59:55#/rules/R-002/edit", before: rulesFresh,
    setup: async (page) => {
      await page.getByRole("radio", { name: "Set a priority" }).check();
      await page.getByRole("checkbox", { name: "Person on the floor" }).check();
      await page.getByLabel("Priority", { exact: true }).selectOption("low");
      await page.getByRole("button", { name: "Check and test" }).click();
      await page.getByRole("alert").filter({ hasText: "This rule is not allowed." }).waitFor();
    } },
  { name: "rule-edit-tested", path: "/?t=13:59:55#/rules/R-002/edit", before: rulesFresh, setup: carParkEdit },
  { name: "rules-wishes-empty", path: "/?t=13:59:55#/rules/wishes", before: rulesFresh },
  { name: "rules-wishes-some", path: "/?t=13:59:55#/rules/wishes",
    before: async (page) => {
      await rulesFresh(page);
      await page.request.post("/api/rules/wish", { data: { run: BASE_RUN, text: "Detect smoke in the hall", needs: "perception" } });
      await page.request.post("/api/rules/wish", { data: { run: BASE_RUN, text: "Tell me when the door by the stairs is propped open", needs: "zones" } });
    } },
  { name: "rules-looking-back", path: "/?look=13:53:20#/rules", before: rulesFresh },
  { name: "rule-open-looking-back", path: "/?look=13:53:20#/rules/R-001", before: rulesFresh },
  { name: "rule-edit-looking-back", path: "/?look=13:53:20#/rules/R-002/edit", before: rulesFresh },
  { name: "rules-off-for-run", path: `/?run=${NEVER_SEEN}&t=12:03:30#/rules`, before: (page) => fresh(page, { run: NEVER_SEEN }),
    setup: async (page) => { await page.getByText("Site rules are off for this run.").first().waitFor(); } },
  // the second run (step 12): the run menu, the never-seen run's inbox and its close form and log, one run as text
  { name: "run-menu-open", path: "/?t=13:59:55#/inbox", before: bothRuns,
    setup: async (page) => { await page.locator("header").getByRole("button", { name: /^Run 2026/ }).click(); await page.getByRole("menu", { name: "Recorded runs" }).waitFor(); },
    layer: ".menu" },
  { name: "second-run", path: `/?run=${NEVER_SEEN}&t=12:03:30&open=A-015#/inbox`, before: (page) => fresh(page, { run: NEVER_SEEN, front: "12:03:30" }) },
  { name: "second-run-close-form", path: `/?run=${NEVER_SEEN}&t=12:03:30&open=A-015#/inbox`, before: (page) => fresh(page, { run: NEVER_SEEN, front: "12:03:30" }), setup: closeForm },
  { name: "second-run-log", path: `/?run=${NEVER_SEEN}&t=12:03:30#/log`, before: (page) => fresh(page, { run: NEVER_SEEN, front: "12:03:30" }) },
  { name: "run-as-text", path: "/?t=13:59:55#/inbox", before: async (page) => { await rulesFresh(page); await oneRun(page); },
    setup: async (page) => { await page.locator("header").getByText("Recorded run").waitFor(); } },
  { name: "rules-save-failed", path: "/?t=13:59:55#/rules",
    before: async (page) => { await rulesFresh(page); await page.route("**/api/rules/save", (route) => route.fulfill({ status: 500, json: { error: SAVE_FAILED } })); },
    setup: async (page) => {
      await page.locator('section.card[aria-labelledby="r-R-001 h-R-001"]').getByRole("button", { name: "Switch off" }).click();
      await page.getByRole("alert").filter({ hasText: "The change was not saved." }).waitFor();
    } },
  { name: "rules-reset-dialog", path: "/?t=13:59:55#/rules", before: rulesFresh,
    setup: async (page) => {
      await page.getByRole("button", { name: "Reset to starter rules" }).click();
      await page.getByRole("alertdialog", { name: "Put the starter rules back?" }).waitFor();
    }, layer: ".dialog" },
  { name: "rules-drop-dialog", path: "/?t=13:59:55#/rules/R-003", before: rulesFresh,
    setup: async (page) => {
      await page.getByRole("button", { name: "Drop", exact: true }).click();
      await page.getByRole("alertdialog", { name: "Drop R-003?" }).waitFor();
    }, layer: ".dialog" },
  { name: "rules-long-content", path: "/?t=13:59:55#/rules", before: async (page) => { await rulesFresh(page); await longRules(page); },
    setup: async (page) => { await page.locator(".rhead .rid").nth(11).waitFor(); } },
  // New rule: the four steps, "Suggest a rule", and the inbox once the rule is on
  { name: "new-rule-1", path: "/?t=13:59:55#/rules/new/1?from=A-003", before: rulesFresh,
    setup: async (page) => { await page.getByText("Saved as draft R-004.").waitFor(); } },
  { name: "new-rule-1-empty", path: "/?t=13:59:55#/rules/new/1", before: rulesFresh },
  { name: "new-rule-1-refused", path: "/?t=13:59:55#/rules/new/1", before: rulesFresh,
    setup: async (page) => {
      await page.getByLabel("Name", { exact: true }).fill("Car park: quiet");
      await page.getByRole("checkbox", { name: "Person in a closed zone" }).check();
      await page.getByRole("checkbox", { name: "Car park" }).check();
      await page.getByRole("button", { name: "Go to the draft" }).click();
      await page.getByRole("alert").filter({ hasText: "This rule is not allowed." }).waitFor();
    } },
  { name: "new-rule-2", path: "/?t=13:59:55#/rules/new/2?rule=R-004", before: (page) => draftFresh(page),
    setup: async (page) => { await page.getByText("Checked: this rule is allowed.").waitFor(); } },
  // the check refuses the kept draft: "Test on the recorded alerts" is off and says why
  { name: "new-rule-2-refused", path: "/?t=13:59:55#/rules/new/2?rule=R-004",
    before: async (page) => { await draftFresh(page); await refuseCheck(page); },
    setup: async (page) => { await page.getByText("This rule is not allowed.").waitFor(); } },
  { name: "new-rule-3", path: "/?t=13:59:55#/rules/new/3?rule=R-004", before: (page) => draftFresh(page),
    setup: async (page) => { await page.getByText("R-004 explains 2 alerts and changes no other.").waitFor(); } },
  { name: "new-rule-3-running", path: "/?t=13:59:55#/rules/new/3?rule=R-004", before: async (page) => { await draftFresh(page); await testHeld(page); },
    setup: async (page) => { await page.getByRole("status").filter({ hasText: "Testing R-004 on 11 recorded alerts." }).waitFor(); } },
  { name: "new-rule-3-no-match", path: "/?t=13:59:55#/rules/new/3?rule=R-004", before: (page) => draftFresh(page, STAFF_ROOM),
    setup: async (page) => { await page.getByText("It matches no alert of this run.", { exact: true }).waitFor(); } },
  { name: "new-rule-4", path: "/?t=13:59:55#/rules/new/4?rule=R-004", before: (page) => draftFresh(page),
    setup: async (page) => { await page.getByRole("button", { name: "Switch on R-004" }).waitFor(); } },
  { name: "new-rule-4-on", path: "/?t=13:59:55#/rules/new/4?rule=R-004", before: (page) => draftFresh(page),
    setup: async (page) => { await tickAndSwitchOn(page); await page.getByText("R-004 is on.").waitFor(); } },
  { name: "new-rule-save-failed", path: "/?t=13:59:55#/rules/new/4?rule=R-004",
    before: async (page) => { await draftFresh(page); await page.route("**/api/rules/save", (route) => route.fulfill({ status: 500, json: { error: SAVE_FAILED } })); },
    setup: async (page) => { await tickAndSwitchOn(page); await page.getByRole("alert").filter({ hasText: "R-004 was not switched on." }).waitFor(); } },
  // the assistant's conversation (step 11)
  { name: "assistant-idle", path: "/?t=13:59:55#/rules/new/1", before: rulesFresh,
    setup: async (page) => { await page.getByRole("button", { name: "Show the example" }).click(); await page.getByRole("button", { name: "Hide the example" }).waitFor(); } },
  { name: "assistant-running", path: "/?t=13:59:55#/rules/new/1", before: async (page) => { await rulesFresh(page); await turnAnswer(200, null, true)(page); },
    setup: async (page) => { await askIt(page); await page.getByRole("status").filter({ hasText: "The assistant is writing a draft." }).waitFor(); } },
  { name: "assistant-failed", path: "/?t=13:59:55#/rules/new/1",
    before: async (page) => { await rulesFresh(page); await turnAnswer(502, { error: "The assistant did not answer. RuntimeError: no network." })(page); },
    setup: async (page) => { await askIt(page); await page.getByRole("alert").filter({ hasText: "The assistant did not answer." }).waitFor(); } },
  { name: "assistant-proposal", path: "/?t=13:59:55#/rules/new/1",
    before: async (page) => {
      await rulesFresh(page);
      const wishes = [{ text: "Tell me when a door is propped open", needs: "perception" }];
      await turnAnswer(200, assistantAnswer({ proposals: [await proposed(page)], wishes }))(page);
    },
    setup: async (page) => { await askIt(page); await page.getByRole("button", { name: "Use this draft" }).waitFor(); } },
  { name: "assistant-long-content", path: "/?t=13:59:55#/rules/new/1",
    before: async (page) => {
      await rulesFresh(page);
      const sentence = "A person on the floor is a fall, and the site procedures say those always go to the guard, whatever the time. ";
      const reply = `${sentence.repeat(3)}\n\nWhat I can offer for the staff room:\n- ${sentence.trim()}\n- ${sentence.trim()}\n\n${sentence.repeat(3)}`.slice(0, 1200);
      const wish = { text: LONG, needs: "zones" };
      await turnAnswer(200, assistantAnswer({ proposals: [await proposed(page, LONG)], wishes: [wish] }, reply))(page);
    },
    setup: async (page) => { await askIt(page); await page.getByRole("button", { name: "Use this draft" }).waitFor(); } },
  { name: "inbox-after-rule", path: "/?t=13:59:55&open=A-003#/inbox",
    before: async (page) => {
      await ruleOn(page);
      await page.request.post("/api/session/reset", { data: { run: BASE_RUN, name: "Guard on duty" } });
    },
    // where the queue and the card do not fit side by side (a narrow window) the card shows alone and the queue is not drawn
    setup: async (page) => {
      await page.locator("article.detail h2.atitle").waitFor();
      if (await page.locator("section.board").count()) await page.locator(".bhead > span", { hasText: "3 explained by records" }).waitFor();
    } },
  { name: "new-rule-long-content", path: "/?t=13:59:55#/rules/new/4?rule=R-004",
    before: (page) => draftFresh(page, { ...STAFF_ROOM, name: LONG, words: LONG, areas: ["Car park"], kinds: ["after_hours_person", "after_hours_activity"] }),
    setup: async (page) => { await page.getByText("It explains 2 alerts that the recorded run sent to the guard").first().waitFor(); } },
  { name: "alert-explained-agent", path: "/?t=13:59:55&open=A-001#/inbox", before: r001Off },
  // ---- the unfolded replay bar, with a lane for each camera (step 13) ----
  { name: "inbox-dark-lanes", path: "/?t=13:59:55&open=A-009&bar=open&theme=dark#/inbox", before: started },
  { name: "quiet-lanes", path: "/?t=13:50:05&bar=open#/inbox", before: started },
  { name: "camera-status-lanes", path: "/?run=status-fixture&t=13:59:55&open=A-009&bar=open#/inbox", before: withRun("status-fixture") },
  { name: "looking-back-lanes", path: "/?look=13:53:20&open=A-002&bar=open#/inbox", before: (page) => fresh(page, { front: "13:59:55" }) },
  { name: "second-run-lanes", path: `/?run=${NEVER_SEEN}&t=12:03:30&open=A-015&bar=open#/inbox`, before: (page) => fresh(page, { run: NEVER_SEEN, front: "12:03:30" }) },
  { name: "lanes-long-content", path: "/?t=13:59:55&open=A-001&bar=open#/inbox", before: then(started, (page) => longContent(page, true)) },
  // ---- the Cameras view (addition 1, item 6): the sample has no footage, so each tile says why ----
  { name: "cameras", path: "/?t=13:59:55#/cameras", before: started },
  { name: "cameras-quiet", path: "/?t=13:50:05#/cameras", before: started },
  { name: "cameras-never-seen", path: `/?run=${NEVER_SEEN}&t=12:03:30#/cameras`, before: (page) => fresh(page, { run: NEVER_SEEN, front: "12:03:30" }) },
  { name: "cameras-images-off", path: "/?t=13:59:55#/cameras", before: then(started, imagesOff) },
  { name: "cameras-status", path: "/?run=status-fixture&t=13:59:55#/cameras", before: withRun("status-fixture") },
  { name: "cameras-lanes", path: "/?t=13:59:55&bar=open#/cameras", before: started },
  { name: "cameras-looking-back", path: "/?look=13:53:20#/cameras", before: (page) => fresh(page, { front: "13:59:55" }) },
  { name: "cameras-long-content", path: "/?t=13:59:55#/cameras", before: then(started, (page) => longContent(page, true)) },
];

/** The path of a state with `theme=<theme>` in its query (before the hash). */
export function withTheme(path: string, theme: string): string {
  const [before, hash] = path.split("#");
  // a state may name a theme in its own address (inbox-dark-lanes): the theme that is being walked replaces it
  const bare = before.replace(/([?&])theme=[^&]*&?/, "$1").replace(/[?&]$/, "");
  const sep = bare.includes("?") ? "&" : "?";
  return `${bare}${sep}theme=${theme}${hash === undefined ? "" : `#${hash}`}`;
}

/** Wait until the screen has drawn its settings and the fonts are in. */
export async function ready(page: Page): Promise<void> {
  await page.waitForSelector("main.stage");
  await page.evaluate(() => document.fonts.ready);
}

/** Go to a state: its `before`, the page, then its `setup`. A route set by an earlier state is dropped first. */
export async function visit(page: Page, state: ScreenState, theme: string): Promise<void> {
  for (const route of unanswered.splice(0)) await route.abort().catch(() => undefined);
  await page.unrouteAll({ behavior: "ignoreErrors" });
  // leave the last page first: the same address with the same hash would only be a jump inside it, not a new load
  await page.goto("about:blank");
  if (state.before) await state.before(page);
  await page.goto(withTheme(state.path, theme));
  await ready(page);
  if (state.setup) await state.setup(page);
}
