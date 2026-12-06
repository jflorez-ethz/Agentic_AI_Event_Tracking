import { useCallback, useEffect, useRef, useState } from "react";
import { testRule } from "../api";
import type { RunModel } from "../state/types";
import { Dash, Tick } from "../ui/Icon";
import { WHY } from "../ui/Why";
import { StatusTag } from "./Pieces";
import { switched } from "./RulesList";
import { TestCard } from "./TestCard";
import { sentenceOf, type RulesHook } from "./useRules";
import type { Overview, Rule, TestAnswer } from "./types";

const MADE_BY: Record<Rule["source"], string> = {
  starter: "Starter rule.",
  user: "A person, with the form.",
  assistant: "The assistant, as a draft a person checked.",
};

const listed = (words: string[]) => (words.length > 1 ? `${words.slice(0, -1).join(", ")} and ${words[words.length - 1]}` : words.join(""));

interface Props {
  model: RunModel;
  overview: Overview;
  rule: Overview["rules"][number];
  rules: RulesHook;
  looking: boolean;
  onOpen: (card: string) => void;
  onAskDrop: () => void;
}

/** One line of "Records it checks": a tick and "Read", or a dash and what it is instead. */
function Check({ name, read, words, note }: { name: string; read: boolean; words: string; note?: string }) {
  return (
    <>
      <span><strong>{name}</strong></span>
      <span><span className="st">{read ? <Tick /> : <Dash />}<span>{words}</span></span>{note && <span className="note">{note}</span>}</span>
    </>
  );
}

/** The view at #/rules/R-001: the rule in plain words, the records it reads, and its test on the recorded alerts. */
export function RuleOpen({ model, overview, rule: row, rules, looking, onOpen, onAskDrop }: Props) {
  const { rule, plain } = row;
  const off = looking ? "true" : undefined;
  const run = model.run.id;
  const [answer, setAnswer] = useState<TestAnswer | null>(null);
  const [failed, setFailed] = useState<string | null>(null);
  const turn = useRef(0);

  const test = useCallback(() => {
    const mine = ++turn.current;
    setAnswer(null);
    setFailed(null);
    testRule(run, { only: rule.id as string }).then(
      (found) => { if (mine === turn.current) setAnswer(found); },
      (err) => { if (mine === turn.current) setFailed(sentenceOf(err)); },
    );
  }, [run, rule.id]);
  useEffect(() => { test(); return () => { turn.current++; }; }, [test]);

  const evidence = rule.evidence, badge = evidence.badge;
  return (
    <div className="split"><div className="wide">
      <section className="card" aria-labelledby="pw1">
        <div className="rhead"><h2 id="pw1">The rule in plain words</h2><StatusTag status={rule.status} word={row.status_word} /></div>
        <dl className="kv">
          <dt>What it does</dt><dd>{plain.does}</dd>
          <dt>Alerts</dt><dd>{plain.alerts}</dd>
          <dt>Where</dt><dd>{plain.where}</dd>
          {plain.only_when && <><dt>Only when</dt><dd>{plain.only_when}</dd></>}
          {plain.words && <><dt>Words on the card</dt><dd>&ldquo;{plain.words}&rdquo;</dd></>}
          <dt>Made by</dt><dd>{MADE_BY[rule.source]}</dd>
        </dl>
        <div className="btns" style={{ marginTop: 12 }}>
          {looking ? <button type="button" className="btn auto" aria-disabled="true" aria-describedby={WHY.looking}>Edit</button>
            : <a className="btn auto" href={`#/rules/${rule.id}/edit`}>Edit</a>}
          <button type="button" className="btn auto" aria-disabled={off} aria-describedby={looking ? WHY.looking : undefined}
            onClick={() => { if (!looking) { const change = switched(rule); void rules.save(change.rule, change.title); } }}>
            {rule.status === "active" ? "Switch off" : "Switch on"}
          </button>
          <button type="button" className="btn auto" aria-disabled={off} aria-describedby={looking ? WHY.looking : undefined} onClick={() => { if (!looking) onAskDrop(); }}>Drop</button>
        </div>
      </section>
      <section className="card" aria-labelledby="rc1"><h2 id="rc1">Records it checks</h2>
        <div className="tbl" style={{ gridTemplateColumns: "170px minmax(0,1fr)" }}>
          <Check name="Roster" read={evidence.roster} words={evidence.roster ? "Read" : "Not read by this rule"}
            note={evidence.roster ? "An entry for the camera's area at the time of the alert." : undefined} />
          <Check name="Badge log" read={badge !== null} words={badge ? "Read" : "Not read by this rule"}
            note={badge ? `A granted badge at ${listed(badge.doors)} in the ${badge.within_min} minutes before.` : undefined} />
          <Check name="Camera's person check" read={evidence.person_check !== null} words={evidence.person_check ? "Read" : "Not read by this rule"}
            note={evidence.person_check ? `The label must be ${evidence.person_check.replace("_", " ")}.` : undefined} />
          <Check name="Question for the video" read={rule.look !== null} words={rule.look ? "Read" : "None"}
            note={rule.look ? `${rule.look} The agent is still called.` : "The agent is not called."} />
        </div>
      </section>
    </div><div className="side" style={{ flexBasis: 560 }}>
      <TestCard model={model} ruleId={rule.id as string} alerts={overview.alerts} answer={answer} failed={failed}
        again={{ onClick: test, off: looking || (answer === null && failed === null), why: looking ? WHY.looking : WHY.running }} onOpen={onOpen} />
    </div></div>
  );
}
