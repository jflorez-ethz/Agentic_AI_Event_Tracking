import { useEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import type { PanelState } from "../state/types";
import { Why } from "../ui/Why";
import { closeMissing, firstSentenceSmall, type Answering } from "./closing";

interface Props { panel: PanelState; answering: Answering; what: "real" | "false_alarm" | null }

/** The close form of an alert that was sent to the guard: what it was, a reason, a note, and the name on shift. */
export function CloseForm({ panel, answering, what }: Props) {
  const { onShift, reasons, other } = answering;
  const first = useRef<HTMLInputElement>(null);
  const [reason, setReason] = useState("");
  const [note, setNote] = useState("");
  const [same, setSame] = useState(false);
  const [busy, setBusy] = useState(false);
  const [refusal, setRefusal] = useState<string | null>(null);

  useEffect(() => { first.current?.focus(); }, []);

  const list = what ? reasons[what] : [];
  const chosen = list.includes(reason) ? reason : "";      // a reason of the other answer is not carried over
  const needsNote = chosen === other;
  const missing = closeMissing({ what, reason: chosen, note, other, onShift });   // the line beside the button while it is off
  const ready = missing === null && !busy;

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!ready || !what) return;
    setBusy(true);
    setRefusal(null);
    const sentence = await answering.submitClose(what, chosen, note.trim(), same);
    setBusy(false);
    setRefusal(sentence);
  };

  // Where the panel scrolls inside, the buttons (and the server's refusal) are drawn in the bar under its scrolling part,
  // so they stay in view. The submit button reaches the form through the form attribute.
  const actions = (
    <>
      {refusal && <p className="hint" role="alert">{refusal}</p>}
      <div className="btns">
        <button type="submit" form={answering.formId} className="btn main auto" aria-disabled={ready ? undefined : true}
          aria-describedby={missing ? "why-close" : undefined}>Close this alert</button>
        <button type="button" className="btn auto" onClick={answering.cancel}>Cancel</button>
        {missing && <Why id="why-close">{missing}</Why>}
      </div>
    </>
  );

  return (
    <form id={answering.formId} data-keys-off="" className="form" style={{ marginTop: 10 }} aria-label="Close this alert" onSubmit={submit}>
      <fieldset>
        <legend>What was it?</legend>
        <label className="chk">
          <input type="radio" name="what" ref={first} checked={what === "real"} onChange={() => answering.setWhat("real")} />
          <span><strong>A real incident.</strong> Logs the action: {firstSentenceSmall(panel.part.text)}</span>
        </label>
        <label className="chk">
          <input type="radio" name="what" checked={what === "false_alarm"} onChange={() => answering.setWhat("false_alarm")} />
          <span><strong>A false alarm.</strong> No action is logged.</span>
        </label>
      </fieldset>
      <div className="field">
        <label htmlFor="why">Reason</label>
        <select id="why" className="inp" value={chosen} onChange={(e) => setReason(e.target.value)}>
          <option value="">Choose a reason</option>
          {list.map((r) => <option key={r} value={r}>{r}</option>)}
        </select>
      </div>
      <div className="field">
        <label htmlFor="note">Note{needsNote ? "" : <> <span className="sub" style={{ fontWeight: 400 }}>(optional)</span></>}</label>
        <textarea id="note" className="inp" rows={2} value={note} aria-required={needsNote ? true : undefined} onChange={(e) => setNote(e.target.value)} />
      </div>
      <p>Closed by <strong>{onShift ?? ""}</strong>, the name on shift.{" "}
        <a href="#/inbox" onClick={(e) => { e.preventDefault(); answering.changeName(); }}>Change the name</a></p>
      {panel.sameCamera && (
        <label className="chk">
          <input type="checkbox" checked={same} onChange={(e) => setSame(e.target.checked)} />
          <span>Close {panel.sameCamera} with the same reason</span>
        </label>
      )}
      {answering.bar ? createPortal(actions, answering.bar) : actions}
      <p className="fine flush">Closing writes one decision to the session log. It cannot be changed afterwards.</p>
    </form>
  );
}
