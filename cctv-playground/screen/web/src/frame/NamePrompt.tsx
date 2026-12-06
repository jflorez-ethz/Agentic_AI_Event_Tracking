import { useState } from "react";
import { Dialog } from "../ui/Dialog";
import { Why } from "../ui/Why";

interface Props {
  /** "start": the first question of a session, which cannot be dismissed. "change": the header's name button. */
  mode: "start" | "change";
  /** The name now on shift (the field starts with it). */
  current?: string;
  /** Resolves to null when the name was taken, else to the sentence to show under the field. */
  onSubmit: (name: string) => Promise<string | null>;
  onCancel?: () => void;
}

/** "Who is on shift?" The name is written with every acknowledge, every close and every rule change. */
export function NamePrompt({ mode, current = "", onSubmit, onCancel }: Props) {
  const [name, setName] = useState(current);
  const [refusal, setRefusal] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const empty = name.trim() === "";

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (empty || busy) return;
    setBusy(true);
    const sentence = await onSubmit(name);
    setBusy(false);
    setRefusal(sentence);
  };

  return (
    <Dialog labelledBy="os1" onCancel={mode === "change" ? onCancel : undefined}>
      <h2 id="os1">Who is on shift?</h2>
      <p>Your name is written with every acknowledge, every close and every rule change.</p>
      <form onSubmit={submit} style={{ display: "contents" }}>
        <div className="field">
          <label htmlFor="osn">Name</label>
          <input id="osn" className="inp" autoComplete="off" value={name} aria-invalid={refusal ? true : undefined}
            aria-describedby={refusal ? "osn-why" : undefined} onChange={(e) => { setName(e.target.value); setRefusal(null); }} />
          {refusal && <p id="osn-why" className="hint" role="alert">{refusal}</p>}
        </div>
        <div className="btns">
          <button type="submit" className="btn main auto" aria-disabled={empty ? "true" : undefined} aria-describedby={empty ? "why-name" : undefined}>
            {mode === "start" ? "Start the shift" : "Change the name"}
          </button>
          {mode === "change" && onCancel && <button type="button" className="btn auto" onClick={onCancel}>Cancel</button>}
          {empty && <Why id="why-name">Type a name first.</Why>}
        </div>
      </form>
    </Dialog>
  );
}
