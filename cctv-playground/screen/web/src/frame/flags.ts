/** The second of the run under a place on the tape: `x` is the pointer, `left` and `width` are the tape's box. */
export function timeAt(x: number, left: number, width: number, total: number): number {
  if (width <= 0) return 0;
  return Math.min(total, Math.max(0, Math.floor(((x - left) / width) * total)));
}

/** Where a flag sits against its line: centred on it, to its left (it ends at the line) or to its right (it starts there). */
export type Shift = "centre" | "left" | "right";

const GAP = 8;

/**
 * The two flags of the tape while looking back. Each is centred on its line, unless that would cross an edge of the tape.
 * When the two would then overlap (closer than their widths), the first goes to the left of its line and the second to the right.
 * All numbers are pixels along the tape.
 */
export function flagShifts(view: number, front: number, widthView: number, widthFront: number, tape: number): [Shift, Shift] {
  if (tape <= 0 || widthView <= 0 || widthFront <= 0) return ["centre", "centre"];
  const edge = (at: number, width: number): Shift => (at - width / 2 < 0 ? "right" : at + width / 2 > tape ? "left" : "centre");
  const box = (at: number, width: number, shift: Shift) => (shift === "centre" ? [at - width / 2, at + width / 2] : shift === "left" ? [at - width, at] : [at, at + width]);
  const first = edge(view, widthView), second = edge(front, widthFront);
  const [a0, a1] = box(view, widthView, first), [b0, b1] = box(front, widthFront, second);
  const apart = b0 - a1 >= GAP || a0 - b1 >= GAP;
  return apart ? [first, second] : ["left", "right"];
}
