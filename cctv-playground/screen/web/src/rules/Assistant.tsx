import { Fragment, useEffect, useRef, useState } from "react";
import type { RunModel } from "../state/types";
import { Why, WHY } from "../ui/Why";
import { AlertText, Note, RuleHead, Running, Warn } from "./Pieces";
import { newRuleAddress } from "./route";
import type { AssistantTurn, Proposal, WishAsk } from "./types";
import type { AssistantHook, WishView } from "./useAssistant";

const COST_LINE = "Calls a model through the local server, about half a cent for a conversation. The assistant only writes a draft. A person tests it and switches it on.";
const FAILED = "The assistant did not answer.";
const AFTER_FAILED = "Your text is kept. Try again, or fill in the form: the form calls no model.";
const MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"];
const NEEDS: Record<WishAsk["needs"], string> = {
  perception: "it needs the perception chain",
  zones: "it needs a zone drawn on the image",
};
const PLAIN_ROWS = [
  ["What it does", "does"], ["Alerts", "alerts"], ["Where", "where"], ["Only when", "only_when"],
  ["Question for the video", "look"], ["Words on the card", "words"],
] as const;

type Piece = { kind: "text"; text: string } | { kind: "list"; items: string[] };

/** The words of a model as pieces: paragraphs at empty lines, and the lines that start with "- " as a list. Never HTML. */
export function piecesOf(words: string): Piece[] {
  const out: Piece[] = [];
  for (const block of words.split(/\n[^\S\n]*\n/)) {
    let text: string[] = [];
    let items: string[] = [];
    const endText = () => { if (text.length > 0) out.push({ kind: "text", text: text.join(" ") }); text = []; };
    const endList = () => { if (items.length > 0) out.push({ kind: "list", items }); items = []; };
    for (const line of block.split("\n")) {
      const item = /^\s*-\s+(.*\S)\s*$/.exec(line);
      if (item) { endText(); items.push(item[1]); }
      else if (line.trim() !== "") { endList(); text.push(line.trim()); }
    }
    endText();
    endList();
  }
  return out;
}

function Words({ words }: { words: string }) {
  return (
    <>
      {piecesOf(words).map((piece, i) => piece.kind === "list"
        ? <ul key={i} className="ul" style={{ marginTop: 6 }}>{piece.items.map((item, j) => <li key={j}>{item}</li>)}</ul>
        : i === 0 ? <span key={i}>{piece.text}</span> : <span key={i} style={{ display: "block", marginTop: 6 }}>{piece.text}</span>)}
    </>
  );
}

/** The conversation: what the person wrote and what the assistant answered, as the artboard draws it. */
export function Chat({ turns }: { turns: AssistantTurn[] }) {
  return (
    <div className="chat">
      {turns.map((turn, i) => (
        <Fragment key={i}>
          <div className="turn person"><span className="who">Person</span><span style={{ whiteSpace: "pre-line" }}>{turn.person}</span></div>
          <div className="turn asst"><span className="who">Assistant, a model</span><Words words={turn.assistant} /></div>
        </Fragment>
      ))}
    </div>
  );
}

function ProposalCard({ proposal, index, model, busy, onUse, onDrop, onOpen }: {
  proposal: Proposal; index: number; model: RunModel; busy: boolean;
  onUse: () => void; onDrop: () => void; onOpen: (card: string) => void;
}) {
  const { rule, plain } = proposal;
  const heading = `ap-${index}`;
  return (
    <section className="card draft" aria-labelledby={heading}>
      <RuleHead id={rule.id ?? ""} headingId={heading} title={rule.name ?? ""} status="draft" word="Draft" />
      <dl className="kv">
        {PLAIN_ROWS.filter(([, key]) => plain[key]).map(([label, key]) => (
          <Fragment key={key}>
            <dt>{label}</dt><dd>{key === "look" ? <>&ldquo;{plain.look}&rdquo;</> : plain[key]}</dd>
          </Fragment>
        ))}
        <dt>On this recording</dt><dd><AlertText text={proposal.summary} model={model} onOpen={onOpen} /></dd>
      </dl>
      {proposal.warnings.map((warning) => (
        <div key={warning} style={{ marginTop: 10 }}><Warn role="note">{warning}</Warn></div>
      ))}
      <div className="btns" style={{ marginTop: 12 }}>
        <button type="button" className="btn main auto" aria-disabled={busy ? "true" : undefined} onClick={onUse}>Use this draft</button>
        <button type="button" className="btn auto" onClick={onDrop}>Drop it</button>
      </div>
      <p className="fine">The assistant wrote this draft. Nothing is saved until you press Use this draft.</p>
    </section>
  );
}

function WishBox({ wish, onNote, onNo }: { wish: WishView; onNote: () => void; onNo: () => void }) {
  if (wish.state === "noted") {
    return <Note><strong>Noted under Wishes.</strong> {wish.text}</Note>;
  }
  return (
    <div className="note2" style={{ flexWrap: "wrap" }}>
      <svg width="22" height="22" viewBox="0 0 22 22" aria-hidden="true" fill="none" stroke="currentColor" strokeWidth="2"><circle cx="11" cy="11" r="9" /><path d="M11 10v6M11 6.6v.8" /></svg>
      <p style={{ flex: "1 1 200px", minWidth: 0 }}><strong>The assistant asks to note a wish:</strong> {wish.text} ({NEEDS[wish.needs]})</p>
      {wish.trouble && <div style={{ flexBasis: "100%" }}><Warn>{wish.trouble}</Warn></div>}
      <div className="btns" style={{ flexBasis: "100%" }}>
        <button type="button" className="btn auto" onClick={onNote}>Note this wish</button>
        <button type="button" className="btn auto" onClick={onNo}>No</button>
      </div>
    </div>
  );
}

