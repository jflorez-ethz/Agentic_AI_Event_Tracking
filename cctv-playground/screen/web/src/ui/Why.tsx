import type { ReactNode } from "react";

/** The ids of the lines that give a reason for a button that is off. A button points at one with aria-describedby. */
export const WHY = {
  /** The note on a rules view while the replay looks back. */
  looking: "why-looking",
  /** The panel's own line while the replay looks back, and the one for a close that waits for the agent. */
  away: "why-away",
  blocked: "why-blocked",
  /** The panel of a card that is closed: its buttons that were not used are off. */
  closed: "why-closed",
  /** A test of a rule that is running, and one that failed. */
  running: "why-running",
  failed: "why-failed",
} as const;

/**
 * One short line beside a button that is off, saying what is missing. Where the button is on, the line is not drawn at all.
 * The button names it with aria-describedby, so a screen reader says it after the button's name.
 */
export function Why({ id, children }: { id: string; children: ReactNode }) {
  return <span id={id} className="small sub why">{children}</span>;
}
