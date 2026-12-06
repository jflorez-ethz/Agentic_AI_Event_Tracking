import { useCallback, useEffect, useRef, useState } from "react";
import { askAssistant, getAssistantExample } from "../api";
import { toIso } from "../state/time";
import type { RunModel } from "../state/types";
import type { AssistantExample, AssistantTurn, Proposal, WishAsk } from "./types";
import { sentenceOf, type RulesHook } from "./useRules";

/** A wish the assistant asked to note: still asked, noted by the person, or not noted because the server refused. */
export interface WishView extends WishAsk {
  state: "ask" | "noted";
  trouble: string | null;
}

export interface AssistantHook {
  text: string;
  setText(text: string): void;
  turns: AssistantTurn[];
  /** The drafts of the last answer that the person has neither used nor dropped. */
  proposals: Proposal[];
  wishes: WishView[];
  running: boolean;
  /** The sentence of the server when the last call failed. The text is kept. */
  failure: string | null;
  example: AssistantExample | null;
  /** Send the text to the assistant: a model call, about half a cent. Does nothing while the text is empty, a call runs, or the replay looks back. */
  ask(): void;
  /** Drop the answer of the call that runs. The text stays. */
  stop(): void;
  dropProposal(index: number): void;
  /** Save a proposal as a draft. Resolves to its id, or null when it was not saved. */
  use(index: number): Promise<string | null>;
  noteWish(index: number): Promise<void>;
  dropWish(index: number): void;
  /** The next time the text area is drawn, the focus goes to it (the link on the Wishes view asks for this). */
  focusNext(): void;
  focusWanted: { current: boolean };
}

/**
 * The conversation with the rules assistant, kept while the rules views are open. A call goes to the server directly, not through
 * the session's queue: it writes no line of the log. `sessionKey` changes when the session starts again; the conversation then
 * starts again too, as the server's does.
 */
export function useAssistant(model: RunModel, front: () => number, looking: boolean, rules: RulesHook, sessionKey: string): AssistantHook {
  const run = model.run.id;
  const [text, setText] = useState("");
  const [turns, setTurns] = useState<AssistantTurn[]>([]);
  const [proposals, setProposals] = useState<Proposal[]>([]);
  const [wishes, setWishes] = useState<WishView[]>([]);
  const [running, setRunning] = useState(false);
  const [failure, setFailure] = useState<string | null>(null);
  const [example, setExample] = useState<AssistantExample | null>(null);
  const call = useRef<AbortController | null>(null);
  const focusWanted = useRef(false);
  const now = useRef({ model, text, looking, rules, proposals, wishes });
  now.current = { model, text, looking, rules, proposals, wishes };

  useEffect(() => {
    let live = true;
    getAssistantExample().then((found) => { if (live) setExample(found); }, () => { if (live) setExample(null); });
    return () => { live = false; };
  }, []);

  // a new session or another run is a new conversation; leaving the rules views drops the answer of a call that runs
  useEffect(() => {
    return () => {
      call.current?.abort();
      call.current = null;
      setRunning(false);
      setText("");
      setTurns([]);
      setProposals([]);
      setWishes([]);
      setFailure(null);
    };
  }, [run, sessionKey]);

  const stop = useCallback(() => {
    call.current?.abort();
    call.current = null;
    setRunning(false);
  }, []);

  const ask = useCallback(() => {
    const words = now.current.text.trim();
    if (!words || call.current || now.current.looking) return;
    const mine = new AbortController();
    call.current = mine;
    setRunning(true);
    setFailure(null);
    askAssistant(run, words, toIso(now.current.model, front()), mine.signal).then(
      (answer) => {
        if (mine.signal.aborted) return;
        setTurns(answer.turns);
        setProposals(answer.proposals);
        setWishes(answer.wishes.map((wish) => ({ ...wish, state: "ask", trouble: null })));
        setText("");
      },
      (err: unknown) => { if (!mine.signal.aborted) setFailure(sentenceOf(err)); },
    ).finally(() => {
      if (call.current === mine) { call.current = null; setRunning(false); }
    });
  }, [run, front]);

  const dropProposal = useCallback((index: number) => setProposals((all) => all.filter((_, i) => i !== index)), []);

  const use = useCallback(async (index: number): Promise<string | null> => {
    const { proposals: all, rules: kept } = now.current;
    const proposal = all[index];
    if (!proposal) return null;
    // an id the working copy already has belongs to another rule: the server gives this draft the next free one
    const taken = kept.overview?.rules.some((r) => r.rule.id === proposal.rule.id) ?? false;
    const id = await kept.adopt(taken ? { ...proposal.rule, id: null } : proposal.rule, "The draft was not saved.");
    if (id !== null) setProposals((rest) => rest.filter((p) => p !== proposal));
    return id;
  }, []);

  const noteWish = useCallback(async (index: number) => {
    const wish = now.current.wishes[index];
    if (!wish || wish.state !== "ask") return;
    const trouble = await now.current.rules.wish(wish.text, wish.needs);
    setWishes((all) => all.map((w) => (w === wish ? { ...w, state: trouble === null ? "noted" : "ask", trouble } : w)));
  }, []);
  const dropWish = useCallback((index: number) => setWishes((all) => all.filter((_, i) => i !== index)), []);
  const focusNext = useCallback(() => { focusWanted.current = true; }, []);

  return { text, setText, turns, proposals, wishes, running, failure, example, ask, stop, dropProposal, use, noteWish, dropWish, focusNext, focusWanted };
}