/** "4 December 2026" from the start of a recorded conversation ("2026-12-04T18:50:59"). */
function dateOf(started: string | null | undefined): string | null {
  const found = /^(\d{4})-(\d{2})-(\d{2})/.exec(started ?? "");
  const month = found ? MONTHS[Number(found[2]) - 1] : undefined;
  return found && month ? `${Number(found[3])} ${month} ${found[1]}` : null;
}

function Example({ example }: { example: NonNullable<AssistantHook["example"]> }) {
  const [shown, setShown] = useState(false);
  if (example.turns.length === 0) return null;
  const date = dateOf(example.started);
  const made = example.model && example.requests != null && example.cost_usd != null
    ? `Recorded with ${example.model}: ${example.requests} requests, $${example.cost_usd}. ` : "";
  return (
    <section className="card" aria-labelledby="ex1">
      <div className="rhead"><h2 id="ex1">Recorded example{date ? `, ${date}` : ""}</h2>
        <button type="button" className="btn auto" aria-expanded={shown} onClick={() => setShown(!shown)}>{shown ? "Hide the example" : "Show the example"}</button></div>
      {shown && <><Chat turns={example.turns} /><p className="fine">{made}Opening it calls nothing.</p></>}
    </section>
  );
}

interface Props {
  model: RunModel;
  assistant: AssistantHook;
  /** The replay looks back: a rule cannot be changed, so the assistant is not asked. */
  looking: boolean;
  onOpen: (card: string) => void;
}

/** The conversation box of step 1, its drafts and wishes, and the recorded example. The only paid call of the rules. */
export function Assistant({ model, assistant, looking, onOpen }: Props) {
  const { text, turns, proposals, wishes, running, failure, example } = assistant;
  const area = useRef<HTMLTextAreaElement>(null);
  const [saving, setSaving] = useState(false);
  const empty = !text.trim();
  const off = empty || running || looking;
  // what says why the button is off: the line of a running turn, the note of the view while looking back, or the line beside the button
  const why = !off ? undefined : running ? WHY.running : looking ? WHY.looking : "why-ask";

  // the link on the Wishes view asks for the focus in the text area
  useEffect(() => {
    if (assistant.focusWanted.current) { assistant.focusWanted.current = false; area.current?.focus(); }
  }, [assistant.focusWanted]);

  const use = async (index: number) => {
    if (saving) return;
    setSaving(true);
    const id = await assistant.use(index);
    setSaving(false);
    if (id !== null) window.location.hash = newRuleAddress(2, id);
  };
  const lead = (failure ?? "").startsWith(FAILED) ? FAILED : null;
  const rest = lead ? (failure as string).slice(FAILED.length).trim() : failure;

  return (
    <>
      <section className="card" aria-labelledby="as1"><h2 id="as1">Or describe it in your own words</h2>
        {turns.length > 0 && <div style={{ marginBottom: 12 }} aria-live="polite"><Chat turns={turns} /></div>}
        {wishes.length > 0 && (
          <div style={{ display: "flex", flexDirection: "column", gap: 8, marginBottom: 12 }}>
            {wishes.map((wish, i) => <WishBox key={`${i}-${wish.text}`} wish={wish} onNote={() => void assistant.noteWish(i)} onNo={() => assistant.dropWish(i)} />)}
          </div>
        )}
        <div className="field"><label htmlFor="say">What is normal on this site?</label>
          <textarea id="say" ref={area} className="inp" rows={3} maxLength={2000} value={text} readOnly={running}
            onChange={(e) => assistant.setText(e.target.value)} /></div>
        {failure !== null && (
          <div style={{ marginTop: 10 }}><Warn><strong>{FAILED}</strong> {rest ? `${rest} ` : ""}{AFTER_FAILED}</Warn></div>
        )}
        {running && <div style={{ marginTop: 10 }}><Running id={WHY.running}>The assistant is writing a draft. This calls a model, about half a cent.</Running></div>}
        <div className="btns" style={{ marginTop: 10 }}>
          <button type="button" className="btn auto" aria-disabled={off ? "true" : undefined} aria-describedby={why} onClick={assistant.ask}>
            {failure !== null && !running ? "Try again" : "Ask the assistant"}</button>
          {running && <button type="button" className="btn auto" onClick={assistant.stop}>Stop</button>}
          {empty && !running && !looking && <Why id="why-ask">Type what is normal on this site first.</Why>}
          {failure === null && !running && <span className="small sub" style={{ flex: "1 1 260px" }}>{COST_LINE}</span>}
        </div>
      </section>
      {proposals.map((proposal, i) => (
        <ProposalCard key={`${i}-${proposal.rule.name}`} proposal={proposal} index={i} model={model} busy={saving} onOpen={onOpen}
          onUse={() => void use(i)} onDrop={() => assistant.dropProposal(i)} />
      ))}
      {example && <Example example={example} />}
    </>
  );
}
