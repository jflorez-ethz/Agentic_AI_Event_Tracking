import type { Page } from "@playwright/test";

export interface ScrollResult {
  /** The page scrolls: the document is taller than the window. */
  pageScrolls: boolean;
  /** Where a scroll ends well after the last thing that is drawn: empty space to scroll through. */
  emptyEnds: string[];
  /** Things inside main that scroll while the page scrolls too: only one thing may scroll at a time. One entry for each. */
  nested: string[];
  /** The height the page needs: the frame (header, bands, replay bar) plus main down to the last thing that is drawn in it. */
  pageNeeds: number;
}

/** The most empty space, in px, that may sit at the end of what scrolls. */
export const EMPTY_MAX = 40;

/*
 * Two facts about what scrolls:
 *  - The page: when it scrolls, `main` must end no more than 40 px (plus its own bottom padding) after the bottom of the
 *    last visible content inside it.
 *  - The page may not be taller than the screen's own box (.gs): something placed outside the flow can reach past its end.
 *  - Every element that scrolls (overflow-y auto or scroll, and content taller than the box): its scroll end (scrollHeight
 *    minus its bottom padding) must be no more than 40 px after the bottom of the last visible content inside it, measured
 *    in its own scroll coordinates.
 *
 *  - Only one thing scrolls at a time: when the page scrolls, no element inside main (main itself too) may scroll as well.
 *    A box placed over the page (position fixed, a dialog) is a layer of its own and is not looked at, and neither is a text
 *    field (textarea): a long note scrolls inside its own rows.
 *
 * Visible content is text that is drawn (not .sr, not the 1px clip pattern), img, svg, video, canvas, input, select, textarea
 * and button boxes, and any box with a border or a background of its own. Hidden things do not count.
 * One more rule, so that a tall box with little in it cannot hide an empty end: a box that has content in it counts only
 * to the bottom of that content (plus its own padding and border) when it is more than 40 px taller than that.
 * Something that clips (overflow other than visible) cuts what is inside it at its own edge. Fixed boxes (dialogs over the
 * page) are not part of the page and are skipped.
 */
