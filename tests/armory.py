"""The armoury behind the standings, and a ladder that never hides it.

The sheet used to grow with the ladder: past about ten names the way out ran
off the bottom with nothing able to scroll. Ten to a page now, a hundred in
all, and Back always on the screen.
"""
import re
import sys
from playwright.sync_api import sync_playwright
BASE = 'http://127.0.0.1:8787'
ok = fail = 0


def check(what, got, want):
    global ok, fail
    good = got == want
    ok += good; fail += (not good)
    print(('  PASS  ' if good else '  FAIL  ') + what + ('' if good else ': %r (wanted %r)' % (got, want)))


def ladder(n):
    return {'season': 1, 'running': True, 'past': [], 'standings': [
        {'name': 'Player%d' % (i + 1), 'wins': 3, 'losses': 2, 'elo': 1500 - i, 'rate': 60} for i in range(n)]}


LOOK = """() => { const q = s => document.querySelector(s).getBoundingClientRect();
  const v = q('#view-standings .view-in'), b = q('#stand-home'), w = q('#board'), T = __inner.TAV;
  return { back: b.top >= 0 && b.bottom <= innerHeight, share: (v.bottom - v.top) / innerHeight,
    rows: [...document.querySelectorAll('#board .rank')].filter(e => { const r = e.getBoundingClientRect();
      return r.top >= w.top - 1 && r.bottom <= w.bottom + 1; }).length,
    note: document.getElementById('board-more').hidden ? '' : document.getElementById('board-more').textContent,
    glints: (T.frames.glints || []).length, ticking: !!T.timer,
    blurb: !!document.querySelector('#view-standings .blurb') }; }"""

with sync_playwright() as pw:
    b = pw.chromium.launch(args=['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader'])
    for w, h in ((393, 852), (360, 640), (844, 390), (1440, 900)):
        for n in (4, 100):
            print('\n-- %dx%d, %d on the ladder --' % (w, h, n))
            pg = b.new_page(viewport={'width': w, 'height': h}); errs = []
            pg.on('pageerror', lambda e: errs.append(str(e)))
            pg.route('**/api/standings*', lambda r: r.fulfill(json=ladder(n)))
            pg.goto(BASE + '/'); pg.wait_for_function('() => window.__inner'); pg.wait_for_timeout(500)
            pg.click('#home-standings'); pg.wait_for_selector('#board .rank'); pg.wait_for_timeout(400)
            r = pg.evaluate(LOOK)
            check('Back is on the screen', r['back'], True)
            check('the paragraph is gone', r['blurb'], False)
            check('there is treasure to catch the light', r['glints'] > 8 and r['ticking'], True)
            if h > 600:
                check('ten, or all of them, without scrolling', r['rows'], min(n, 10))
            if n == 4:
                check('no count under a short ladder', r['note'], '')
            else:
                if h > 800:
                    check('the sheet leaves the room in sight', r['share'] < .62, True)
                pg.evaluate("() => { const d = document.getElementById('board'); d.scrollTop = d.scrollHeight; }")
                pg.wait_for_timeout(150)
                e = pg.evaluate(LOOK)
                check('it scrolls to the hundredth', e['note'].endswith('100 of 100'), True)
                check('and Back has not moved off', e['back'], True)
            moved = pg.evaluate("""() => { const T = __inner.TAV, c = T.cv.getContext('2d'); clearInterval(T.timer);
                const at = k => { c.putImageData(T.frames[0], 0, 0); __inner.roomGlint(c, T.frames.glints, k);
                  return c.getImageData(0, 0, T.cv.width, T.cv.height).data.join(); };
                const seen = new Set(); for (let k = 0; k < 12; k++) seen.add(at(k)); return seen.size > 3; }""")
            check('the glints move', moved, True)
            check('nothing threw', errs, [])
            pg.close()
    b.close()
src = open('src/vault.js').read()
check('the server sends up to a hundred', re.findall(r'ASC LIMIT (\d+)`', src), ['100', '100'])
print('\n%d passed, %d failed' % (ok, fail)); sys.exit(1 if fail else 0)
