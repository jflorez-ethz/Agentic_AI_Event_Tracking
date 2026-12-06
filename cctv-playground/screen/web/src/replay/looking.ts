// The rules of looking back that need no screen. The front is the furthest time reached; a view is an earlier time.
import type { RunModel } from "../state/types";

/** Where a look at `s` goes: a whole second before the front, or null, which means "return to the front". */
export function lookTarget(front: number, s: number): number | null {
  const second = Math.floor(s);
  return second < Math.floor(front) ? Math.max(0, second) : null;
}

/** The first appearance of the latest card that came before `t`; null when there is none. Same as `previousAt` of the state function. */
export function previousAlertAt(model: Pick<RunModel, "cards">, t: number): number | null {
  const earlier = model.cards.filter((c) => c.appears_at < t).map((c) => c.appears_at);
  return earlier.length ? Math.max(...earlier) : null;
}

export type NextMove = { move: "none" } | { move: "front" | "look"; to: number } | { move: "return" };

/**
 * What "Next alert" does with `next`, the time of the next card. At the front it moves the front there. While looking
 * back it looks at that card while it is still before the front, and returns to the front when it is not.
 */
export function afterNext(next: number | null, front: number, looking: boolean): NextMove {
  if (!looking) return next === null ? { move: "none" } : { move: "front", to: next };
  return next !== null && next < front ? { move: "look", to: next } : { move: "return" };
}
