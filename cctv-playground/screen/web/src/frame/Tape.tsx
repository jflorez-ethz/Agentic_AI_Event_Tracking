import { useEffect, useRef, useState } from "react";
import type { RunModel, TimelineMark } from "../state/types";
import { axisLabels } from "./axis";
import { fanOut } from "./fan";

interface Props { model: RunModel; marks: TimelineMark[]; front: number }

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

/** The folded tape: base line, the done line, the marks, the now line and the axis. It is hidden from screen readers; the bar has a sentence. */
export function Tape({ model, marks, front }: Props) {
  const ref = useRef<HTMLDivElement>(null);
  const [width, setWidth] = useState(0);
  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    setWidth(el.getBoundingClientRect().width);
    const watch = new ResizeObserver(() => setWidth(el.getBoundingClientRect().width));
    watch.observe(el);
    return () => watch.disconnect();
  }, []);

  const total = model.run.duration_s;
  const sorted = [...marks].sort((a, b) => a.at - b.at);
  const places = fanOut(sorted.map((m) => (m.at / total) * 100), width);
  const labels = axisLabels(model.run.start, total);
  const last = labels.length - 1;
  const here = pct((front / total) * 100);

  return (
    <div aria-hidden="true" className="tape" ref={ref}>
      <span className="base"></span>
      <span className="done" style={{ width: here }}></span>
      {sorted.map((m, i) => (
        <span key={m.card} className="mk" style={{ left: pct(places[i]), top: m.shape === "diamond" ? 2 : 4 }}><Shape shape={m.shape} /></span>
      ))}
      <span className="now" style={{ left: here, top: 0, bottom: 18 }}></span>
      <span className="axis" style={{ top: 26 }}>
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
