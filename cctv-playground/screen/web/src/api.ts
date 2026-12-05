// Every call to the local server goes through this file.
import type { RunModel, SessionEvent } from "./state/types";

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
}

export async function getSettings(): Promise<SettingsAnswer> {
  const response = await fetch("/api/settings");
  if (!response.ok) throw new Error(`The server answered ${response.status}.`);
  return (await response.json()) as SettingsAnswer;
}

export interface SessionAnswer {
  run: string;
  started: boolean;
  on_shift: string | null;
  front: string | null;      // ISO site time, or null before the first action
  events: SessionEvent[];
  model: RunModel;
}

/** The run model and the session's lines. Without `run` the default run is used. */
export async function getSession(run?: string): Promise<SessionAnswer> {
  const response = await fetch(run ? `/api/session?run=${encodeURIComponent(run)}` : "/api/session");
  if (!response.ok) throw new Error(`The server answered ${response.status}.`);
  return (await response.json()) as SessionAnswer;
}
