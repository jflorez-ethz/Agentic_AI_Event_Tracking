import type { Page } from "@playwright/test";

interface Fresh {
  run?: string;
  /** The name to start with. null leaves the session not started, so the page asks who is on shift. */
  name?: string | null;
  /** Where the front stands: a full ISO site time, or HH:MM:SS on the day of the run. */
  front?: string;
  /** Events to write in order. `at` is a site time like `front`. */
  events?: { type: string; card: string; at: string }[];
  /** Closes to make after the events, in order: a card, the answer (real, false_alarm, confirm or not_right), the reason, a note. */
  closes?: { card: string; what: string; reason?: string; note?: string; at: string }[];
}

async function ok(answer: { ok(): boolean; status(): number; text(): Promise<string> }, what: string) {
  if (!answer.ok()) throw new Error(`${what} answered ${answer.status()}: ${await answer.text()}`);
}

/**
 * A session that does not depend on any other test: it deletes the session of the run on the server and starts it
 * again, then moves the front and writes the events. It talks to the server only; the page is not touched.
 */
export async function fresh(page: Page, opts: Fresh = {}): Promise<void> {
  const known = await (await page.request.get(opts.run ? `/api/session?run=${opts.run}` : "/api/session")).json();
  const run: string = opts.run ?? known.run;
  const day: string = known.model.run.start.slice(0, 10);
  const site = (at: string) => (at.includes("T") ? at : `${day}T${at}`);
  const name = opts.name === undefined ? "Guard on duty" : opts.name;
  await ok(await page.request.post("/api/session/reset", { data: { run, name: name ?? "Guard on duty" } }), "reset");
  // the working copy of the rules is one file for the whole test server: a test that changed it must not leak into the next one
  const rules = await (await page.request.get(`/api/rules?run=${run}`)).json();
  if (rules.rules_on && (!rules.starter || rules.wishes.length > 0)) {
    await ok(await page.request.post("/api/rules/reset", { data: { run, replay_time: known.model.run.start } }), "rules reset");
    await ok(await page.request.post("/api/session/reset", { data: { run, name: name ?? "Guard on duty" } }), "reset again");   // the log starts clean
  }
  if (name === null) await ok(await page.request.post("/api/session/reset", { data: { run, name: null } }), "reset");
  if (opts.front && name !== null) {
    await ok(await page.request.post("/api/session/front", { data: { run, replay_time: site(opts.front) } }), "front");
  }
  for (const e of opts.events ?? []) {
    await ok(await page.request.post("/api/events", { data: { run, type: e.type, card: e.card, replay_time: site(e.at) } }), "event");
  }
  for (const c of opts.closes ?? []) {
    const data = { run, what: c.what, reason: c.reason ?? "", note: c.note ?? "", replay_time: site(c.at) };
    await ok(await page.request.post(`/api/cards/${c.card}/close`, { data }), "close");
  }
}
