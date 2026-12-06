// What the server answers for the site rules (screen/server/working.py).

export type Then = "explain" | "always_alert" | "priority" | "instruction";
export type Status = "draft" | "active" | "off";

/** A rule as the server keeps it: every key present. */
export interface Rule {
  id: string | null;
  name: string | null;
  status: Status;
  then: Then | null;
  cameras: string[];
  areas: string[];
  kinds: string[];
  when: { days: string[]; from: string | null; to: string | null } | null;
  evidence: { roster: boolean; badge: { doors: string[]; within_min: number | null } | null; person_check: string | null };
  look: string | null;
  priority: string | null;
  instruction: string | null;
  words: string | null;
  source: "starter" | "user" | "assistant";
}

/** The rule in plain words, one field per line of its card. */
export interface Plain {
  does: string | null;
  alerts: string | null;
  where: string | null;
  only_when: string | null;
  look: string | null;
  words: string | null;
}

export interface Counts {
  sent_to_the_guard: number;
  explained: number;
  explained_by_rule: number;
  explained_by_agent: number;
}

export interface Names {
  cameras: string[];
  areas: string[];
  doors: string[];
  kinds: { id: string; words: string; explainable: boolean }[];
  days: string[];
  person_checks: string[];
}

export interface RuleRow {
  rule: Rule;
  plain: Plain;
  summary: string;       // "On this recording"
  status_word: "Active" | "Draft" | "Off";
}

export interface Wish { text: string; needs: "perception" | "zones" }

export interface Overview {
  rules_on: boolean;
  /** The id of the run the rules are tested on. */
  run: string;
  why_off: string | null;
  alerts: number;
  rules: RuleRow[];
  wishes: Wish[];
  table: { before: Counts; after: Counts & { agent_calls_saved: number } } | null;
  source: string | null;
  names: Names;
  starter: boolean;
  starter_ids: string[];
}

export interface CheckAnswer {
  ok: boolean;
  problems: string[];
  rule: Rule | null;
  plain: Plain | null;
  /** What an allowed rule can do, in one sentence (null when the rule is refused). */
  allowed: string | null;
}

export interface Match {
  alert: string;
  camera: string;
  first_seen: string;
  kind: string;
  recorded: string;
  with_rule: string;
  cited: string;
}

export interface TestAnswer {
  alerts: number;
  rule: { id: string; name: string; matches: Match[]; agent_calls_saved: number; warnings: string[] } | null;
  before: Counts;
  after: Counts & { agent_calls_saved: number };
  warnings: string[];
  summary: string | null;
  sentence: string | null;
  saves: string | null;
  others: string;
  source: string;
  no_match: boolean;
  video: boolean;
  /** The sentence that follows a warning of `warnings`, by the warning's own words. */
  after_warning: Record<string, string>;
}

/** The answer of a change: the lines it wrote and the rules as they are now. */
export interface RuleChanged {
  front: string | null;
  events: { type: string; rule_id?: string }[];
  rules: Overview;
}

/** The answer of a suggestion: what a change answers, and the draft (the one that already existed, when there was one). */
export interface Suggested extends RuleChanged {
  rule: Rule;
}

// ---- the rules assistant (screen/server/assistant.py) ------------------------------------------------------------------

export interface AssistantTurn { person: string; assistant: string }

/** A draft the assistant proposed: checked and tested in code, and not saved. */
export interface Proposal {
  rule: Rule;
  plain: Plain;
  /** "On this recording": what the rule does to the recorded alerts. */
  summary: string;
  warnings: string[];
}

export interface WishAsk { text: string; needs: "perception" | "zones" }

export interface AssistantAnswer {
  reply: string;
  proposals: Proposal[];
  wishes: WishAsk[];
  cost_usd: number;
  requests: number;
  /** The whole conversation so far. */
  turns: AssistantTurn[];
}

/** The recorded example conversation; with no turns the card is not shown. */
export interface AssistantExample {
  started?: string | null;
  model?: string | null;
  requests?: number | null;
  cost_usd?: number | null;
  turns: AssistantTurn[];
}
