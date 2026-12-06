import type { TimelineMark } from "../state/types";

/**
 * The shape of one mark, with the colours of the tokens. The folded tape draws the diamond 19 px wide, a camera lane 18 px.
 * Every other shape is 15 px in both.
 */
export function Shape({ shape, lane = false }: { shape: TimelineMark["shape"]; lane?: boolean }) {
  switch (shape) {
    case "triangle":
      return <svg width="15" height="15" viewBox="0 0 12 12"><path d="M6 1l5.2 9.6H.8z" fill="var(--mark-high)" stroke="var(--mark-high-edge)" strokeWidth=".9" /></svg>;
    case "diamond": {
      const size = lane ? 18 : 19;
      return <svg width={size} height={size} viewBox="0 0 12 12"><path d="M6 .8L11.2 6 6 11.2.8 6z" fill="var(--medium)" stroke="var(--med-text)" strokeWidth="1" /></svg>;
    }
    case "ring":
      return <svg width="15" height="15" viewBox="0 0 14 14"><circle cx="7" cy="7" r="4.6" fill="var(--med-text)" stroke="var(--frame-text)" strokeWidth="2" /></svg>;
    case "hollow":
      return <svg width="15" height="15" viewBox="0 0 12 12"><path d="M6 1l5.2 9.6H.8z" fill="none" stroke="var(--mark-high-edge)" strokeWidth="1.3" /></svg>;
    case "dashed":
      return <svg width="15" height="15" viewBox="0 0 12 12"><path d="M6 1.6l4.6 8.4H1.4z" fill="none" stroke="var(--frame-sub)" strokeWidth="1.3" strokeDasharray="2 1.4" /></svg>;
  }
}
