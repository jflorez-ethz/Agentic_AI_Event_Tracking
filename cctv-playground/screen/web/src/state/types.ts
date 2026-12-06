// The run model sent by the server, the lines of session.jsonl, and what the state function gives back.
// Every time in the model is a whole number of seconds since the run start.

export type Mark = "found" | "nothing" | "not_checked" | "none"; // tick, cross, ring, dash
export type Standing = "high" | "medium" | "low" | "explained" | "not_confirmed";
export type StandingNow = Standing | "checking";
export type GroupKey = "risk" | "zone" | "object" | "explained" | "not_confirmed";

export interface Check { label: string; mark: Mark; word: string; note: string }

export interface Alert {
  id: string; follow_up: boolean; kind: string; title: string; hint: boolean;
  first_seen: number; detected_at: number; piece_s: number | null;
  person_check: "confirmed" | "not_confirmed" | "unverified" | null;
  sentence: string | null;   // for the strip: the camera's summary, cleaned
  saw: string | null;        // for the panel: what the camera saw in that piece
  path: "shown" | "agent" | "hint" | "rule";
  standing: Standing; resolved_at: number;
  agent: { s: number; tools: string[]; failed: boolean; context_at: number | null } | null;
  rule: { id: string; name: string; words: string; cited: string; reads: string } | null;
  marks: {
    always_alert: { id: string; name: string } | null;
    priority: { id: string; from: string | null; to: string } | null;
    instruction: { id: string; text: string } | null;
    look: { id: string; name: string } | null;
  };
  checks: Check[]; extra_checks: Check[]; checked_intro: string | null;
  video: { tool: "ask_video" | "second_look"; from: number | null; to: number | null; text: string } | null;
}

/** A frame of the clip in the still's place: seek into the clip (null: not known), the moment, the clip's first time,
 *  and whether the clip is the camera's own recording (no clip was made for the alert). */
export interface FromClip { seek: number | null; moment: string; first: string | null; own: boolean }

export interface MediaItem { ok: boolean; reason: string | null }
export interface Card {
  id: string; camera: string; area: string; group: "risk" | "zone" | "object";
  appears_at: number; target_s: number | null;
  procedure: { lead: string; text: string };
  alerts: Alert[];
  attached: { at: number; kind?: string | null; sentence: string | null }[];
  updates: { at: number; sentence: string | null; report: boolean }[]; // report: the camera's answer, not only a new piece
  media: {
    still: MediaItem & { at: number };
    /** start: the second of the run the clip's first picture shows; null when it is not known */
    clip: MediaItem & { from: number; to: number | null; start?: number | null; own?: boolean };
    credit: string | null;
  };
}

/** The camera's own recording for the Cameras view: start is the second of the run of its first picture. */
export interface CameraVideo { ok: boolean; reason: string | null; start: number | null; duration: number | null }

export interface Camera {
  id: string; area: string; doors: string[]; neighbors: string[];
  degraded: [number, number][]; not_judged: [number, number][];
  video?: CameraVideo; credit?: string | null;
}

export interface RunModel {
  run: { id: string; name: string; line: string; start: string; duration_s: number; site_records: boolean; rules_on: boolean };
  targets_s: Record<string, number>; nearby_window_s: number;
  cameras: Camera[]; cards: Card[];
}

export interface SessionEvent {
  type: string; replay_time: string; wall_time?: string | null; by?: string | null;
  card?: string; alerts?: string[]; what?: string; reason?: string; note?: string;
  rule_id?: string; name?: string; rule?: unknown; rules?: { id: string; name: string; rule?: unknown }[];
  from_alert?: string; was?: string | null; flags?: number; run?: string;
  decisions?: { alert: string; decision: string | null; audit_ts?: string; why?: string }[];
}

// ---- what stateAt gives back ----------------------------------------------------------------------------

export interface SecondPart { kind: "again" | "source" | "count" | "sentence"; text: string; rule?: string }

