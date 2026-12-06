import { useLayoutEffect, useState, type RefObject } from "react";
import { useMedia } from "./media";

/**
 * Where the Inbox puts the queue and the open alert side by side, each scrolling inside while the window stays still:
 * from 1100 px wide, and while the stage (the window less the header, the bands, the replay bar and the stage's padding) is at
 * least 320 px high. Below that the page scrolls as a whole and an open alert takes the stage; the queue comes back with
 * "Back to the queue". The CSS follows the class `side` that App puts on the screen's box (app.css).
 */
const WIDE = "(min-width:1100px)";
export const STAGE_MIN = 320;
/** The stage's own padding above and below (the design's 16 px). */
const STAGE_PADDING = 32;
/** Once the queue is beside the panel it stays there until the stage is lower than STAGE_MIN; to come back it needs this much more. */
const SLACK = 8;

/** True while the queue and the panel fit side by side. `box` is the screen's box: its children but `main` are the frame. */
export function useSideBySide(box: RefObject<HTMLElement | null>): boolean {
  const wide = useMedia(WIDE);
  const [room, setRoom] = useState(true);
  useLayoutEffect(() => {
    const el = box.current;
    if (!el) return;
    const frame = () => Array.from(el.children).filter((c) => c.tagName !== "MAIN" && getComputedStyle(c).position !== "fixed");
    const measure = () => {
      const stage = window.innerHeight - frame().reduce((sum, c) => sum + c.getBoundingClientRect().height, 0) - STAGE_PADDING;
      setRoom((was) => stage >= STAGE_MIN + (was ? 0 : SLACK));
    };
    const sizes = new ResizeObserver(measure);
    const watch = () => { sizes.disconnect(); frame().forEach((c) => sizes.observe(c)); measure(); };
    const added = new MutationObserver(watch);
    added.observe(el, { childList: true });
    window.addEventListener("resize", measure);
    watch();
    return () => { sizes.disconnect(); added.disconnect(); window.removeEventListener("resize", measure); };
  }, [box]);
  return wide && room;
}
