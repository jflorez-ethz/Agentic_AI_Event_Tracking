const EPS = 1e-9;

/**
 * Where to draw timeline marks so that none sits closer than `minPx` to the one before it.
 * `percents` are the places of the marks in time order, in percent of the tape; the answer is in the same unit.
 * A mark that is too close is moved to the right. When the row would run past the right edge, the run shifts left.
 */
export function fanOut(percents: number[], widthPx: number, minPx = 14): number[] {
  if (widthPx <= 0 || percents.length === 0) return [...percents];
  const gap = (minPx / widthPx) * 100;
  const out = [...percents];
  for (let i = 1; i < out.length; i++) {
    if (out[i] < out[i - 1] + gap - EPS) out[i] = out[i - 1] + gap;
  }
  const last = out.length - 1;
  if (out[last] > 100) out[last] = 100;
  for (let i = last - 1; i >= 0; i--) {
    if (out[i] > out[i + 1] - gap + EPS) out[i] = out[i + 1] - gap;
  }
  return out;
}
