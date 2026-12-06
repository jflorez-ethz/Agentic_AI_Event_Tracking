import { tapeSentence } from "../state/stateAt";
import type { Lane, RunModel, ScreenState, TimelineMark } from "../state/types";

type Shape = TimelineMark["shape"];

/** The kinds of mark in the order a sentence lists them: the most urgent first. */
const ORDER: Shape[] = ["triangle", "diamond", "hollow", "ring", "dashed"];

function word(shape: Shape, siteRecords: boolean): string {
  switch (shape) {
    case "triangle": return "high";
    case "diamond": return "medium";
    case "hollow": return "being checked";
    case "ring": return siteRecords ? "explained by records" : "not confirmed by the agent";
    case "dashed": return "ahead";
  }
}

/** "CAM-01: 1 high." or "CAM-06: none." */
function part(lane: Lane, siteRecords: boolean): string {
  const kinds = ORDER
    .map((shape) => ({ shape, n: lane.marks.filter((m) => m.shape === shape).length }))
    .filter((k) => k.n > 0)
    .map((k) => `${k.n} ${word(k.shape, siteRecords)}`);
  return `${lane.camera}: ${kinds.length ? kinds.join(", ") : "none"}.`;
}

/** "CAM-06 is degraded and CAM-07 is not judged." */
function notes(lanes: Lane[]): string {
  const said = lanes
    .filter((l) => l.analysis !== "On")
    .map((l) => `${l.camera} is ${l.analysis === "Degraded" ? "degraded" : "not judged"}`);
  if (said.length <= 1) return said.join("");
  return `${said.slice(0, -1).join(", ")} and ${said[said.length - 1]}`;
}

/**
 * The sentence a screen reader gets for the unfolded bar: the tape's sentence, one part for each camera drawn from the
 * marks of its lane, and what the analysis is doing. `state.lanes` are the lanes that are drawn.
 */
export function lanesSentence(model: RunModel, state: ScreenState, front: number): string {
  const siteRecords = model.run.site_records;
  const parts = state.lanes.map((lane) => part(lane, siteRecords));
  const off = state.lanes.filter((l) => l.analysis !== "On");
  const ending = off.length === 0
    ? `Analysis is on for all ${state.lanes.length} cameras.`
    : `${notes(state.lanes)}. Analysis is on for the other ${state.lanes.length - off.length} cameras.`;
  return [tapeSentence(model, state, false, front), ...parts, ending].join(" ");
}
