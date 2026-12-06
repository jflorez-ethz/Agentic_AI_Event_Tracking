import { useCallback, useEffect, useRef, useState } from "react";
import type { RunModel } from "../state/types";
import { advance } from "./advance";
import { lookTarget, previousAlertAt } from "./looking";

export type Speed = 1 | 4 | 16;
const NEXT_SPEED: Record<Speed, Speed> = { 1: 4, 4: 16, 16: 1 };
const TICK_MS = 250;

export interface Replay {
  front: number;         // seconds since the run start; the furthest time reached. It never moves back.
  view: number | null;   // an earlier time the guard is looking at, or null
  now: number;           // view ?? front: the time the screen shows
  playing: boolean;
  speed: Speed;
  play(): void;          // while looking back it returns to the front first
  pause(): void;
  nextSpeed(): void;     // 1 -> 4 -> 16 -> 1
  setSpeed(speed: Speed): void; // one of the three, from the speed group of the unfolded bar
  jumpTo(s: number): void; // moves the front forward only (a smaller value is ignored) and ends a look
  lookAt(s: number): void; // looks at `s` when it is before the front, and pauses; at or after the front it is returnToFront()
  returnToFront(): void;   // ends a look; the replay stays as it was (paused)
  previousAlert(): void;   // looks at the first appearance of the card before the time now shown; nothing when there is none
  restart(): void;         // the front goes back to the run start, no look, playing: only for a new session
}

/**
 * The replay clock. It starts paused at 0 (or at `start.t`). While playing, the front grows by the wall seconds
 * that passed times the speed, checked every 250 ms and shown as a whole second. It stops at the end of the run.
 * A new run id resets it to `start.t`, paused. `start.look` starts a look back at that time when it is before the front.
 */
export function useReplay(model: RunModel | null, start?: { t?: number; paused?: boolean; look?: number | null }): Replay {
  const runId = model?.run.id ?? null;
  const duration = model?.run.duration_s ?? 0;
  const first = Math.min(Math.max(start?.t ?? 0, 0), duration);
  const look = start?.look ?? null;

  const exact = useRef(first);              // the front with its fraction; the state holds the whole second
  const [front, setFront] = useState(Math.floor(first));
  const [playing, setPlaying] = useState(start?.paused === false && first < duration);
  const [speed, chooseSpeed] = useState<Speed>(1);
  const [view, setView] = useState<number | null>(null);
  const viewNow = useRef(view);
  viewNow.current = view;
  const modelNow = useRef(model);
  modelNow.current = model;

  // another run: the replay starts again where `start` says (the front of that run's session), paused, with no look.
  // This is done while drawing, so the screen never shows the new run at the old run's time.
  const [seenRun, setSeenRun] = useState<string | null>(runId);
  if (runId !== seenRun) {
    setSeenRun(runId);
    exact.current = first;
    setFront(Math.floor(first));
    setView(look !== null ? lookTarget(first, look) : null);
    setPlaying(false);
    chooseSpeed(1);
  }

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

  const play = useCallback(() => {
    if (exact.current >= duration) return;
    setView(null);
    setPlaying(true);
  }, [duration]);
  const pause = useCallback(() => setPlaying(false), []);
  const nextSpeed = useCallback(() => chooseSpeed((s) => NEXT_SPEED[s]), []);
  const jumpTo = useCallback((s: number) => {
    if (!(s > exact.current)) return;
    exact.current = Math.min(s, duration);
    setFront(Math.floor(exact.current));
    setView(null);
    if (exact.current >= duration) setPlaying(false);
  }, [duration]);
  const lookAt = useCallback((s: number) => {
    const target = lookTarget(exact.current, s);
    if (target !== null) setPlaying(false);   // looking back pauses; the front stays where it is
    setView(target);
  }, []);
  const returnToFront = useCallback(() => setView(null), []);
  const previousAlert = useCallback(() => {
    const m = modelNow.current;
    if (!m) return;
    const at = previousAlertAt(m, viewNow.current ?? Math.floor(exact.current));
    if (at !== null) lookAt(at);
  }, [lookAt]);
  const restart = useCallback(() => {
    exact.current = 0;
    setFront(0);
    setView(null);
    setPlaying(duration > 0);
  }, [duration]);

  return { front, view, now: view ?? front, playing, speed, play, pause, nextSpeed, setSpeed: chooseSpeed, jumpTo, lookAt, returnToFront, previousAlert, restart };
}
