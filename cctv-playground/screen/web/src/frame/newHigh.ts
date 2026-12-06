// The words of the new-alert band. Pure: the band itself is drawn in Bands.tsx.
import { span } from "../state/time";
import type { NewHigh } from "../state/types";

export interface BandWords {
  strong: string;   // the bold start: "New high alert, 2 s ago." or "2 new high alerts."
  text: string;     // the rest of the sentence
  open: string;     // the card the link opens: the newest
  label: string;    // the words of the link
}

/**
 * The alerts the band still names: those later than the time of the newest one the guard hid.
 * A hidden time later than the front belongs to a replay that has started again, so it hides nothing.
 */
export function shownHigh(newHigh: NewHigh[], hiddenAt: number | null, front: number): NewHigh[] {
  return hiddenAt === null || hiddenAt > front ? newHigh : newHigh.filter((n) => n.at > hiddenAt);
}

/** What the band says, or null when there is nothing to say. `front` is the replay front in seconds. */
export function bandFor(newHigh: NewHigh[], hiddenAt: number | null, front: number, soundOn: boolean): BandWords | null {
  const shown = shownHigh(newHigh, hiddenAt, front);
  if (!shown.length) return null;
  const newest = shown.reduce((a, b) => (b.at > a.at ? b : a));
  const ago = span(front - newest.at);
  const what = `${newest.title}, ${newest.camera} ${newest.area}.`;
  const end = soundOn ? "" : " The sound is off.";
  if (shown.length === 1) {
    return { strong: `New high alert, ${ago} ago.`, text: `${what}${end}`, open: newest.card, label: `Open ${newest.card}` };
  }
  return { strong: `${shown.length} new high alerts.`, text: `The newest, ${ago} ago: ${what}${end}`, open: newest.card, label: "Open the newest" };
}

/**
 * What a screen reader gets from the band. The band shows "2 s ago", which changes every second while the replay plays; a
 * screen reader that read it again each second would never stop. So the spoken words name the alert's own time instead, and
 * they change only when a new alert arrives. `clockOf` writes a second of the run as a clock time.
 */
export function spokenFor(newHigh: NewHigh[], hiddenAt: number | null, front: number, soundOn: boolean, clockOf: (s: number) => string): string | null {
  const shown = shownHigh(newHigh, hiddenAt, front);
  if (!shown.length) return null;
  const newest = shown.reduce((a, b) => (b.at > a.at ? b : a));
  const what = `${newest.title}, ${newest.camera} ${newest.area}.`;
  const end = soundOn ? "" : " The sound is off.";
  const at = clockOf(newest.at);
  return shown.length === 1
    ? `New high alert at ${at}. ${what}${end}`
    : `${shown.length} new high alerts. The newest came at ${at}: ${what}${end}`;
}
