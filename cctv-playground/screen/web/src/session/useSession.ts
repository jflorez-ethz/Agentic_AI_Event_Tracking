import { useCallback, useEffect, useRef, useState } from "react";
import {
  ApiError, ServerDown, closeCard, draftReport, getSession, getSettings, postEvent, reportFront as sendFront, resetSession, setOnShift, startSession,
  type CloseWhat, type ReportDraft, type SessionAnswer, type SettingsAnswer, type Written,
} from "../api";
import { mergeWritten } from "./merge";
import { toIso, toS } from "../state/time";
import type { RunModel, SessionEvent } from "../state/types";

const NOT_ANSWERING = "The local server is not answering.";
const NO_EVENTS: SessionEvent[] = [];
const frontOf = (answer: SessionAnswer) => (answer.front ? toS(answer.model, answer.front) : -1);

export interface SessionHook {
  settings: SettingsAnswer | null;
  model: RunModel | null;
  events: SessionEvent[];
  started: boolean;
  onShift: string | null;
  front: number | null;            // the server's front, in seconds since the run start
  error: string | null;            // the sentence of the last refused call
  down: boolean;                   // the server did not answer; false again after any call that works
  /** Start the shift. Resolves to null when it started, else to the sentence to show under the field. */
  start(name: string): Promise<string | null>;
  /** Change the name on shift, at the front `s` (the server's front when not given). Same answer as start. */
  setName(name: string, s?: number): Promise<string | null>;
  /** Tell the server how far the replay has got. Nothing happens while the shift has not started. */
  reportFront(s: number): void;
  /** Write opened or acknowledged for a card at the front `s`. Nothing happens while the shift has not started. */
  log(type: "opened" | "acknowledged", card: string, s: number): void;
  /**
   * Close a card (or answer an explained one) at the front `s`, through the same queue as the other calls.
   * Resolves to null when it was written, else to the server's sentence, which the form shows.
   */
  close(card: string, what: CloseWhat, reason: string, note: string, s: number): Promise<string | null>;
  /**
   * Ask a model to write the report text of a card, through the same queue as the other calls. The lines the server wrote
   * for it (`report_drafted`) join the session's lines. Rejects with the server's sentence when it was refused.
   */
  draft(card: string): Promise<ReportDraft>;
  /** Delete the session of this run and start a new one with the same name. Resolves to null when it was done, else to the sentence. */
  reset(): Promise<string | null>;
  reload(): void;
  clearError(): void;
  /** Run a call of the rules through the same queue as the lines of the log, so a rule change keeps its place in the log. */
  queue<T>(job: () => Promise<T>): Promise<T>;
}

/**
 * The session of the current run: the run model, the lines the server wrote, the name and the front.
 * Calls to the server go one at a time in the order they were asked, so lines reach the log in order.
 */
