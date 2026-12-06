import { useEffect, useRef, useState } from "react";
import type { Lane, RunModel, ScreenState } from "../state/types";
import { axisLabels } from "./axis";
import { AxisSpans } from "./AxisSpans";
import { fanOut } from "./fan";
import { lanesSentence } from "./lanesWords";
import { pct } from "./pct";
import { Shape } from "./Shape";
import { usePress } from "./usePress";

interface Press {
  total: number;
  front: number;
  onJump: (s: number) => void;
  onLook: (s: number) => void;
}

/** One camera: its name and area, the track with what happened on it, and what the analysis is doing. */
function LaneRow({ lane, total, front, onJump, onLook }: { lane: Lane } & Press) {
  const ref = useRef<HTMLSpanElement>(null);
  const [width, setWidth] = useState(0);
  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    setWidth(el.getBoundingClientRect().width);
    const watch = new ResizeObserver(() => setWidth(el.getBoundingClientRect().width));
    watch.observe(el);
    return () => watch.disconnect();
  }, []);
  const at = (s: number) => (s / total) * 100;
  const marks = [...lane.marks].sort((a, b) => a.at - b.at);
  const places = fanOut(marks.map((m) => at(m.at)), width);
  const press = usePress({ total, front, markTimes: new Map(marks.map((m) => [m.card, m.at])), onJump, onLook });
  return (
    <div className={`lane${lane.current ? " cur" : ""}`}>
      <span><strong>{lane.camera}</strong><span className="area"> {lane.area}</span></span>
      <span className="track" ref={ref} {...press}>
        {lane.gaps.map((g) => <span key={`gap${g.from}`} className="gap" style={{ left: pct(at(g.from)), width: pct(at(g.to - g.from)) }}></span>)}
        {lane.bars.map((b) => <span key={`bar${b.from}`} className={`bar${b.dashed ? " dashed" : ""}`} style={{ left: pct(at(b.from)), width: pct(at(b.to - b.from)) }}></span>)}
        {lane.leads.map((l) => <span key={`lead${l.from}`} className="lead" style={{ left: pct(at(l.from)), width: pct(at(l.to - l.from)) }}></span>)}
        {marks.map((m, i) => (
          <span key={m.card} className="mk" data-card={m.card} data-shape={m.shape} style={{ left: pct(places[i]), top: m.shape === "diamond" ? -1 : 1 }}>
            <Shape shape={m.shape} lane />
          </span>
        ))}
        {lane.ticks.map((x) => <span key={`tick${x}`} className="tick" style={{ left: pct(at(x)) }}></span>)}
      </span>
      <span className="an">{lane.analysis}</span>
    </div>
  );
}

interface Props extends Press {
  model: RunModel;
  /** The screen at the time shown: its words are the sentence's. */
  state: ScreenState;
  /** The screen at the front: its lanes are the ones drawn. */
  atFront: ScreenState;
  /** The time the guard is looking at, or null at the front. */
  view: number | null;
}

/**
 * The lanes of the unfolded replay bar: a row for each camera, and a last row that draws the now line over all of them
 * (and, while looking back, the dashed line at the view). They are hidden from screen readers; a sentence stands in
 * for them. A press or a drag on a lane does what it does on the folded tape.
 */
export function Lanes({ model, state, atFront, view, total, front, onJump, onLook }: Props) {
  const labels = axisLabels(model.run.start, total);
  const looking = view !== null && view < front;
  return (
    <div style={{ flex: "999 1 640px", minWidth: 0 }}>
      <p className="sr">{lanesSentence(model, { ...state, lanes: atFront.lanes, cameraNotes: atFront.cameraNotes }, front)}</p>
      <div aria-hidden="true" className="lanes">
        <div className="lane head">
          <span>Camera</span>
          <span className="axis"><AxisSpans labels={labels} /></span>
          <span className="an">Analysis</span>
        </div>
        {atFront.lanes.map((lane) => (
          <LaneRow key={lane.camera} lane={lane} total={total} front={front} onJump={onJump} onLook={onLook} />
        ))}
        <div className="lane play">
          <span></span>
          <span style={{ position: "relative", height: "100%" }}>
            {looking && <span className="now look" style={{ left: pct((view / total) * 100) }}></span>}
            <span className="now" style={{ left: pct((front / total) * 100) }}></span>
          </span>
          <span className="an"></span>
        </div>
      </div>
    </div>
  );
}
