import type { Page } from "@playwright/test";

export interface OverlapResult {
  overlaps: string[];
  clipped: string[];
  off: string[];
  ellipsis: string[];
  ellipsisOutsideFact: string[];
  pageScrollX: boolean;
}

/*
 * The no-overlap check of screen/design/checks/no_overlap_check.py (the JS string), with the same logic:
 * text drawn over other text or over an icon, text cut off by a clipping box (a box that scrolls is not a
 * fault), text past the right edge, sideways page scroll, and text shortened with an ellipsis.
 * Text kept for screen readers only (class "sr", or the 1px clip pattern) is skipped.
 * One addition: ellipsisOutsideFact, the shortened text that is not inside .fact.two.
 */
export async function checkOverlap(page: Page, layer?: string): Promise<OverlapResult> {
  return page.evaluate((layer) => {
    const srOnly = (el: any) => { for (let e = el, i = 0; e && i < 3; e = e.parentElement, i++) { const cs = getComputedStyle(e);
        if (cs.position === 'absolute' && cs.clip !== 'auto' && e.getBoundingClientRect().width <= 1.5) return true; } return false; };
    const vis = (el: any) => { if (!el || !el.isConnected) return false; if (el.closest('.sr') || srOnly(el)) return false;
      const cs = getComputedStyle(el); if (cs.visibility === 'hidden' || cs.display === 'none') return false;
      return el.checkVisibility ? el.checkVisibility({checkOpacity: true, checkVisibilityCSS: true}) : true; };
    const inLayer = (el: any) => !layer || !!el.closest(layer);   // a layer (a dialog) is checked alone
    const boxes: any[] = [];
    const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
    let n: any; while ((n = walker.nextNode())) {
      if (!n.nodeValue.trim()) continue; const el = n.parentElement; if (!vis(el) || !inLayer(el)) continue;
      const r = document.createRange(); r.selectNodeContents(n);
      for (const q of r.getClientRects()) if (q.width > 1 && q.height > 1)
        boxes.push({kind: 'text', el, t: n.nodeValue.trim().slice(0, 28), x: q.left, y: q.top, r: q.right, b: q.bottom});
    }
    for (const s of document.querySelectorAll('svg')) { if (!vis(s) || !inLayer(s)) continue; const q = s.getBoundingClientRect();
      if (q.width > 1 && q.height > 1) boxes.push({kind: 'icon', el: s, t: '<icon>', x: q.left, y: q.top, r: q.right, b: q.bottom}); }
    const sy = window.scrollY;
    // what is really visible of each box: cut it by every clipping ancestor; a scroll box hides without it being a fault
    const clipped: string[] = [], off: string[] = [], live: any[] = [];
    for (const a of boxes) {
      let x = a.x, y = a.y, r = a.r, b = a.b, p: any = a.el.parentElement || a.el, scrollsX = false, gone = false, cut: string | null = null;
      for (p = a.kind === 'text' ? a.el : a.el.parentElement; p && p !== document.documentElement; p = p.parentElement) {
        const cs = getComputedStyle(p), ox = cs.overflowX, oy = cs.overflowY;
        if (ox === 'visible' && oy === 'visible') continue;
        const q = p.getBoundingClientRect();
        const scrollBox = /(auto|scroll)/.test(ox + oy);
        if (/(auto|scroll)/.test(ox)) scrollsX = true;
        const outside = r > q.right + 1.5 || x < q.left - 1.5 || b > q.bottom + 1.5 || y < q.top - 1.5;
        if (outside && !scrollBox && cs.textOverflow !== 'ellipsis' && !cut) cut = `"${a.t}" cut by <${p.tagName.toLowerCase()} class="${p.className}">`;
        x = Math.max(x, q.left); y = Math.max(y, q.top); r = Math.min(r, q.right); b = Math.min(b, q.bottom);
        if (r - x <= 1 || b - y <= 1) { gone = true; if (scrollBox) cut = null; break; }
      }
      if (a.kind === 'text' && cut) clipped.push(cut);
      if (gone) continue;
      if (a.kind === 'text' && !scrollsX && r > window.innerWidth + 1.5) off.push(`"${a.t}" runs to x=${Math.round(r)}`);
      live.push({...a, x, y, r, b});
    }
    const overlaps: string[] = [], seen = new Set<string>();
    for (let i = 0; i < live.length; i++) for (let j = i + 1; j < live.length; j++) {
      const a = live[i], c = live[j];
      if (a.kind === 'icon' && c.kind === 'icon') continue;
      if (a.el === c.el) continue;
      const w = Math.min(a.r, c.r) - Math.max(a.x, c.x), h = Math.min(a.b, c.b) - Math.max(a.y, c.y);
      if (w > 1.5 && h > 1.5) { const k = a.t + '|' + c.t; if (!seen.has(k)) { seen.add(k); overlaps.push(`"${a.t}" over "${c.t}" at y=${Math.round(a.y + sy)}`); } }
    }
    const shortened = [...document.querySelectorAll('*')].filter((e: any) => vis(e) && inLayer(e) && getComputedStyle(e).textOverflow === 'ellipsis' && e.scrollWidth > e.clientWidth + 1);
    const ell = shortened.map((e: any) => e.textContent.trim().slice(0, 40));
    const ellOutside = shortened.filter((e: any) => !e.closest('.fact.two')).map((e: any) => e.textContent.trim().slice(0, 40));
    return {overlaps, clipped: [...new Set(clipped)], off: [...new Set(off)], ellipsis: ell, ellipsisOutsideFact: ellOutside,
            pageScrollX: document.documentElement.scrollWidth > window.innerWidth + 1};
  }, layer);
}
