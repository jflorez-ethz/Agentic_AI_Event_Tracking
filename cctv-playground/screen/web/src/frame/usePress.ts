import { useRef } from "react";
import { timeAt } from "./flags";

interface Options {
  /** The run's length in seconds. */
  total: number;
  front: number;
  /** The time of each mark, by card: a press on a mark is a press at its time. */
  markTimes: Map<string, number>;
  /** The front moves forward to this second. */
  onJump: (s: number) => void;
  /** Look back at this second (at or after the front it returns to the front). */
  onLook: (s: number) => void;
}

/**
 * The pointer rules of a timeline, for the folded tape and for every lane of the unfolded bar.
 * A press ahead of the front moves the front there. A press behind it looks back at that time, or at the mark under the
 * pointer, and a drag goes on looking back where the pointer is; it never moves the front back.
 * Put the four handlers on the element that is as wide as the run: the place of the pointer on it is the time.
 */
export function usePress({ total, front, markTimes, onJump, onLook }: Options) {
  const gesture = useRef<"back" | "ahead" | null>(null);
  const at = (e: React.PointerEvent<HTMLElement>) => {
    const box = e.currentTarget.getBoundingClientRect();
    return timeAt(e.clientX, box.left, box.width, total);
  };
  const apply = (s: number) => {
    if (gesture.current === "ahead") { if (s > front) onJump(s); }
    else onLook(s);
  };
  return {
    onPointerDown(e: React.PointerEvent<HTMLElement>) {
      if (e.button !== 0) return;
      const mark = e.target instanceof Element ? e.target.closest<HTMLElement>(".mk") : null;
      const markAt = mark?.dataset.card ? markTimes.get(mark.dataset.card) : undefined;
      const s = markAt ?? at(e);
      gesture.current = s > front ? "ahead" : "back";
      e.currentTarget.setPointerCapture(e.pointerId);
      apply(s);
    },
    onPointerMove(e: React.PointerEvent<HTMLElement>) { if (gesture.current) apply(at(e)); },
    onPointerUp: end,
    onPointerCancel: end,
  };
  function end(e: React.PointerEvent<HTMLElement>) {
    gesture.current = null;
    if (e.currentTarget.hasPointerCapture(e.pointerId)) e.currentTarget.releasePointerCapture(e.pointerId);
  }
}
