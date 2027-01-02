"""The keep by night behind the gate menu.

The scenery is painted now; the gate itself is as it was. Every door has to be
on the screen and go where it says at every size -- on a phone held sideways
the last of them used to be under the edge with nothing able to scroll.
"""
import sys
from playwright.sync_api import sync_playwright
BASE = 'http://127.0.0.1:8787'
ok = fail = 0
DOORS = {'home-play': 'hub', 'home-info': 'info', 'home-guide': 'guide', 'home-standings': 'standings'}


def check(what, got, want):
    global ok, fail
    good = got == want
    ok += good; fail += (not good)
    print(('  PASS  ' if good else '  FAIL  ') + what + ('' if good else ': %r (wanted %r)' % (got, want)))


with sync_playwright() as pw:
    b = pw.chromium.launch(args=['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader'])
    for w, h in ((393, 852), (360, 640), (844, 390), (667, 375), (768, 1024), (1440, 900)):
        print('\n-- %dx%d --' % (w, h))
        pg = b.new_page(viewport={'width': w, 'height': h}); errs = []
        pg.on('pageerror', lambda e: errs.append(str(e)))
        pg.goto(BASE + '/'); pg.wait_for_function('() => window.__inner'); pg.wait_for_timeout(1900)
        r = pg.evaluate("""() => { const T = __inner.TAV, c = T.cv, bs = [...document.querySelectorAll('.sp-menu button')];
            const box = bs.map(e => e.getBoundingClientRect()), g = T.frames.glints || [];
            return { doors: bs.length, seen: box.every(q => q.top >= 0 && q.bottom <= innerHeight && q.left >= 0 && q.right <= innerWidth && q.height >= 36),
              apart: box.every((p, i) => box.every((q, j) => i >= j || p.right <= q.left || q.right <= p.left || p.bottom <= q.top || q.bottom <= p.top)),
              parts: ['.sp-banner', '.sp-title', '.sp-board'].every(s => document.querySelector(s).getBoundingClientRect().height > 10),
              here: c.parentNode.id, stars: g.filter(s => s.sky).length > 8, embers: g.filter(s => s.c).length > 5, shooting: g.some(s => s.shoot), ticking: !!T.timer,
              wide: document.getElementById('view-home').scrollWidth <= innerWidth }; }""")
        check('six doors', r['doors'], 6)
        for k in ('seen', 'apart', 'parts', 'stars', 'embers', 'shooting', 'ticking', 'wide'):
            check(k, r[k], True)
        check('the scene is behind the gate', r['here'], 'view-home')
        frames = pg.evaluate("""() => { const T = __inner.TAV, s = new Set(T.frames.map(f => { let n = 0; for (let i = 0; i < f.data.length; i += 4) n = (n * 31 + f.data[i]) >>> 0; return n; })); return s.size; }""")
        check('flags and fire move', frames > 4, True)
        for door, to in DOORS.items():
            pg.click('#' + door); pg.wait_for_timeout(120)
            check(door + ' opens', pg.evaluate("v => !document.getElementById('view-' + v).hidden", to), True)
            pg.evaluate("() => __inner.go('home')")
        again = pg.evaluate("() => { __inner.go('info'); const a = __inner.TAV.frames; __inner.go('home'); const h = __inner.TAV.frames; __inner.go('info'); return __inner.TAV.frames === a && h !== a; }")
        check('a room you walk back into is not painted twice', again, True)
        pg.evaluate("() => __inner.go('match')")
        check('and it all stops in a match', pg.evaluate("() => __inner.TAV.timer"), 0)
        check('nothing threw', errs, [])
        pg.close()
    b.close()
print('\n%d passed, %d failed' % (ok, fail)); sys.exit(1 if fail else 0)