export async function checkScroll(page: Page): Promise<ScrollResult> {
  return page.evaluate((max) => {
    const doc = document.documentElement;
    const srOnly = (el: Element) => {
      for (let e: Element | null = el, i = 0; e && i < 3; e = e.parentElement, i++) {
        const cs = getComputedStyle(e);
        if (cs.position === "absolute" && cs.clip !== "auto" && e.getBoundingClientRect().width <= 1.5) return true;
      }
      return false;
    };
    const shown = (el: Element) => {
      if (el.closest(".sr") || srOnly(el)) return false;
      const cs = getComputedStyle(el);
      if (cs.display === "none" || cs.visibility === "hidden") return false;
      const r = el.getBoundingClientRect();
      if (r.width < 1 || r.height < 1) return false;
      return (el as any).checkVisibility ? (el as any).checkVisibility({ checkOpacity: true, checkVisibilityCSS: true }) : true;
    };
    const px = (v: string) => parseFloat(v) || 0;
    const transparent = (c: string) => c === "transparent" || /^rgba\(.*,\s*0\)$/.test(c) || c === "rgba(0, 0, 0, 0)";
    const edge = (cs: CSSStyleDeclaration) =>
      ["Top", "Right", "Bottom", "Left"].some((s) => px((cs as any)[`border${s}Width`]) > 0 && (cs as any)[`border${s}Style`] !== "none" && !transparent((cs as any)[`border${s}Color`]));
    const LEAF = new Set(["IMG", "SVG", "VIDEO", "CANVAS", "INPUT", "SELECT", "TEXTAREA", "BUTTON"]);
    const name = (el: Element) => `<${el.tagName.toLowerCase()}${typeof el.className === "string" && el.className.trim() ? ` class="${el.className.trim()}"` : ""}>`;

    /** The bottom (viewport y) of what is drawn inside `el` (and of `el` itself when it is a box), or -Infinity. `root` is not a box here. */
    function bottomOf(el: Element, root: Element): number {
      if (el !== root) {
        if (!shown(el)) return -Infinity;
        if (getComputedStyle(el).position === "fixed") return -Infinity;
      }
      const cs = getComputedStyle(el);
      const r = el.getBoundingClientRect();
      let inner = -Infinity;
      const leaf = el !== root && LEAF.has(el.tagName.toUpperCase());   // a button, an image: one box, what is inside it is not looked at
      if (leaf) inner = r.bottom;
      for (const node of leaf ? [] : Array.from(el.childNodes)) {
        if (node.nodeType === Node.TEXT_NODE) {
          if (!node.nodeValue?.trim()) continue;
          const range = document.createRange();
          range.selectNodeContents(node);
          for (const q of Array.from(range.getClientRects())) if (q.width > 1 && q.height > 1) inner = Math.max(inner, q.bottom);
        } else if (node.nodeType === Node.ELEMENT_NODE) {
          inner = Math.max(inner, bottomOf(node as Element, root));
        }
      }
      if (el === root) return inner;
      const clips = cs.overflowY !== "visible";
      if (clips && inner > r.bottom) inner = r.bottom;
      const box = edge(cs) || !transparent(cs.backgroundColor);
      if (!box || leaf) return inner;
      if (inner === -Infinity) return r.bottom;
      const below = px(cs.borderBottomWidth) + px(cs.paddingBottom);
      return r.bottom - below - inner <= max ? Math.max(inner, r.bottom) : inner + below;
    }

    const emptyEnds: string[] = [];
    const nested: string[] = [];
    let pageNeeds = doc.scrollHeight;
    const pageScrolls = doc.scrollHeight > window.innerHeight + 1;

    // the page
    const main = document.querySelector("main");
    if (pageScrolls && main) {
      const cs = getComputedStyle(main);
      const last = bottomOf(main, main);
      if (last > -Infinity) {
        const rest = main.getBoundingClientRect().bottom - px(cs.paddingBottom) - px(cs.borderBottomWidth) - last;
        pageNeeds = doc.scrollHeight - Math.max(0, rest);
        if (rest > max) emptyEnds.push(`page: main ends ${Math.round(rest)} px after its content`);
      }
    }

    // the page may not be taller than the screen's own box: a box placed outside the flow (position absolute, like the text kept for
    // screen readers) inside a box that scrolls is not clipped by it, and it can reach below the end of the screen
    const screen = document.querySelector(".gs");
    if (pageScrolls && screen) {
      const past = doc.scrollHeight - (screen.getBoundingClientRect().bottom + window.scrollY);
      if (past > 1) { emptyEnds.push(`page: a box placed outside the flow reaches ${Math.round(past)} px past the end of the screen`); pageNeeds = Math.min(pageNeeds, doc.scrollHeight - past); }
    }

    // every element that scrolls
    for (const el of Array.from(document.body.querySelectorAll("*"))) {
      const cs = getComputedStyle(el);
      if (cs.overflowY !== "auto" && cs.overflowY !== "scroll") continue;
      if (!shown(el)) continue;
      if (el.scrollHeight <= el.clientHeight + 1) continue;
      // a second scroll bar: something inside main scrolls while the page scrolls too (a box over the page is a layer of its own)
      // (the text of a note field that scrolls inside its own two rows is the field's, not a region of the screen)
      if (pageScrolls && main && main.contains(el) && el.tagName !== "TEXTAREA" && !(el.closest(".backdrop") || getComputedStyle(el).position === "fixed")) {
        nested.push(`${name(el)} scrolls (${el.scrollHeight} px in ${el.clientHeight} px) while the page scrolls too`);
      }
      const last = bottomOf(el, el);
      if (last === -Infinity) continue;
      const r = el.getBoundingClientRect();
      const inScroll = last - r.top - px(cs.borderTopWidth) + el.scrollTop;
      const end = el.scrollHeight - px(cs.paddingBottom);
      if (end - inScroll > max) emptyEnds.push(`${name(el)} scrolls to ${Math.round(end)} px and its content ends at ${Math.round(inScroll)} px`);
    }

    return { pageScrolls, emptyEnds, nested, pageNeeds: Math.round(pageNeeds) };
  }, EMPTY_MAX);
}
