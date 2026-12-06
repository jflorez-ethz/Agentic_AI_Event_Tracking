import { useEffect, useMemo, useRef, useState } from "react";
import { checkRule, testRule } from "../api";
import type { RunModel } from "../state/types";
import { Why, WHY } from "../ui/Why";
import { Limit, Note, Warn } from "./Pieces";
import { lookedAt, placesIn, sentToTheGuard } from "./places";
import { RuleForm } from "./RuleForm";
import { formOf, ruleOf, type FormState } from "./formState";
import { TestCard } from "./TestCard";
import { sentenceOf, type RulesHook } from "./useRules";
import type { CheckAnswer, Overview, Plain, TestAnswer } from "./types";

const TYPING_MS = 300;

interface Props {
  model: RunModel;
  overview: Overview;
  rule: Overview["rules"][number];
  rules: RulesHook;
  looking: boolean;
  onOpen: (card: string) => void;
}

/** The rule in plain words as the person types: asked of the server at most once every 300 ms. No model call. */
function usePlain(run: string, form: FormState, was: Overview["rules"][number]["rule"], first: Plain): Plain {
  const [plain, setPlain] = useState<Plain>(first);
  const key = JSON.stringify(form);
  useEffect(() => {
    let gone = false;
    const timer = window.setTimeout(() => {
      checkRule(run, ruleOf(form, was)).then((answer) => { if (!gone && answer.ok && answer.plain) setPlain(answer.plain); }, () => undefined);
    }, TYPING_MS);
    return () => { gone = true; window.clearTimeout(timer); };
    // the form is read through its key: a new object with the same words asks nothing
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [run, key, was]);
  return plain;
}

/** The view at #/rules/R-002/edit: the form, then the check and the test. Only the last button writes the rule. */
export function RuleEdit({ model, overview, rule: row, rules, looking, onOpen }: Props) {
  const { rule } = row;
  const run = model.run.id;
  const [form, setForm] = useState<FormState>(() => formOf(rule));
  const [refused, setRefused] = useState<string[] | null>(null);
  const [tested, setTested] = useState<{ rule: CheckAnswer["rule"]; answer: TestAnswer | null; failed: string | null } | null>(null);
  const [looked, setLooked] = useState(false);
  const turn = useRef(0);
  const plain = usePlain(run, form, rule, row.plain);

  const edit = (next: FormState) => { setForm(next); setRefused(null); };

  const checkAndTest = async () => {
    const mine = ++turn.current;
    const made = ruleOf(form, rule);
    setRefused(null);
    setTested(null);
    setLooked(false);
    try {
      const checked = await checkRule(run, made);
      if (mine !== turn.current) return;
      if (!checked.ok || !checked.rule) { setRefused(checked.problems); return; }
      setTested({ rule: checked.rule, answer: null, failed: null });
      const answer = await testRule(run, { rule: checked.rule });
      if (mine === turn.current) setTested({ rule: checked.rule, answer, failed: null });
    } catch (err) {
      if (mine === turn.current) setTested((t) => ({ rule: t?.rule ?? null, answer: null, failed: sentenceOf(err) }));
    }
  };
  const back = () => { turn.current++; setTested(null); setRefused(null); };

  // an alert that the rule would explain and the recorded run sent to the guard must be looked at before the rule is saved
  const answer = tested?.answer ?? null;
  const sent = useMemo(() => sentToTheGuard(answer), [answer]);
  const places = tested?.rule ? placesIn(tested.rule) : "";
  const wantsTick = sent.length > 0 && !looked;

  const active = rule.status === "active";
  const save = async () => {
    if (looking || wantsTick || !tested?.rule) return;
    const title = active ? `${rule.id} was not switched on.` : "The change was not saved.";
    if (await rules.save(tested.rule, title)) window.location.hash = `#/rules/${rule.id}`;
  };
  const off = looking ? "true" : undefined;

  return (
    <>
      {active && <Note><strong>{rule.id} stays active as it is</strong> until you test the edited version and switch it on.</Note>}
      <div className="split"><div className="wide">
        {tested ? (
          <TestCard model={model} ruleId={rule.id as string} alerts={overview.alerts} answer={tested.answer} failed={tested.failed} onOpen={onOpen}>
            {sent.length > 0 && (
              <label className="chk" style={{ marginTop: 6 }}>
                <input type="checkbox" checked={looked} disabled={looking} onChange={(e) => setLooked(e.target.checked)} />
                <span>{lookedAt(sent, places)}</span>
              </label>
            )}
            <div className="btns" style={{ marginTop: 12 }}>
              {tested.answer && (
                <button type="button" className="btn main auto" aria-disabled={looking || wantsTick ? "true" : undefined}
                  aria-describedby={looking ? WHY.looking : wantsTick ? "why-tick" : undefined} onClick={save}>
                  {active ? "Switch on the edited rule" : "Save"}
                </button>
              )}
              <button type="button" className="btn auto" onClick={back}>Back to the form</button>
              {!looking && wantsTick && <Why id="why-tick">Tick the box first.</Why>}
            </div>
          </TestCard>
        ) : (
          <section className="card" aria-label={`Edit rule ${rule.id}`}>
            <RuleForm names={overview.names} value={form} onChange={edit} onSubmit={() => void checkAndTest()} off={looking}>
              {refused && (
                <div style={{ flexBasis: "100%" }}>
                  <Warn><strong>This rule is not allowed.</strong> {refused.join(" ")}</Warn>
                </div>
              )}
              <button type="submit" className="btn main auto" aria-disabled={off} aria-describedby={looking ? WHY.looking : undefined}>Check and test</button>
              <a className="btn auto" href={`#/rules/${rule.id}`}>Cancel</a>
            </RuleForm>
          </section>
        )}
      </div><div className="side">
        <section className="card" aria-labelledby="pw2"><h2 id="pw2">In plain words</h2>
          <p className="small sub" style={{ marginBottom: 6 }}>Rewritten by code as you type. No model call.</p>
          <dl className="kv">
              <dt>What it does</dt><dd>{plain.does}</dd>
              <dt>Alerts</dt><dd>{plain.alerts}</dd>
              <dt>Where</dt><dd>{plain.where}</dd>
              {plain.only_when && <><dt>Only when</dt><dd>{plain.only_when}</dd></>}
              {plain.look && <><dt>Question for the video</dt><dd>&ldquo;{plain.look}&rdquo;</dd></>}
              {plain.words && <><dt>Words on the card</dt><dd>&ldquo;{plain.words}&rdquo;</dd></>}
          </dl>
        </section>
        <Limit />
      </div></div>
    </>
  );
}
