/**
 * How the video of a camera tile follows the replay clock (addition 1, item 6). One call looks at one video and the
 * time it should show, and sets what is off. It is called for every tile a few times a second, and when the replay changes.
 *
 * - Paused, looking back, or a jump: the video is paused on the picture of the clock's time.
 * - Playing: the video plays at the replay's speed. When it is more than a quarter second off it is moved, so it stays
 *   within half a second of the clock.
 * - At 4 or 16 times, when the browser refuses that speed, or the video is still more than half a second off three times
 *   after its first second, smooth playback is not possible here: the video is paused and moved to the clock's time at
 *   each call (in steps), and the tile says so. A new speed, a pause or a play tries smooth playback again.
 * - Before the camera's recording starts, or after it ends, the video waits on its first or last picture.
 */

/** What the sync reads and sets of a video: a browser video has all of it. */
export interface Player {
  currentTime: number;
  playbackRate: number;
  readonly paused: boolean;
  readonly duration: number;
  readonly seeking: boolean;
  readonly readyState: number;
  play(): Promise<void> | void;
  pause(): void;
}

/** at: the second of the video the clock is at (the clock less the recording's start). */
export interface Want { at: number; playing: boolean; speed: number }

export interface Memo {
  mode: "smooth" | "steps";
  misses: number;          // checks at which the video was still more than half a second off, after its first second
  speed: number; playing: boolean;
  since: number;           // when this speed and play state began (ms)
  seekAt: number;          // when the video was last moved while playing (ms)
}

export type Note = "before" | "after" | "steps" | null;

export const fresh = (): Memo => ({ mode: "smooth", misses: 0, speed: 0, playing: false, since: 0, seekAt: -Infinity });

const STILL = 0.04;     // paused: closer than this is the same picture
const CORRECT = 0.25;   // playing: further off than this is moved
const OFF = 0.5;        // the most a tile may be off the clock
const WARM_MS = 1000;   // after a start, a speed change or a jump, the first second does not count against smooth playback
const GAP_MS = 300;     // a moved video gets this long to settle before it is moved again
const MISSES = 3;

export function syncOne(p: Player, want: Want, memo: Memo, now: number): { memo: Memo; note: Note } {
  const m: Memo = memo.speed !== want.speed || memo.playing !== want.playing
    ? { ...fresh(), speed: want.speed, playing: want.playing, since: now }
    : { ...memo };
  if (p.readyState < 1 || !Number.isFinite(p.duration) || p.duration <= 0) return { memo: m, note: null };
  const end = Math.max(0, p.duration - 0.05);
  const hold = (t: number) => {
    if (!p.paused) p.pause();
    if (!p.seeking && Math.abs(p.currentTime - t) > STILL) p.currentTime = t;
  };
  if (want.at < 0) { hold(0); return { memo: m, note: "before" }; }
  if (want.at >= end) { hold(end); return { memo: m, note: "after" }; }
  if (!want.playing) { hold(want.at); return { memo: m, note: null }; }

  if (m.mode === "smooth" && p.playbackRate !== want.speed) {
    try { p.playbackRate = want.speed; } catch { m.mode = "steps"; }
  }
  if (m.mode === "steps") { hold(want.at); return { memo: m, note: "steps" }; }

  if (p.paused) {
    const started = p.play();
    if (started && typeof started.catch === "function") started.catch(() => undefined);
  }
  const off = Math.abs(p.currentTime - want.at);
  if (off > CORRECT && !p.seeking && now - m.seekAt >= GAP_MS) {
    if (want.speed > 1 && off > OFF && now - m.since >= WARM_MS) {
      m.misses += 1;
      if (m.misses >= MISSES) { m.mode = "steps"; hold(want.at); return { memo: m, note: "steps" }; }
    }
    // a little ahead, for the time the move itself takes at this speed
    p.currentTime = Math.min(end, want.at + Math.min(0.5, 0.05 * want.speed));
    m.seekAt = now;
  }
  return { memo: m, note: null };
}