export interface Strip {
  card: string; title: string; camera: string; area: string; label: string;
  standing: StandingNow; word: string;          // High, Medium, Low, Explained by records, Not confirmed by the agent, Being checked
  strong: string; fact: string; overdue: boolean; // the waiting cell: "3 min 10 s" and "since 13:56:45"
  second: SecondPart[];                          // at most two parts
  cell: { text: string; busy: boolean } | null;  // one wide cell in place of the three checks
  checks: Check[] | null;
  again: boolean; dashed: boolean; selected: boolean;
}

export interface Group { key: GroupKey; name: string; strips: Strip[] }

export interface CardNow {
  card: string; bay: "open" | "ack" | "closed";
  standing: StandingNow; since: number; waiting: number | null; overdue: boolean;
  lead: string;                                   // the alert that gives the card its standing
  arrived: string[]; open: string[]; pending: string[]; // alert ids: on screen; not closed; still being checked
  reopened: boolean;
  acknowledged: { at: number; by: string | null } | null;
  closed: { at: number; by: string | null; what: string; reason: string; note: string } | null;
  group: GroupKey;
}

export interface TimelineMark { card: string; at: number; shape: "triangle" | "diamond" | "ring" | "hollow" | "dashed" }
export interface Lane {
  camera: string; area: string; analysis: "On" | "Degraded" | "Not judged"; current: boolean;
  bars: { from: number; to: number; dashed: boolean }[];
  leads: { from: number; to: number }[];
  marks: TimelineMark[]; ticks: number[];
  gaps: { from: number; to: number }[];
}
export interface NewHigh { card: string; at: number; title: string; camera: string; area: string }
export interface CameraNote { camera: string; area: string; state: "degraded" | "not judged"; since: number }

export interface ScreenState {
  t: number;
  count: number; summary: string;
  groups: Group[];            // the bay "Not acknowledged"
  acknowledged: Strip[];      // the bay "Acknowledged, not closed"
  closed: string[];
  cards: Record<string, CardNow>;
  marks: TimelineMark[]; lanes: Lane[];
  newHigh: NewHigh[]; cameraNotes: CameraNote[];
  soFar: number; ahead: number; nextAt: number | null; previousAt: number | null;
  panel: PanelState | null;
}

export interface LifeStep { at: string; text: string }
export interface PartStep {
  done: boolean; lead: string; text: string; rule?: string;
  buttons: ("acknowledge" | "close" | "confirm" | "not_right")[];
}
export interface NearbyLine { card: string; lead: string; text: string }
export interface LogEntry { at: string; lead: string; text: string; todo?: boolean }

export interface PanelState {
  card: string; title: string; camera: string; area: string;
  standing: StandingNow; word: string; mode: "alert" | "checking" | "explained" | "closed";
  pill: { text: string; inverse: boolean }; pillNote: string;
  lifeline: LifeStep[];
  part: { lead: string; text: string; instructions: string[]; notes: string[]; steps: PartStep[]; fine: string | null; off: string | null };
  can: { acknowledge: boolean; close: boolean; confirm: boolean; notRight: boolean };
  closeBlocked: string | null;
  /** "Closed by NAME at HH:MM:SS: REASON." for a closed card (the reason is "Explanation confirmed" for a confirm), else null. */
  closedLine: string | null;
  checkedIntro: string | null; checks: Check[];
  nearby: { lines: NearbyLine[]; last: string | null; none: string | null };
  figures: {
    /** fromClip: the still's place is filled with a frame of the clip (no still, a clip that plays); else null */
    still: { label: string; lead: string; text: string; ok: boolean; reason: string | null; fromClip: FromClip | null };
    /** seek: how far into the clip the alert's moment is, in seconds; null when not known or before the clip */
    clip: { label: string; lead: string; text: string; ok: boolean; reason: string | null; seek: number | null };
    credit: string | null;
  };
  rule: { id: string; name: string; words: string } | null;
  log: LogEntry[];
  suggest: { camera: string; area: string; kind: string; title: string; at: number; fine: string } | null;
  sameCamera: string | null;   // an open object card on this camera that was raised again: "Close A-008 with the same reason"
}
