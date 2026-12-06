import { useCallback, useEffect, useRef, useState } from "react";
import { clock } from "../state/time";
import type { RunModel, SessionEvent } from "../state/types";
import { Assistant } from "./Assistant";
import { NewRule } from "./NewRule";
import { Note, Warn } from "./Pieces";
import { DropRuleDialog, ResetRulesDialog } from "./RuleDialogs";
import { RuleEdit } from "./RuleEdit";
import { RuleOpen } from "./RuleOpen";
import { RulesList } from "./RulesList";
import { Wishes } from "./Wishes";
import { WHY } from "../ui/Why";
import { routeOf, tabOf } from "./route";
import { useAssistant } from "./useAssistant";
import { useRules } from "./useRules";

interface Props {
  model: RunModel;
  /** The address (`location.hash`). */
  hash: string;
  /** The replay front, in seconds since the run start. */
  front: number;
  /** The replay looks back: a rule cannot be changed. */
  looking: boolean;
  onReturn: () => void;
  /** Open a card in the Inbox. */
  onOpen: (card: string) => void;
  /** Run a call through the session's queue, and load the session again after a change that wrote a line. */
  queue: <T,>(job: () => Promise<T>) => Promise<T>;
  onWritten: () => void;
  /** The lines of the session (the draft that came from an alert says so there), and the name on shift. */
  events: SessionEvent[];
  onShift: string | null;
  /** "Reset session and replay": asks first, then starts again and goes to the Inbox. */
  onResetAndReplay: (ruleId: string) => void;
}

const STEP_WORDS = ["describe it", "read the draft", "test it", "switch it on"];

