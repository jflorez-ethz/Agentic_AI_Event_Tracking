import { useEffect, useRef, type RefObject } from "react";

/** The boxes of the stage that may scroll inside: the stage itself, the queue, the panel and its body. */
const SCROLLERS = ":scope > main, :scope > main .board, :scope > main .detail, :scope > main .dbody";

function scrollsInside(el: HTMLElement): boolean {
  const y = getComputedStyle(el).overflowY;
  return (y === "auto" || y === "scroll") && el.scrollHeight > el.clientHeight + 1;
}

/**
 * The open alert does not move on screen when a band above the stage appears, goes or changes height: the new-alert band,
 * Looking back, Camera status, a notice.
 *
 * After each change of the screen, and before the browser paints, the bands' total height is measured. When it changed by D:
 * - D < 0 (a band went): the space is held. `hold`, an empty box under the bands, takes the height the bands lost, so the stage
 *   and everything on it stays where it was. It keeps that height while the same card stays open.
 * - D > 0 (a band came): the held space is used first. What is left is scrolled away: the window, where the page scrolls as a
 *   whole; else each box of the stage that scrolls inside (the queue and the panel), so their content stays where it was.
 * The held space is given back when another card opens, when no card is open (or the view is not the Inbox), and when the window
 * changes size. `anchor` is the card open in the Inbox, or null. Changes while the fonts load are not made up for.
 */
export function useSteadyStage(box: RefObject<HTMLElement | null>, hold: RefObject<HTMLElement | null>, anchor: string | null): void {
  const anchorNow = useRef(anchor);
  anchorNow.current = anchor;
  useEffect(() => {
    const el = box.current;
    if (!el) return;
    const fonts = document.fonts;
    let last: { bands: number; anchor: string | null } | null = null;
    const held = () => parseFloat(hold.current?.style.height ?? "") || 0;
    const setHeld = (px: number) => { if (hold.current) hold.current.style.height = px >= 0.5 ? `${px}px` : ""; };
    const bands = () => Array.from(el.querySelectorAll<HTMLElement>(":scope > .band")).reduce((sum, b) => sum + b.getBoundingClientRect().height, 0);
    const rebase = () => { last = { bands: bands(), anchor: anchorNow.current }; };
    const giveBack = () => { if (held() > 0) setHeld(0); rebase(); };

    const check = () => {
      const card = anchorNow.current;
      if (last === null || card === null || last.anchor !== card || !el.querySelector(":scope > main")) { giveBack(); return; }
      if (fonts?.status === "loading") { rebase(); return; }
      const d = bands() - last.bands;
      if (Math.abs(d) < 0.5) return;
      if (d < 0) {
        setHeld(held() - d);
      } else {
        const used = Math.min(held(), d);
        setHeld(held() - used);
        const rest = d - used;
        if (rest >= 0.5) {
          if (document.documentElement.scrollHeight > window.innerHeight + 1) window.scrollBy(0, rest);
          else el.querySelectorAll<HTMLElement>(SCROLLERS).forEach((s) => { if (scrollsInside(s)) s.scrollTop += rest; });
        }
      }
      rebase();
    };

    // every change of the screen (a React commit) is seen in a microtask after it, before the browser paints
    const changes = new MutationObserver(check);
    changes.observe(el, { childList: true, subtree: true, characterData: true, attributes: true });
    window.addEventListener("resize", giveBack);
    fonts?.addEventListener("loadingdone", rebase);
    rebase();
    return () => { changes.disconnect(); window.removeEventListener("resize", giveBack); fonts?.removeEventListener("loadingdone", rebase); };
  }, [box, hold]);
}
