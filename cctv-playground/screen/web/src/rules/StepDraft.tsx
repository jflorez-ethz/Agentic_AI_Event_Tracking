import { useEffect, useRef, useState } from "react";
import { checkRule } from "../api";
import { Tick } from "../ui/Icon";
import { Why } from "../ui/Why";
import { Limit, Note, RuleHead, Warn } from "./Pieces";
import { newRuleAddress, type Part } from "./route";
import { sentenceOf, type RulesHook } from "./useRules";
import type { CheckAnswer, Overview } from "./types";

interface Props {
  overview: Overview;
  run: string;
  row: Overview["rules"][number];
  rules: RulesHook;
}

const EDIT: { part: Part; key: "does" | "alerts" | "where" | "only_when" | "look"; label: string; sr: string }[] = [
  { part: "does", key: "does", label: "What it does", sr: " what it does" },
  { part: "alerts", key: "alerts", label: "Alerts", sr: " alerts" },
  { part: "where", key: "where", label: "Where", sr: " where" },
  { part: "only_when", key: "only_when", label: "Only when", sr: " only when" },
  { part: "look", key: "look", label: "Question for the video", sr: " question for the video" },
];

/** Step 2, "New rule: read the draft": the rule in plain words, with a way back to each part, and the result of the check. */
export function StepDraft({ overview, run, row, rules }: Props) {
  const { rule } = row;
  const id = rule.id as string;
  const [check, setCheck] = useState<CheckAnswer | null>(null);
  const [trouble, setTrouble] = useState<string | null>(null);
  const [words, setWords] = useState(rule.words ?? "");
  const pending = useRef<Promise<unknown>>(Promise.resolve());

  // the check of the draft as it is kept (code only)
  const kept = JSON.stringify(rule);
  useEffect(() => {
    let gone = false;
    checkRule(run, JSON.parse(kept)).then((answer) => { if (!gone) setCheck(answer); }, (err) => { if (!gone) setTrouble(sentenceOf(err)); });
    return () => { gone = true; };
  }, [run, kept]);

  // the words are saved when the field loses the focus, if the rule still passes the check
  const saveWords = () => {
    const next = words.trim();
    if (next === (rule.words ?? "")) return;
    pending.current = (async () => {
      try {
        setTrouble(null);
        const checked = await checkRule(run, { ...rule, words: next === "" ? null : next });
        setCheck(checked);
        if (checked.ok && checked.rule) await rules.save(checked.rule, "The change was not saved.");
      } catch (err) {
        setTrouble(sentenceOf(err));
      }
    })();
  };

  const ok = check?.ok === true;
  const refused = check !== null && !ok;
  const plain = check?.plain ?? row.plain;
  const go = async (to: string) => { await pending.current; window.location.hash = to; };

  return (
    <div className="split"><div className="wide">
      <section className="card draft" aria-labelledby="d2">
        <RuleHead id={id} headingId="d2" title={rule.name ?? ""} status={rule.status} word={row.status_word} />
        <dl className="kv">
          {EDIT.filter((line) => plain[line.key]).map((line) => (
            <FragmentRow key={line.key} label={line.label}>
              {line.key === "look" ? <>&ldquo;{plain.look}&rdquo;</> : plain[line.key]}{" "}
              <a href={newRuleAddress(1, id, line.part)} style={{ whiteSpace: "nowrap" }}>Edit<span className="sr">{line.sr}</span></a>
            </FragmentRow>
          ))}
          <dt>Words on the card</dt>
          <dd><label className="sr" htmlFor="w2">Words on the card</label>
            <input id="w2" className="inp" value={words} onChange={(e) => setWords(e.target.value)} onBlur={saveWords} /></dd>
        </dl>
        {trouble && <div style={{ marginTop: 12 }}><Warn id="why-trouble">{trouble}</Warn></div>}
        {check && (ok
          ? <Note icon={<Tick />} style={{ marginTop: 12 }}><strong>Checked: this rule is allowed.</strong> {check.allowed}</Note>
          : <div style={{ marginTop: 12 }}><Warn><strong>This rule is not allowed.</strong> {check.problems.join(" ")}</Warn></div>)}
        <div className="btns" style={{ marginTop: 12 }}>
          <button type="button" className="btn main auto" aria-disabled={ok ? undefined : "true"} aria-describedby={ok ? undefined : refused ? "why-refused" : trouble ? "why-trouble" : undefined}
            onClick={() => { if (ok) void go(newRuleAddress(3, id)); }}>Test on the recorded alerts</button>
          <button type="button" className="btn auto" onClick={() => void go(newRuleAddress(1, id))}>Back</button>
          <button type="button" className="btn auto" onClick={() => void go("#/rules")}>Keep as a draft and leave</button>
          {refused && <Why id="why-refused">The rule is not allowed. See why above.</Why>}
        </div>
      </section>
    </div><div className="side">
      <section className="card" aria-labelledby="nx2"><h2 id="nx2">What comes next</h2>
        <ul className="ul"><li><strong>Test.</strong> Code runs the rule on the {overview.alerts} recorded alerts of run {overview.run}. No model call.</li>
          <li><strong>Switch on.</strong> Writes the working copy of the rule file, with your name in the shift log.</li></ul></section>
      <Limit />
    </div></div>
  );
}

function FragmentRow({ label, children }: { label: string; children: React.ReactNode }) {
  return <><dt>{label}</dt><dd>{children}</dd></>;
}
