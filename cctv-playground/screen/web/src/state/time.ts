// Times and spans as the screen writes them. A model time is a whole number of seconds since the run start.
import type { RunModel } from "./types";

const two = (n: number) => String(n).padStart(2, "0");

function startMs(model: Pick<RunModel, "run">): number {
  return Date.parse(model.run.start + "Z"); // site time, read as if it were UTC so no time zone moves it
}

/** "13:59:55" */
export function clock(model: Pick<RunModel, "run">, s: number): string {
  const d = new Date(startMs(model) + Math.floor(s) * 1000);
  return `${two(d.getUTCHours())}:${two(d.getUTCMinutes())}:${two(d.getUTCSeconds())}`;
}

/** "13:59" */
export function clockMinute(model: Pick<RunModel, "run">, s: number): string {
  return clock(model, s).slice(0, 5);
}

/** Seconds since the run start of an ISO site time such as 2018-03-11T13:59:55. */
export function toS(model: Pick<RunModel, "run">, iso: string): number {
  return Math.floor((Date.parse(iso.slice(0, 19) + "Z") - startMs(model)) / 1000);
}

/** The ISO site time of a model time. */
export function toIso(model: Pick<RunModel, "run">, s: number): string {
  return new Date(startMs(model) + Math.floor(s) * 1000).toISOString().slice(0, 19);
}

/** "Sunday" */
export function weekday(model: Pick<RunModel, "run">, s: number): string {
  const names = ["Sunday", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"];
  return names[new Date(startMs(model) + Math.floor(s) * 1000).getUTCDay()];
}

/** "3 min 10 s", "9 min", "2 s", "1 h 2 min" */
export function span(seconds: number): string {
  const s = Math.max(0, Math.floor(seconds));
  const h = Math.floor(s / 3600), m = Math.floor((s % 3600) / 60), r = s % 60;
  const parts: string[] = [];
  if (h) parts.push(`${h} h`);
  if (m) parts.push(`${m} min`);
  if (r || !parts.length) parts.push(`${r} s`);
  return parts.join(" ");
}

/** How long the agent took: 17.34 gives "17.3 s", 5.04 gives "5 s". A minute or more is written as a span. */
export function spanTenths(seconds: number): string {
  if (seconds >= 60) return span(Math.round(seconds));
  const text = seconds.toFixed(1);
  return `${text.endsWith(".0") ? text.slice(0, -2) : text} s`;
}

export const lowerFirst = (text: string) => text.slice(0, 1).toLowerCase() + text.slice(1);
export const upperFirst = (text: string) => text.slice(0, 1).toUpperCase() + text.slice(1);
