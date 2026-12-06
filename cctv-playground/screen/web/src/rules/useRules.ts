import { useCallback, useEffect, useRef, useState } from "react";
import { ApiError, addWish as sendWish, dropRule, getRules, resetRules, saveRule, suggestRule } from "../api";
import { toIso } from "../state/time";
import type { RunModel } from "../state/types";
import type { Overview, Rule, RuleChanged } from "./types";

const NOT_ANSWERING = "The local server is not answering.";

/** A change the server refused or could not make: what the box says, and the call again. */
export interface Failure {
  title: string;
  sentence: string;
  retry: () => void;
}

export interface RulesHook {
  overview: Overview | null;
  /** The sentence when the rules could not be read. */
  unread: string | null;
  failure: Failure | null;
  clearFailure(): void;
  /** Write a rule into the working copy. `title` is the bold words of the box that shows a failure. Resolves to whether it was written. */
  save(rule: Rule | Partial<Rule>, title: string, fromAlert?: string): Promise<boolean>;
  /** Save a rule of the assistant as a draft. Resolves to the id it was saved under (a taken id is given the next free one), or null when it failed. */
  adopt(rule: Rule, title: string): Promise<string | null>;
  /** Make a draft from a card's own alert. Resolves to the draft, or to the sentence of the server when it refused. */
  suggest(card: string): Promise<{ rule: Rule } | { refused: string }>;
  drop(id: string): Promise<boolean>;
  reset(): Promise<boolean>;
  wish(text: string, needs: "perception" | "zones"): Promise<string | null>;
  reload(): void;
}

export const sentenceOf = (err: unknown): string => (err instanceof ApiError ? err.message : NOT_ANSWERING);

/**
 * The rules of one run, as the server's working copy holds them. A change goes through the session's queue at the replay
 * front of the moment it is sent, and when it wrote a line of the log the session is loaded again, so the model is built
 * with the new rule (alerts already in the inbox do not change).
 */
export function useRules(
  model: RunModel,
  front: () => number,
  queue: <T,>(job: () => Promise<T>) => Promise<T>,
  written: () => void,
): RulesHook {
  const run = model.run.id;
  const [found, setOverview] = useState<Overview | null>(null);
  const overview = found && found.run === run ? found : null;   // the rules of another run are never shown for this one
  const [unread, setUnread] = useState<string | null>(null);
  const [failure, setFailure] = useState<Failure | null>(null);
  const modelNow = useRef(model);
  modelNow.current = model;

  const load = useCallback(async () => {
    try {
      setOverview(await getRules(run));
      setUnread(null);
    } catch (err) {
      setUnread(sentenceOf(err));
    }
  }, [run]);
  useEffect(() => { void load(); }, [load]);

  const clearFailure = useCallback(() => setFailure(null), []);
  /** The answer of the change, or null when it failed (the failure box says why). */
  const change = useCallback(async (title: string, call: (replayTime: string) => Promise<RuleChanged>): Promise<RuleChanged | null> => {
    setFailure(null);
    try {
      const answer = await queue(() => call(toIso(modelNow.current, front())));
      setOverview(answer.rules);
      if (answer.events.length > 0) written();
      return answer;
    } catch (err) {
      setFailure({ title, sentence: sentenceOf(err), retry: () => { void change(title, call); } });
      return null;
    }
  }, [queue, front, written]);

  const save = useCallback(async (rule: Rule | Partial<Rule>, title: string, fromAlert?: string) =>
    (await change(title, (at) => saveRule(run, rule, at, fromAlert))) !== null, [change, run]);
  const adopt = useCallback(async (rule: Rule, title: string): Promise<string | null> => {
    const answer = await change(title, (at) => saveRule(run, rule, at));
    if (!answer) return null;
    return answer.events.find((e) => e.type === "rule_created")?.rule_id ?? rule.id;
  }, [change, run]);
  const drop = useCallback(async (id: string) => (await change("The change was not saved.", (at) => dropRule(run, id, at))) !== null, [change, run]);
  const reset = useCallback(async () => (await change("The change was not saved.", (at) => resetRules(run, at))) !== null, [change, run]);
  const suggest = useCallback(async (card: string): Promise<{ rule: Rule } | { refused: string }> => {
    try {
      const answer = await queue(() => suggestRule(run, card, toIso(modelNow.current, front())));
      setOverview(answer.rules);
      if (answer.events.length > 0) written();
      return { rule: answer.rule };
    } catch (err) {
      return { refused: sentenceOf(err) };
    }
  }, [queue, front, written, run]);
  const wish = useCallback(async (text: string, needs: "perception" | "zones") => {
    try {
      setOverview((await sendWish(run, text, needs)).rules);
      return null;
    } catch (err) {
      return sentenceOf(err);
    }
  }, [run]);

  return { overview, unread, failure, clearFailure, save, adopt, suggest, drop, reset, wish, reload: () => { void load(); } };
}
