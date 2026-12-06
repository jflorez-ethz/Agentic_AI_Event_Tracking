// The query of the address, read once at load: run, t, open, theme, bar.
import { toS } from "./state/time";
import type { RunModel } from "./state/types";

export interface Address {
  run: string | null;
  t: number | null;       // seconds since the run start; only when the model is given
  open: string | null;
  theme: "light" | "dark" | null;
  bar: "open" | null;
}

const TIME = /^(\d{2}):(\d{2}):(\d{2})$/;

/** `t=13:59:55` as seconds since the run start. A time before the start is read as the next day when that lands inside the run. */
function timeToS(value: string, model: Pick<RunModel, "run">): number | null {
  const m = TIME.exec(value);
  if (!m || Number(m[1]) > 23 || Number(m[2]) > 59 || Number(m[3]) > 59) return null;
  const day = model.run.start.slice(0, 10);
  let s = toS(model, `${day}T${value}`);
  if (s < 0 && s + 86400 <= model.run.duration_s) s += 86400;
  return Math.min(Math.max(s, 0), model.run.duration_s);
}

export function readAddress(search: string, model?: Pick<RunModel, "run">): Address {
  const q = new URLSearchParams(search);
  const text = (key: string) => q.get(key) || null;
  const theme = text("theme");
  const t = text("t");
  return {
    run: text("run"),
    t: model && t ? timeToS(t, model) : null,
    open: text("open"),
    theme: theme === "light" || theme === "dark" ? theme : null,
    bar: text("bar") === "open" ? "open" : null,
  };
}

/** `look=13:53:20` as seconds since the run start: the time the screen looks back at on load. Only when the model is given. */
export function readLook(search: string, model?: Pick<RunModel, "run">): number | null {
  const look = new URLSearchParams(search).get("look");
  return model && look ? timeToS(look, model) : null;
}
