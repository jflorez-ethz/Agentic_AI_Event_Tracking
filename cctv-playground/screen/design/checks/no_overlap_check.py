# No-overlap check, as run on the guard screen artboards (Playwright, Chromium).
# For each page and width it reports: text drawn over other text or over an icon, text cut off by a clipping box
# (a box that scrolls is not a fault), text past the right edge, sideways page scroll, and text shortened with an ellipsis.
# Text kept for screen readers only (class "sr", or the 1px clip pattern) is skipped.
# Usage: python no_overlap_check.py PAGE [PAGE ...]     PAGE is an .html file or a URL
#        WIDTHS=320,360 HEIGHT=800 SHOTS=out/ python no_overlap_check.py ...
# Exit code 1 when any problem is found. Port this logic into the build's Playwright tests, for every screen and state.
import os, sys
from playwright.sync_api import sync_playwright

WIDTHS = "320,360,390,414,480,540,600,768,820,1024,1180,1280,1366,1440,1536,1680,1920,2560"
JS = r"""
() => {
  // text kept for screen readers only (the 1px clip pattern) is not on screen, so it cannot overlap or be cut
  const srOnly = el => { for (let e = el, i = 0; e && i < 3; e = e.parentElement, i++) { const cs = getComputedStyle(e);
      if (cs.position === 'absolute' && cs.clip !== 'auto' && e.getBoundingClientRect().width <= 1.5) return true; } return false; };
  const vis = el => { if (!el || !el.isConnected) return false; if (el.closest('.sr') || srOnly(el)) return false;
    const cs = getComputedStyle(el); if (cs.visibility === 'hidden' || cs.display === 'none') return false;
    return el.checkVisibility ? el.checkVisibility({checkOpacity: true, checkVisibilityCSS: true}) : true; };
  const boxes = [];
  const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  let n; while ((n = walker.nextNode())) {
    if (!n.nodeValue.trim()) continue; const el = n.parentElement; if (!vis(el)) continue;
    const r = document.createRange(); r.selectNodeContents(n);
    for (const q of r.getClientRects()) if (q.width > 1 && q.height > 1)
      boxes.push({kind: 'text', el, t: n.nodeValue.trim().slice(0, 28), x: q.left, y: q.top, r: q.right, b: q.bottom});
  }
  for (const s of document.querySelectorAll('svg')) { if (!vis(s)) continue; const q = s.getBoundingClientRect();
    if (q.width > 1 && q.height > 1) boxes.push({kind: 'icon', el: s, t: '<icon>', x: q.left, y: q.top, r: q.right, b: q.bottom}); }
  const sx = window.scrollX, sy = window.scrollY;
  // what is really visible of each box: cut it by every clipping ancestor; a scroll box hides without it being a fault
  const clipped = [], off = [], live = [];
  for (const a of boxes) {
    let x = a.x, y = a.y, r = a.r, b = a.b, p = a.el.parentElement || a.el, scrollsX = false, gone = false, cut = null;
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
  const overlaps = [], seen = new Set();
  for (let i = 0; i < live.length; i++) for (let j = i + 1; j < live.length; j++) {
    const a = live[i], c = live[j];
    if (a.kind === 'icon' && c.kind === 'icon') continue;
    if (a.el === c.el) continue;
    const w = Math.min(a.r, c.r) - Math.max(a.x, c.x), h = Math.min(a.b, c.b) - Math.max(a.y, c.y);
    if (w > 1.5 && h > 1.5) { const k = a.t + '|' + c.t; if (!seen.has(k)) { seen.add(k); overlaps.push(`"${a.t}" over "${c.t}" at y=${Math.round(a.y + sy)}`); } }
  }
  const ell = [...document.querySelectorAll('*')].filter(e => vis(e) && getComputedStyle(e).textOverflow === 'ellipsis' && e.scrollWidth > e.clientWidth + 1).map(e => e.textContent.trim().slice(0, 40));
  return {overlaps, clipped: [...new Set(clipped)], off: [...new Set(off)], ellipsis: ell,
          pageScrollX: document.documentElement.scrollWidth > window.innerWidth + 1, height: document.documentElement.scrollHeight};
}
"""

if __name__ == "__main__":
    pages = sys.argv[1:]
    widths = [int(x) for x in os.environ.get("WIDTHS", WIDTHS).split(",")]
    height = int(os.environ.get("HEIGHT", "1080"))
    shots = os.environ.get("SHOTS")
    total = 0
    with sync_playwright() as pw:
        b = pw.chromium.launch()
        for target in pages:
            url = target if "://" in target else "file://" + os.path.abspath(target)
            name = os.path.splitext(os.path.basename(target))[0]
            for w in widths:
                p = b.new_page(viewport={"width": w, "height": height})
                p.goto(url); p.wait_for_timeout(350)
                res = p.evaluate(JS)
                bad = len(res["overlaps"]) + len(res["clipped"]) + len(res["off"]) + (1 if res["pageScrollX"] else 0)
                total += bad
                print(("FAIL " if bad else "ok   ") + f"{name:24s} {w:5d}px  overlaps {len(res['overlaps'])}  cut {len(res['clipped'])}  off-edge {len(res['off'])}  side-scroll {'YES' if res['pageScrollX'] else 'no'}  ellipsis {len(res['ellipsis'])}")
                for k in ("overlaps", "clipped", "off"):
                    for item in res[k][:4]:
                        print("        ", k, item)
                if shots:
                    os.makedirs(shots, exist_ok=True); p.screenshot(path=os.path.join(shots, f"{name}-{w}.png"), full_page=True)
                p.close()
        b.close()
    print("TOTAL problems:", total)
    sys.exit(1 if total else 0)
