import { useEffect, useLayoutEffect, useRef, useState } from "react";
import { clock } from "../state/time";
import type { RunModel, TimelineMark } from "../state/types";
import { axisLabels } from "./axis";
import { fanOut } from "./fan";
import { flagShifts, timeAt, type Shift } from "./flags";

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

const pct = (n: number) => `${Math.round(n * 10) / 10}%`;

/** The shape of one mark, with the colours of the tokens. */
function Shape({ shape }: { shape: TimelineMark["shape"] }) {
  switch (shape) {
    case "triangle":
      return <svg width="15" height="15" viewBox="0 0 12 12"><path d="M6 1l5.2 9.6H.8z" fill="var(--mark-high)" stroke="var(--mark-high-edge)" strokeWidth=".9" /></svg>;
    case "diamond":
      return <svg width="19" height="19" viewBox="0 0 12 12"><path d="M6 .8L11.2 6 6 11.2.8 6z" fill="var(--medium)" stroke="var(--med-text)" strokeWidth="1" /></svg>;
    case "ring":
      return <svg width="15" height="15" viewBox="0 0 14 14"><circle cx="7" cy="7" r="4.6" fill="var(--med-text)" stroke="var(--frame-text)" strokeWidth="2" /></svg>;
    case "hollow":
      return <svg width="15" height="15" viewBox="0 0 12 12"><path d="M6 1l5.2 9.6H.8z" fill="none" stroke="var(--mark-high-edge)" strokeWidth="1.3" /></svg>;
    case "dashed":
      return <svg width="15" height="15" viewBox="0 0 12 12"><path d="M6 1.6l4.6 8.4H1.4z" fill="none" stroke="var(--frame-sub)" strokeWidth="1.3" strokeDasharray="2 1.4" /></svg>;
  }
}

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
  const gesture = useRef<"back" | "ahead" | null>(null);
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
  const last = labels.length - 1;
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

  const markTimes = new Map(sorted.map((m) => [m.card, m.at]));
  const at = (e: React.PointerEvent) => {
    const box = ref.current!.getBoundingClientRect();
    return timeAt(e.clientX, box.left, box.width, total);
  };
  const apply = (s: number) => {
    if (gesture.current === "ahead") { if (s > front) onJump(s); }
    else onLook(s);
  };
  const onPointerDown = (e: React.PointerEvent) => {
    if (e.button !== 0 || !ref.current) return;
    const mark = e.target instanceof Element ? e.target.closest<HTMLElement>(".mk") : null;
    const markAt = mark?.dataset.card ? markTimes.get(mark.dataset.card) : undefined;
    const s = markAt ?? at(e);
    gesture.current = s > front ? "ahead" : "back";
    ref.current.setPointerCapture(e.pointerId);
    apply(s);
  };
  const onPointerMove = (e: React.PointerEvent) => { if (gesture.current && ref.current) apply(at(e)); };
  const onPointerEnd = (e: React.PointerEvent) => {
    gesture.current = null;
    if (ref.current?.hasPointerCapture(e.pointerId)) ref.current.releasePointerCapture(e.pointerId);
  };

  const markTop = (m: TimelineMark) => (looking ? 22 : 0) + (m.shape === "diamond" ? 2 : 4);
  return (
    <div aria-hidden="true" className={`tape${looking ? " tall" : ""}`} ref={ref}
      onPointerDown={onPointerDown} onPointerMove={onPointerMove} onPointerUp={onPointerEnd} onPointerCancel={onPointerEnd}>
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
        {labels.map((l, i) => (
          <span
            key={l.label}
            style={i === 0 ? { left: 0 } : i === last && l.pct === 100 ? { right: 0 } : { left: `${l.pct}%`, transform: "translateX(-50%)" }}
          >
            {l.label}
          </span>
        ))}
      </span>
    </div>
  );
}
