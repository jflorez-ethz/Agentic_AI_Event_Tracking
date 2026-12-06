// Small parts of the site rules views, as the artboards draw them.
import type { CSSProperties, ReactNode } from "react";
import type { RunModel } from "../state/types";
import { Busy, Info, Padlock, Tick, Warning } from "../ui/Icon";
import type { Counts, Status } from "./types";

/** The card that holds an alert id of the model. */
export const cardOf = (model: RunModel, alert: string): string | undefined =>
  model.cards.find((c) => c.alerts.some((a) => a.id === alert))?.id;

/** Words with alert ids in them: an id of the model is a link that opens that card in the Inbox. */
export function AlertText({ text, model, onOpen }: { text: string; model: RunModel; onOpen: (card: string) => void }) {
  const parts = text.split(/\b(A-\d{3})\b/);       // the odd places hold the ids
  return (
    <>
      {parts.map((part, i) => {
        const card = i % 2 === 1 ? cardOf(model, part) : undefined;
        return card ? <a key={i} href="#/inbox" onClick={() => onOpen(card)}>{part}</a> : part;
      })}
    </>
  );
}

export function StatusTag({ status, word }: { status: Status; word: string }) {
  return <span className={status === "off" ? "status" : `status ${status}`}>{status === "active" && <Tick />}{word}</span>;
}

export function Note({ children, icon, style, id }: { children: ReactNode; icon?: ReactNode; style?: CSSProperties; id?: string }) {
  return <div className="note2" style={style}>{icon ?? <Info />}<p id={id}>{children}</p></div>;
}

export function Warn({ children, role = "alert", id }: { children: ReactNode; role?: "alert" | "note"; id?: string }) {
  return <div className="warn" role={role}><Warning /><p id={id}>{children}</p></div>;
}

/** The status line of a test that is running. */
export function Running({ children, id }: { children: ReactNode; id?: string }) {
  return <p role="status" id={id}><Busy /> {children}</p>;
}

export function CanDo() {
  return (
    <section className="card" aria-labelledby="can1"><h2 id="can1">What a rule can do</h2>
      <ul className="ul"><li>Explain a closed-zone alert, from the roster, a granted badge, the time or the camera&#39;s person check.</li>
        <li>Always send an alert to the guard.</li><li>Set a priority, never below the floor of the alert&#39;s kind.</li><li>Add an instruction for the guard.</li></ul></section>
  );
}

export function Limit() {
  return (
    <div className="limit"><Padlock /><div><h3>What no rule can do</h3>
      <p>A fall, a fight and an unattended object can never be explained by a rule. No rule can hide one or lower its priority.</p>
      <p style={{ marginTop: 4 }}>No rule can close or hide any alert. A rule marks an alert as explained, and a person closes it.</p></div></div>
  );
}

/** The table of what the rules change on the recorded alerts. */
export function BeforeAfter({ before, after, caption }: { before: Counts; after: Counts & { agent_calls_saved: number }; caption: string }) {
  return (
    <table className="ba"><caption className="sr">{caption}</caption>
      <thead><tr><th scope="col">Before and after</th><th scope="col">Recorded run</th><th scope="col">With these rules</th></tr></thead>
      <tbody>
        <tr><td>Sent to the guard</td><td>{before.sent_to_the_guard}</td><td>{after.sent_to_the_guard}</td></tr>
        <tr><td>Explained</td><td>{before.explained}</td><td>{after.explained}</td></tr>
        <tr className="in"><td>by a rule</td><td>{before.explained_by_rule}</td><td>{after.explained_by_rule}</td></tr>
        <tr className="in"><td>by the agent</td><td>{before.explained_by_agent}</td><td>{after.explained_by_agent}</td></tr>
        <tr><td>Agent calls saved</td><td></td><td>{after.agent_calls_saved}</td></tr>
      </tbody></table>
  );
}

/** The head of a card about one rule: its id, its title, and its status. */
export function RuleHead({ id, headingId, title, status, word }: { id: string; headingId: string; title: string; status: Status; word: string }) {
  return <div className="rhead"><span className="rid num">{id}</span><h2 id={headingId}>{title}</h2><StatusTag status={status} word={word} /></div>;
}

/** The four steps of a new rule. A step before the current one is done. */
export function Stepper({ step }: { step: number }) {
  return (
    <ol className="stepper" aria-label="New rule, four steps">
      {["Describe", "Draft", "Test", "Switch on"].map((words, i) => {
        const n = i + 1;
        return n < step
          ? <li key={words}><span className="n done"><Tick label="Done" /></span><span>{words}<span className="sr">, done</span></span></li>
          : <li key={words} aria-current={n === step ? "step" : undefined}><span className="n">{n}</span>{words}</li>;
      })}
    </ol>
  );
}
