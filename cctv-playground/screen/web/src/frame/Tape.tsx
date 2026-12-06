import { useEffect, useLayoutEffect, useRef, useState } from "react";
import { clock } from "../state/time";
import type { RunModel, TimelineMark } from "../state/types";
import { axisLabels } from "./axis";
import { AxisSpans } from "./AxisSpans";
import { fanOut } from "./fan";
import { flagShifts, type Shift } from "./flags";
import { pct } from "./pct";
import { Shape } from "./Shape";
import { usePress } from "./usePress";

interface Props {
  model: RunModel;
  marks: TimelineMark[];
  front: number;
  /** The time the guard is looking at, or null at the front. */
  view: number | null;
  /** The front moves forward to this second. */
  onJump: (s: number) => void;
  /** Look back at this second (at or after the front it returns to the front). */
  onLook: (s: number) => void;
}

const SHIFT_TRANSFORM: Record<Shift, string> = { centre: "translateX(-50%)", left: "translateX(-100%)", right: "translateX(0)" };

/**
 * The folded tape: base line, the done line, the marks, the now line and the axis. It is hidden from screen readers; the
 * bar has a sentence, "Previous alert", "Next alert" and "Return to the front" for everything it does.
 * A press ahead of the front moves the front there. A press behind it looks back at that time, or at the mark under the
 * pointer, and a drag goes on looking back where the pointer is; it never moves the front back. While looking back the
 * tape is the tall one, with a flag at the view and a flag at the front.
 */
export function Tape({ model, marks, front, view, onJump, onLook }: Props) {
  const ref = useRef<HTMLDivElement>(null);
  const viewFlag = useRef<HTMLSpanElement>(null);
  const frontFlag = useRef<HTMLSpanElement>(null);
  const [width, setWidth] = useState(0);
  const [flagWidths, setFlagWidths] = useState<[number, number]>([0, 0]);
  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    setWidth(el.getBoundingClientRect().width);
    const watch = new ResizeObserver(() => setWidth(el.getBoundingClientRect().width));
    watch.observe(el);
    return () => watch.disconnect();
  }, []);

  const total = model.run.duration_s;
  const looking = view !== null && view < front;
  const sorted = [...marks].sort((a, b) => a.at - b.at);
  const places = fanOut(sorted.map((m) => (m.at / total) * 100), width);
  const labels = axisLabels(model.run.start, total);
  const here = pct((front / total) * 100);
  const there = looking ? pct((view / total) * 100) : null;
  const viewText = looking ? `Looking at ${clock(model, view)}` : "";
  const frontText = looking ? `Front ${clock(model, front)}` : "";

  // the flags are measured, so that two flags that would overlap are moved apart
  useLayoutEffect(() => {
    if (!looking) return;
    const a = viewFlag.current?.offsetWidth ?? 0, b = frontFlag.current?.offsetWidth ?? 0;
    setFlagWidths((w) => (w[0] === a && w[1] === b ? w : [a, b]));
  }, [looking, viewText, frontText]);
  const shifts: [Shift, Shift] = looking
    ? flagShifts((view / total) * width, (front / total) * width, flagWidths[0], flagWidths[1], width)
    : ["centre", "centre"];

  const press = usePress({ total, front, markTimes: new Map(sorted.map((m) => [m.card, m.at])), onJump, onLook });

  const markTop = (m: TimelineMark) => (looking ? 22 : 0) + (m.shape === "diamond" ? 2 : 4);
  return (
    <div aria-hidden="true" className={`tape${looking ? " tall" : ""}`} ref={ref} {...press}>
      {looking && (
        <>
          <span className="flag" ref={viewFlag} style={{ left: there!, transform: SHIFT_TRANSFORM[shifts[0]] }}>{viewText}</span>
          <span className="flag" ref={frontFlag} style={{ left: here, transform: SHIFT_TRANSFORM[shifts[1]] }}>{frontText}</span>
        </>
      )}
      <span className="base"></span>
      <span className="done" style={{ width: here }}></span>
      {sorted.map((m, i) => (
        <span key={m.card} className="mk" data-card={m.card} style={{ left: pct(places[i]), top: markTop(m) }}><Shape shape={m.shape} /></span>
      ))}
      {looking && <span className="now look" style={{ left: there!, top: 18, bottom: 18 }}></span>}
      <span className="now" style={{ left: here, top: looking ? 18 : 0, bottom: 18 }}></span>
      <span className="axis" style={{ top: looking ? 48 : 26 }}>
        <AxisSpans labels={labels} />
      </span>
    </div>
  );
}
