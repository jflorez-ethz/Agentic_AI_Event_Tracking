# Rendered contrast audit, as run on the guard screen artboards (Playwright, Chromium).
# Every visible text node's colour against the nearest solid ground behind it: 4.5:1, or 3:1 for text of 24px (18.66px bold) and larger.
# Usage: python contrast_audit.py PAGE [PAGE ...]     PAGE is an .html file or a URL. Exit code 1 when a pair is under its limit.
import json, os, sys
from playwright.sync_api import sync_playwright
JS = r"""
() => {
  const lum = c => { const [r,g,b] = c.map(v => { v/=255; return v<=0.03928 ? v/12.92 : Math.pow((v+0.055)/1.055, 2.4); }); return 0.2126*r+0.7152*g+0.0722*b; };
  const parse = s => { const m = s.match(/rgba?\(([^)]+)\)/); if (!m) return null; const p = m[1].split(/[ ,\/]+/).map(Number); return {c: p.slice(0,3), a: p.length > 3 ? p[3] : 1}; };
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
"""
if __name__ == "__main__":
    bad = 0
    with sync_playwright() as pw:
        b = pw.chromium.launch()
        for target in sys.argv[1:]:
            url = target if "://" in target else "file://" + os.path.abspath(target)
            p = b.new_page(viewport={"width": 1920, "height": 1080})
            p.goto(url); p.wait_for_timeout(300)
            res = p.evaluate(JS); bad += len(res)
            print(("FAIL " if res else "ok   ") + os.path.basename(target), "" if not res else json.dumps(res)[:800])
            p.close()
        b.close()
    print("text and ground pairs under their limit:", bad)
    sys.exit(1 if bad else 0)
