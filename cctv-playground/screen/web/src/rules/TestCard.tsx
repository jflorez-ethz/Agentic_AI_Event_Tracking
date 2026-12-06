import type { ReactNode } from "react";
import type { RunModel } from "../state/types";
import { WHY } from "../ui/Why";
import { AlertText, BeforeAfter, Note, RuleHead, Running, Warn } from "./Pieces";
import type { Status, TestAnswer } from "./types";

interface Props {
  model: RunModel;
  /** The id of the rule under test, and how many recorded alerts the test reads. */
  ruleId: string;
  alerts: number;
  /** null while the test runs. */
  answer: TestAnswer | null;
  /** Said when the test could not be run. */
  failed: string | null;
  /** The button "Test again" is off while the replay looks back, and while a test runs. `why` is the id of the line that says which. */
  again?: { onClick: () => void; off: boolean; why: string };
  onOpen: (card: string) => void;
  /** The id, and the status, shown in the head of the card (the four steps of a new rule). */
  head?: { id: string; status: Status; word: string };
  /** The table of what the active rules change goes on the side of the view (a new rule), not into this card. */
  tableApart?: boolean;
  children?: ReactNode;
}

/** "Test on the recorded alerts": the matches of the rule, its warnings and the table, all from the server's test. */
export function TestCard({ model, ruleId, alerts, answer, failed, again, onOpen, head, tableApart = false, children }: Props) {
  const rule = answer?.rule ?? null;
  return (
    <section className="card strong" aria-labelledby="tr1">
      {head ? <RuleHead id={head.id} headingId="tr1" title="Test on the recorded alerts" status={head.status} word={head.word} />
        : <h2 id="tr1">Test on the recorded alerts</h2>}
      {failed ? (
        <Warn id={WHY.failed}>{failed}</Warn>
      ) : !answer || !rule ? (
        <Running id={WHY.running}>Testing {ruleId} on {alerts} recorded alerts. Code only, no model call.</Running>
      ) : (
        <>
          <p>{answer.source}</p>
          <p style={{ marginTop: 8 }}><strong>{answer.sentence}</strong>{answer.saves && <> {answer.saves}</>}</p>
          {answer.video && (
            <div style={{ marginTop: 8 }}>
              <Note><strong>This rule asks the video a question.</strong> The test shows the alerts its other conditions match. Its effect in the inbox shows only after a new agent run, which is a paid run of about $0.05 started from the terminal.</Note>
            </div>
          )}
          {answer.no_match && (
            <div style={{ marginTop: 8 }}>
              <Note><strong>It matches no alert of this run.</strong> You can still switch it on. It will apply to alerts that arrive later.</Note>
            </div>
          )}
          {rule.matches.length > 0 && (
            <ol className="res" style={{ marginTop: 6 }}>
              {rule.matches.map((m) => (
                <li key={m.alert}>
                  <div className="l1"><strong><AlertText text={m.alert} model={model} onOpen={onOpen} /></strong><span>{m.camera}</span><span className="num">{m.first_seen}</span><span>{m.kind}</span></div>
                  <div>Recorded: {m.recorded}. With this rule: <strong>{m.with_rule}</strong>.</div>
                  <div className="sub small">{m.cited}</div>
                </li>
              ))}
            </ol>
          )}
          {answer.warnings.map((words) => (
            <div key={words} style={{ marginTop: 10 }}><Warn role="note"><strong>Warning.</strong> <AlertText text={words} model={model} onOpen={onOpen} />{answer.after_warning[words] && <> {answer.after_warning[words]}</>}</Warn></div>
          ))}
          {!tableApart && (
            <>
              <div style={{ marginTop: 10 }}>
                <BeforeAfter before={answer.before} after={answer.after} caption={`Before and after, with rule ${rule.id}`} />
              </div>
              <p className="fine">{answer.others}</p>
            </>
          )}
          {again && (
            <div className="btns" style={{ marginTop: 12 }}>
              <button type="button" className="btn auto" aria-disabled={again.off ? "true" : undefined} aria-describedby={again.off ? again.why : undefined}
                onClick={() => { if (!again.off) again.onClick(); }}>Test again</button>
            </div>
          )}
        </>
      )}
      {children}
    </section>
  );
}

/** The side of the test of a new rule: what every active rule, with this one, does to the recorded alerts. */
export function TogetherCard({ ruleId, answer }: { ruleId: string; answer: TestAnswer }) {
  return (
    <section className="card" aria-labelledby="b3"><h2 id="b3">All active rules, with {ruleId}</h2>
      <BeforeAfter before={answer.before} after={answer.after} caption={`Before and after, with rule ${ruleId} and the active rules`} />
      <p className="fine">{answer.others}</p></section>
  );
}
