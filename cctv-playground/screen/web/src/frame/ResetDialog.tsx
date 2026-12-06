import { useState } from "react";
import { Dialog } from "../ui/Dialog";

interface Props {
  /** The time the recording starts again, as the clock shows it. */
  start: string;
  /** Resolves to null when the session was reset, else to the sentence to show. */
  onConfirm: () => Promise<string | null>;
  onCancel: () => void;
}

/** "Reset this session?" Asked first: it clears the session log and starts the recording again. */
export function ResetDialog({ start, onConfirm, onCancel }: Props) {
  const [refusal, setRefusal] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const confirm = async () => {
    if (busy) return;
    setBusy(true);
    setRefusal(await onConfirm());
    setBusy(false);
  };
  return (
    <Dialog labelledBy="rse1" role="alertdialog" onCancel={onCancel} initialFocus="[data-cancel]">
      <h2 id="rse1">Reset this session?</h2>
      <p>The session log is cleared: every acknowledge, close and opened card of this session. The recording starts again at {start}. The recorded run and the rules are not touched.</p>
      {refusal && <p className="hint" role="alert">{refusal}</p>}
      <div className="btns">
        <button type="button" className="btn main auto" aria-disabled={busy ? "true" : undefined} onClick={confirm}>Reset session</button>
        <button type="button" className="btn auto" data-cancel onClick={onCancel}>Cancel</button>
      </div>
    </Dialog>
  );
}
