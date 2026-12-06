// Every call to the local server goes through this file.
import type { AssistantAnswer, AssistantExample, CheckAnswer, Overview, Rule, RuleChanged, Suggested, TestAnswer } from "./rules/types";
import type { RunModel, SessionEvent } from "./state/types";

/** The server refused the call. `message` is its own plain sentence. */
export class ApiError extends Error {
  readonly status: number;
  constructor(sentence: string, status: number) {
    super(sentence);
    this.name = "ApiError";
    this.status = status;
  }
}

/** The server did not answer at all. */
export class ServerDown extends Error {
  constructor() {
    super("The local server is not answering.");
    this.name = "ServerDown";
  }
}

// The server takes a POST or a DELETE only as JSON (so that a page of another website cannot send one as plain text),
// so every call that changes something says content-type application/json, a DELETE with no body included.
const JSON_TYPE = { "content-type": "application/json" };

async function call<T>(url: string, body?: unknown, method?: "DELETE", signal?: AbortSignal): Promise<T> {
  let response: Response;
  try {
    response = await fetch(url, method ? { method, headers: JSON_TYPE, signal }
      : body === undefined ? { signal }
      : { method: "POST", headers: JSON_TYPE, body: JSON.stringify(body), signal });
  } catch {
    throw new ServerDown();
  }
  let answer: unknown = null;
  try {
    answer = await response.json();
  } catch {
    answer = null;
  }
  if (!response.ok) {
    const sentence = (answer as { error?: unknown } | null)?.error;
    throw new ApiError(typeof sentence === "string" ? sentence : `The server answered ${response.status}.`, response.status);
  }
  return answer as T;
}

export interface RunSummary {
  id: string;
  name: string;
  line: string;
  start: string;       // ISO site time
  duration_s: number;
  cameras: number;
  cards: number;
  minutes: number;
  rules_on: boolean;
  default: boolean;
}

export interface SourceInfo {
  used: boolean;
  show_images: boolean;
  credit: string;
}

export interface SettingsAnswer {
  runs: RunSummary[];
  sources: Record<string, SourceInfo>;
  start_command: string;
  reasons: { real: string[]; false_alarm: string[] };   // the lists of the close form
  reason_other: string;                                  // the reason that needs a note
}

export async function getSettings(): Promise<SettingsAnswer> {
  return call<SettingsAnswer>("/api/settings");
}

export interface SessionAnswer {
  run: string;
  started: boolean;
  on_shift: string | null;
  front: string | null;      // ISO site time, or null before the shift starts
  events: SessionEvent[];
  model: RunModel;
}

/** The run model and the session's lines. Without `run` the default run is used. */
export async function getSession(run?: string): Promise<SessionAnswer> {
  return call<SessionAnswer>(run ? `/api/session?run=${encodeURIComponent(run)}` : "/api/session");
}

/** The lines the server wrote for one call, and where the front stands now. */
export interface Written {
  front: string | null;
  events: SessionEvent[];
  on_shift?: string | null;
}

export const startSession = (run: string, name: string) => call<SessionAnswer>("/api/session/start", { run, name });
export const resetSession = (run: string, name?: string) => call<SessionAnswer>("/api/session/reset", name === undefined ? { run } : { run, name });
export const setOnShift = (run: string, name: string, replayTime: string) => call<Written>("/api/session/on-shift", { run, name, replay_time: replayTime });
export const reportFront = (run: string, replayTime: string) => call<Written>("/api/session/front", { run, replay_time: replayTime });
export const postEvent = (run: string, type: "opened" | "acknowledged", card: string, replayTime: string) =>
  call<Written>("/api/events", { run, type, card, replay_time: replayTime });

/** What the guard answers when closing a card. */
export type CloseWhat = "real" | "false_alarm" | "confirm" | "not_right";

export const closeCard = (run: string, card: string, what: CloseWhat, reason: string, note: string, replayTime: string) =>
  call<Written & { report: string | null }>(`/api/cards/${encodeURIComponent(card)}/close`, { run, what, reason, note, replay_time: replayTime });

/** The text a model wrote for the report, and the checker's result. */
export interface ReportDraft {
  title: string; summary: string; timeline: { time: string; what: string }[];
  context_checked: string[]; open_points: string[]; flags: string[]; checks: string;
}

/** The facts of a card's report, as laid out in the report template. */
export interface ReportFacts {
  card: string; title: string;
  fields: [string, string | null][];
  timeline: [string, string][];
  context_checked: string[];
  action: string | null;
  draft: ReportDraft | null;
  reviewed_by: string | null;
}

export const getReportFacts = (run: string, card: string) =>
  call<ReportFacts>(`/api/cards/${encodeURIComponent(card)}/report-facts?run=${encodeURIComponent(run)}`);

/** The one paid call: it asks a model to write the report text. Only a press on "Draft the report" sends it. The answer also holds the session line it wrote (`report_drafted`). */
export const draftReport = (run: string, card: string) =>
  call<ReportDraft & Written>(`/api/cards/${encodeURIComponent(card)}/report-draft`, { run, confirm_paid: true });

// ---- site rules: the working copy on the server ------------------------------------------------------------------

export const getRules = (run: string) => call<Overview>(`/api/rules?run=${encodeURIComponent(run)}`);
export const checkRule = (run: string, rule: Rule | Partial<Rule>) => call<CheckAnswer>("/api/rules/check", { run, rule });
/** The rule tester, in code: one rule of the working copy alone (`only`), or a rule not yet saved with the active rules. No model call. */
export const testRule = (run: string, what: { rule: Rule | Partial<Rule> } | { only: string }) => call<TestAnswer>("/api/rules/test", { run, ...what });
export const saveRule = (run: string, rule: Rule | Partial<Rule>, replayTime: string, fromAlert?: string) =>
  call<RuleChanged>("/api/rules/save", fromAlert ? { run, rule, replay_time: replayTime, from_alert: fromAlert } : { run, rule, replay_time: replayTime });
export const dropRule = (run: string, id: string, replayTime: string) =>
  call<RuleChanged>(`/api/rules/${encodeURIComponent(id)}?run=${encodeURIComponent(run)}&replay_time=${encodeURIComponent(replayTime)}`, undefined, "DELETE");
export const resetRules = (run: string, replayTime: string) => call<RuleChanged>("/api/rules/reset", { run, replay_time: replayTime });
export const addWish = (run: string, text: string, needs: "perception" | "zones") => call<{ rules: Overview }>("/api/rules/wish", { run, text, needs });
/** A draft rule made from the card's own alert. A second call for the same alert answers the same draft. */
export const suggestRule = (run: string, card: string, replayTime: string) =>
  call<Suggested>("/api/rules/suggest", { run, card, replay_time: replayTime });

// ---- the rules assistant: a model call that costs about half a cent --------------------------------------------------

/**
 * One message to the assistant. This is the one paid call of the rules: only a press on "Ask the assistant" sends it, and it
 * always carries confirm_paid: true. `signal` ends the request (the answer is then dropped). The call writes no line of the
 * session and no rule: a person saves a draft with saveRule, and a wish with addWish.
 */
export const askAssistant = (run: string, text: string, replayTime: string, signal?: AbortSignal) =>
  call<AssistantAnswer>("/api/assistant/turn", { run, text, replay_time: replayTime, confirm_paid: true }, undefined, signal);
/** The recorded conversation. It calls no model. */
export const getAssistantExample = () => call<AssistantExample>("/api/assistant/example");