export function useSession(wantedRun: string | null): SessionHook {
  const [settings, setSettings] = useState<SettingsAnswer | null>(null);
  const [session, setSession] = useState<SessionAnswer | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [down, setDown] = useState(false);

  const latest = useRef<SessionAnswer | null>(null);
  latest.current = session;
  const kept = useRef<SettingsAnswer | null>(null);   // the settings of the first load, kept
  const chain = useRef<Promise<unknown>>(Promise.resolve());
  const known = useRef(-1);                            // the front the server confirmed, in seconds
  const asked = useRef(-1);                            // the furthest front asked of the server
  const waiting = useRef<number | null>(null);         // a front report that is queued and has not started: its time

  const enqueue = useCallback(<T,>(job: () => Promise<T>): Promise<T> => {
    const next = chain.current.then(job);
    chain.current = next.catch(() => undefined);
    return next;
  }, []);

  /** What a failed call means: the server is down, or it refused with a sentence. Returns the sentence. */
  const failed = useCallback((err: unknown, showBand: boolean): string => {
    if (err instanceof ApiError) {
      if (showBand) setError(err.message);
      return err.message;
    }
    setDown(true);
    return err instanceof ServerDown ? err.message : NOT_ANSWERING;
  }, []);

  /** Take the lines a call wrote into the session of `run`. After a switch to another run, the answer of a call for the run that was left is dropped. */
  const merge = useCallback((answer: Written, run: string) => {
    setDown(false);
    if (latest.current?.run !== run) return;
    if (answer.front) known.current = Math.max(known.current, toS(latest.current.model, answer.front));
    setSession((s) => (s && s.run === run ? mergeWritten(s, answer) : s));
  }, []);

  const load = useCallback(async () => {
    try {
      const found = kept.current ?? await getSettings();
      kept.current = found;
      setSettings(found);
      const run = wantedRun ?? (found.runs.find((r) => r.default) ?? found.runs[0])?.id;
      const answer = await getSession(run);
      known.current = asked.current = frontOf(answer);
      waiting.current = null;
      setSession(answer);
      setDown(false);
    } catch (err) {
      failed(err, true);
    }
  }, [wantedRun, failed]);

  useEffect(() => { void enqueue(load); }, [enqueue, load]);

  const reload = useCallback(() => { void enqueue(load); }, [enqueue, load]);
  const clearError = useCallback(() => setError(null), []);

  const start = useCallback((name: string) => enqueue(async () => {
    const run = latest.current?.run;
    if (!run) return NOT_ANSWERING;
    try {
      const answer = await startSession(run, name);
      known.current = asked.current = frontOf(answer);
      setSession(answer);
      setDown(false);
      return null;
    } catch (err) {
      return failed(err, false);
    }
  }), [enqueue, failed]);

  const setName = useCallback((name: string, s?: number) => enqueue(async () => {
    const current = latest.current;
    if (!current) return NOT_ANSWERING;
    const at = s ?? (current.front ? toS(current.model, current.front) : 0);
    try {
      const answer = await setOnShift(current.run, name, toIso(current.model, at));
      asked.current = Math.max(asked.current, at);
      merge(answer, current.run);
      return null;
    } catch (err) {
      return failed(err, false);
    }
  }), [enqueue, failed, merge]);

  const reportFront = useCallback((s: number) => {
    const current = latest.current;
    if (!current?.started || s <= asked.current) return;
    asked.current = s;
    if (waiting.current !== null) { waiting.current = s; return; }   // the report that is waiting will carry this time
    waiting.current = s;
    void enqueue(async () => {
      const at = waiting.current ?? s;
      waiting.current = null;
      try {
        merge(await sendFront(current.run, toIso(current.model, at)), current.run);
      } catch (err) {
        asked.current = known.current;
        failed(err, true);
      }
    });
  }, [enqueue, failed, merge]);

  const log = useCallback((type: "opened" | "acknowledged", card: string, s: number) => {
    const current = latest.current;
    if (!current?.started) return;
    asked.current = Math.max(asked.current, s);
    void enqueue(async () => {
      try {
        merge(await postEvent(current.run, type, card, toIso(current.model, s)), current.run);
      } catch (err) {
        asked.current = known.current;
        failed(err, true);
      }
    });
  }, [enqueue, failed, merge]);

  const close = useCallback((card: string, what: CloseWhat, reason: string, note: string, s: number) => enqueue(async () => {
    const current = latest.current;
    if (!current?.started) return "Start the shift first.";
    try {
      const answer = await closeCard(current.run, card, what, reason, note, toIso(current.model, s));
      asked.current = Math.max(asked.current, s);
      merge(answer, current.run);
      return null;
    } catch (err) {
      return failed(err, false);
    }
  }), [enqueue, failed, merge]);

  const draft = useCallback((card: string) => enqueue(async () => {
    const current = latest.current;
    if (!current) throw new Error(NOT_ANSWERING);
    const answer = await draftReport(current.run, card);
    merge({ front: answer.front ?? null, events: answer.events ?? [] }, current.run);   // an answer without session lines changes nothing
    return answer;
  }), [enqueue, merge]);

  const reset = useCallback(() => enqueue(async () => {
    const current = latest.current;
    if (!current) return NOT_ANSWERING;
    try {
      const answer = await resetSession(current.run);
      known.current = asked.current = frontOf(answer);
      waiting.current = null;
      setSession(answer);
      setDown(false);
      return null;
    } catch (err) {
      return failed(err, false);
    }
  }), [enqueue, failed]);

  return {
    settings, model: session?.model ?? null, events: session?.events ?? NO_EVENTS, started: session?.started ?? false,
    onShift: session?.on_shift ?? null, front: session && session.front ? toS(session.model, session.front) : null,
    error, down, start, setName, reportFront, log, close, draft, reset, reload, clearError, queue: enqueue,
  };
}
