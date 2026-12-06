// Small pure helpers of the close form and the report block.

/** The first sentence of a procedure with a small first letter ("A guard checks it." becomes "a guard checks it."). */
export function firstSentenceSmall(text: string): string {
  const sentence = text.split(/(?<=\.)\s/)[0] ?? "";
  const word = sentence.split(" ")[0] ?? "";
  return /^[A-Z][a-z]*$/.test(word) ? sentence.charAt(0).toLowerCase() + sentence.slice(1) : sentence;
}

const NOT_DRAFTED = "The report text was not drafted.";

/** The server's sentence of a failed draft: the bold lead, and the reason after it. */
export function draftFailure(message: string): { lead: string; rest: string } {
  return message.startsWith(NOT_DRAFTED)
    ? { lead: NOT_DRAFTED, rest: message.slice(NOT_DRAFTED.length).trim() }
    : { lead: NOT_DRAFTED, rest: message };
}

export interface Answer {
  what: "real" | "false_alarm" | null;
  reason: string;
  note: string;
  other: string;           // the reason that needs a note
  onShift: string | null;
}

/** What is missing before the close button works, as the sentence beside it, or null when nothing is. The first missing thing is named. */
export function closeMissing(a: Answer): string | null {
  if (!a.what) return "Choose what it was first.";
  if (!a.reason) return "Choose a reason first.";
  if (a.reason === a.other && a.note.trim() === "") return `Write a note first: the reason is \u201c${a.other}\u201d.`;
  if (!a.onShift) return "Set the name on shift first.";
  return null;
}

/** The close button is on when an answer and a reason are chosen, a name is on shift, and Other has a note. */
export function readyToClose(a: Answer): boolean {
  return closeMissing(a) === null;
}

/** The form that is open in "Your part": the close form (with the answer chosen so far), or the Not right form. */
export type Form = { kind: "close"; what: "real" | "false_alarm" | null } | { kind: "not_right" };

/** What the panel gives its parts to answer an alert: the open form, the answers, and the name on shift. */
export interface Answering {
  form: Form | null;
  refusal: string | null;           // the server's sentence after a refused answer, shown where the form was
  onShift: string | null;
  reasons: { real: string[]; false_alarm: string[] };
  other: string;
  setWhat: (what: "real" | "false_alarm") => void;
  openClose: () => void;
  openNotRight: () => void;
  confirm: () => void;
  /** Resolves to null when the card was closed, else to the sentence to show in the form. */
  submitClose: (what: "real" | "false_alarm", reason: string, note: string, same: boolean) => Promise<string | null>;
  submitNotRight: (why: string) => Promise<string | null>;
  cancel: () => void;
  changeName: () => void;
  /** The id of the close form, so that a button outside it can submit it. */
  formId: string;
  /** The bar at the bottom of the panel where the close form's buttons go, or null where the buttons stay in the form. */
  bar: HTMLElement | null;
}

/** The card the "Next alert" button of a closed card opens: the first strip of the first bay, else of "Acknowledged, not closed". */
export function nextAlert(state: { groups: { strips: { card: string; title: string }[] }[]; acknowledged: { card: string; title: string }[] }): { card: string; text: string } | null {
  const first = state.groups.flatMap((g) => g.strips)[0] ?? state.acknowledged[0];
  return first ? { card: first.card, text: `Next alert: ${first.card}, ${first.title}` } : null;
}
