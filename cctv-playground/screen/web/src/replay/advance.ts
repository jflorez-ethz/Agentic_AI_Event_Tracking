/** The front after `wallMs` of real time at `speed` times: it grows by the wall seconds times the speed and stops at the end of the run. */
export function advance(front: number, wallMs: number, speed: number, duration: number): number {
  if (front >= duration) return duration;
  return Math.min(duration, front + (Math.max(0, wallMs) / 1000) * speed);
}
