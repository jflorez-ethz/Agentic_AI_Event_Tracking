import type { Page } from "@playwright/test";

/** One pair of a text colour and its ground that is under its limit. */
export interface Pair {
  text: string;
  color: string;
  bg: string;
  ratio: string;
  need: number;
  cls: string;
  grad: boolean;
}

/**
 * The rendered contrast audit of screen/design/checks/contrast_audit.py, with the same logic: every visible text node's
 * colour against the nearest solid ground behind it; 4.5 to 1, or 3 to 1 for text of 24 px and larger (18.66 px and bold).
 */
const AUDIT = `
() => {
  const lum = c => { const [r,g,b] = c.map(v => { v/=255; return v<=0.03928 ? v/12.92 : Math.pow((v+0.055)/1.055, 2.4); }); return 0.2126*r+0.7152*g+0.0722*b; };
  const parse = s => { const m = s.match(/rgba?\\(([^)]+)\\)/); if (!m) return null; const p = m[1].split(/[ ,\\/]+/).map(Number); return {c: p.slice(0,3), a: p.length > 3 ? p[3] : 1}; };
  const out = []; const seen = new Set();
  const w = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT); let n;
  while ((n = w.nextNode())) {
    if (!n.nodeValue.trim()) continue; const el = n.parentElement; if (!el || el.closest('.sr')) continue;
    const cs = getComputedStyle(el); if (cs.visibility === 'hidden' || cs.display === 'none') continue;
    const r = el.getBoundingClientRect(); if (r.width <= 1.5 || r.height <= 1.5) continue;
    const fg = parse(cs.color); if (!fg) continue;
    let bg = null, e = el, grad = false;
    while (e) { const b = getComputedStyle(e); if (b.backgroundImage !== 'none') grad = true; const p = parse(b.backgroundColor); if (p && p.a > 0.99) { bg = p.c; break; } e = e.parentElement; }
    if (!bg) bg = [255,255,255];
    const L1 = lum(fg.c), L2 = lum(bg); const ratio = (Math.max(L1,L2)+0.05)/(Math.min(L1,L2)+0.05);
    const size = parseFloat(cs.fontSize), bold = parseInt(cs.fontWeight) >= 700; const need = (size >= 24 || (size >= 18.66 && bold)) ? 3 : 4.5;
    if (ratio < need) { const k = cs.color + '|' + bg.join(',') ; if (!seen.has(k)) { seen.add(k); out.push({text: n.nodeValue.trim().slice(0,40), color: cs.color, bg: 'rgb(' + bg.join(',') + ')', ratio: ratio.toFixed(2), need, cls: el.className, grad}); } }
  }
  return out;
}
`;

/** The pairs of text colour and ground on the page that are under their limit. An empty list is a pass. */
export function contrastPairs(page: Page): Promise<Pair[]> {
  return page.evaluate(`(${AUDIT})()`) as Promise<Pair[]>;
}