/** The views at #/rules: the list, one rule, its edit form, the wishes, and the four steps of a new rule. */
export function Rules({ model, hash, front, looking, onReturn, onOpen, queue, onWritten, events, onShift, onResetAndReplay }: Props) {
  const frontNow = useRef(front);
  frontNow.current = front;
  const getFront = useCallback(() => frontNow.current, []);
  const rules = useRules(model, getFront, queue, onWritten);
  const { overview, unread, failure, clearFailure } = rules;
  // the conversation with the assistant lives here, so it stays while the person looks back or moves between the rules views
  const assistant = useAssistant(model, getFront, looking, rules, events[0]?.wall_time ?? "");
  // a box about a change that failed belongs to the page where it was asked for
  useEffect(() => { clearFailure(); }, [hash, clearFailure]);
  const [dialog, setDialog] = useState<{ ask: "reset" } | { ask: "drop"; id: string } | null>(null);
  const route = routeOf(hash);
  const tab = tabOf(route);
  const current = (is: boolean) => (is ? "page" : undefined);

  const row = overview && "id" in route ? overview.rules.find((r) => r.rule.id === route.id) : undefined;
  const missing = overview?.rules_on && "id" in route && !row;
  const wishes = overview?.wishes.length ?? 0;

  // the head of each view: its h1, and the tabs
  let head: React.ReactNode;
  if (route.page === "open" || route.page === "edit") {
    head = (
      <div>
        <p style={{ margin: "0 0 4px" }}><a href="#/rules">All rules</a></p>
        {missing ? <h1>There is no rule {route.id}.</h1>
          : route.page === "open" ? <h1><span className="num">{route.id}</span> {row?.rule.name}</h1>
          : <h1>Edit <span className="num">{route.id}</span></h1>}
      </div>
    );
  } else if (route.page === "wishes") {
    head = <div><h1>Wishes</h1><p>Requests the cameras cannot serve yet, kept as a list for the team.</p></div>;
  } else if (route.page === "new") {
    head = <div><h1 tabIndex={-1}>New rule: {STEP_WORDS[route.step - 1]}</h1></div>;
  } else {
    head = <div><h1>Site rules</h1><p>A rule says what is normal on this site. Each one is tested on the recorded alerts before a person switches it on.</p></div>;
  }

  let body: React.ReactNode;
  if (!overview) {
    body = unread ? <Warn>{unread}</Warn> : <p role="status">Reading the rules.</p>;
  } else if (!overview.rules_on) {
    body = <section className="card"><Note><strong>Site rules are off for this run.</strong> {(overview.why_off ?? "").replace(/^Site rules are off for this run\. /, "")}</Note></section>;
  } else if (missing) {
    body = <section className="card"><p>The rule list is at <a href="#/rules">All rules</a>.</p></section>;
  } else if (route.page === "new") {
    // while looking back there is no form; the assistant's box stays, with its button off
    body = looking
      ? (route.step === 1 ? <div className="split"><div className="side"><Assistant model={model} assistant={assistant} looking onOpen={onOpen} /></div></div> : null)
      : <NewRule model={model} overview={overview} rules={rules} assistant={assistant} route={route} events={events} onShift={onShift} onOpen={onOpen} onReset={onResetAndReplay} />;
  } else if (route.page === "wishes") {
    body = <Wishes overview={overview} onAsk={assistant.focusNext} />;
  } else if (route.page === "open" && row) {
    body = <RuleOpen model={model} overview={overview} rule={row} rules={rules} looking={looking} onOpen={onOpen}
      onAskDrop={() => setDialog({ ask: "drop", id: route.id })} />;
  } else if (route.page === "edit" && row) {
    body = <RuleEdit key={row.rule.id} model={model} overview={overview} rule={row} rules={rules} looking={looking} onOpen={onOpen} />;
  } else {
    body = <RulesList model={model} overview={overview} rules={rules} looking={looking} onOpen={onOpen} onAskReset={() => setDialog({ ask: "reset" })} />;
  }

  const showTabs = !overview || overview.rules_on;
  const lookingBox = looking && overview?.rules_on && route.page !== "wishes";
  const doneWith = async (done: Promise<boolean>) => { await done; setDialog(null); };

  return (
    <>
      <main className="stage col">
        <div className="vhead">
          {head}
          {showTabs && (
            <nav className="tabs" aria-label="Site rules">
              <a className="tab" href="#/rules" aria-current={current(tab === "rules")}>Rules</a>
              <a className="tab" href="#/rules/new/1" aria-current={current(tab === "new")}>New rule</a>
              <a className="tab" href="#/rules/wishes" aria-current={current(tab === "wishes")}>Wishes <span className="num">{wishes}</span></a>
            </nav>
          )}
        </div>
        {failure && (
          <section className="card">
            <Warn><strong>{failure.title}</strong> {failure.sentence}</Warn>
            <div className="btns" style={{ marginTop: 10 }}>
              <button type="button" className="btn main auto" onClick={failure.retry}>Try again</button>
              {route.page === "new" && route.step === 4 && <button type="button" className="btn auto" onClick={() => { window.location.hash = "#/rules"; }}>Keep as a draft and leave</button>}
            </div>
          </section>
        )}
        {lookingBox && (
          <section className="card">
            <Note id={WHY.looking}><strong>Rules cannot be changed while you are looking back.</strong> Return to the front, <span className="num">{clock(model, front)}</span>, to edit, test or switch a rule.</Note>
            <div className="btns" style={{ marginTop: 10 }}><button type="button" className="btn auto" onClick={onReturn}>Return to the front</button></div>
          </section>
        )}
        {body}
      </main>
      {dialog?.ask === "reset" && overview && (
        <ResetRulesDialog overview={overview} onCancel={() => setDialog(null)} onConfirm={() => doneWith(rules.reset())} />
      )}
      {dialog?.ask === "drop" && (
        <DropRuleDialog id={dialog.id} onCancel={() => setDialog(null)}
          onConfirm={() => doneWith(rules.drop(dialog.id).then((ok) => { if (ok) window.location.hash = "#/rules"; return ok; }))} />
      )}
    </>
  );
}
