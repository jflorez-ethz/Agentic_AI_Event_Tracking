import { useCallback, useEffect, useRef, useState } from "react";
import type { RunModel } from "../state/types";
import { advance } from "./advance";

export type Speed = 1 | 4 | 16;
const NEXT_SPEED: Record<Speed, Speed> = { 1: 4, 4: 16, 16: 1 };
const TICK_MS = 250;

export interface Replay {
  front: number;         // seconds since the run start; the furthest time reached
  view: number | null;   // set while looking back (step 7); null for now
  now: number;           // view ?? front: the time the screen shows
  playing: boolean;
  speed: Speed;
  play(): void;
  pause(): void;
  nextSpeed(): void;     // 1 -> 4 -> 16 -> 1
  jumpTo(s: number): void; // moves the front forward only; a smaller value is ignored
}

/**
 * The replay clock. It starts paused at 0 (or at `start.t`). While playing, the front grows by the wall seconds
 * that passed times the speed, checked every 250 ms and shown as a whole second. It stops at the end of the run.
 * A new run id resets it.
 */
export function useReplay(model: RunModel | null, start?: { t?: number; paused?: boolean }): Replay {
  const runId = model?.run.id ?? null;
  const duration = model?.run.duration_s ?? 0;
  const first = Math.min(Math.max(start?.t ?? 0, 0), duration);

  const exact = useRef(first);              // the front with its fraction; the state holds the whole second
  const seen = useRef<string | null>(runId); // the run the front belongs to
  const [front, setFront] = useState(Math.floor(first));
  const [playing, setPlaying] = useState(start?.paused === false && first < duration);
  const [speed, setSpeed] = useState<Speed>(1);
  const [view] = useState<number | null>(null);

  // another run: start again at 0 (the first run of the page starts where the address says)
  useEffect(() => {
    if (runId === seen.current) return;
    const firstRun = seen.current === null;
    seen.current = runId;
    exact.current = firstRun ? first : 0;
    setFront(Math.floor(exact.current));
    setPlaying(false);
    setSpeed(1);
  }, [runId, first]);

  useEffect(() => {
    if (!playing) return;
    let last = performance.now();
    const timer = window.setInterval(() => {
      const at = performance.now();
      exact.current = advance(exact.current, at - last, speed, duration);
      last = at;
      setFront(Math.floor(exact.current));
      if (exact.current >= duration) setPlaying(false);
    }, TICK_MS);
    return () => window.clearInterval(timer);
  }, [playing, speed, duration]);

  const play = useCallback(() => { if (exact.current < duration) setPlaying(true); }, [duration]);
  const pause = useCallback(() => setPlaying(false), []);
  const nextSpeed = useCallback(() => setSpeed((s) => NEXT_SPEED[s]), []);
  const jumpTo = useCallback((s: number) => {
    if (!(s > exact.current)) return;
    exact.current = Math.min(s, duration);
    setFront(Math.floor(exact.current));
    if (exact.current >= duration) setPlaying(false);
  }, [duration]);

  return { front, view, now: view ?? front, playing, speed, play, pause, nextSpeed, jumpTo };
}
