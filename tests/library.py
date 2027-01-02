"""The library behind Info, the ranks and the card gallery.

The two long pages once filled a phone from edge to edge: cards ran over the
frame at the top and the way out was cut off at the foot. Title and Back stay
put now, the middle scrolls, and the sheet stops short so the room shows.
"""
import sys
from playwright.sync_api import sync_playwright
BASE = 'http://127.0.0.1:8787'
ok = fail = 0


def check(what, got, want):
    global ok, fail
    good = got == want
    ok += good; fail += (not good)
    print(('  PASS  ' if good else '  FAIL  ') + what + ('' if good else ': %r (wanted %r)' % (got, want)))


LOOK = """([view, mid, back]) => { const q = s => document.querySelector(s).getBoundingClientRect();
  const v = q('#view-' + view + ' .view-in'), b = q('#' + back), T = __inner.TAV, e = document.querySelector(mid), m = e.getBoundingClientRect();
  return { back: b.top >= v.top && b.bottom <= v.bottom && b.bottom <= innerHeight, kept: m.top >= v.top && m.bottom <= b.top + 1,
    full: m.height > 60, share: (v.bottom - v.top) / innerHeight, room: T.cv.parentNode.id === 'view-' + view,
    owl: (T.frames.glints || []).some(g => g.lids), motes: (T.frames.glints || []).filter(g => g.mote).length > 9, ticking: !!T.timer }; }"""

with sync_playwright() as pw:
    b = pw.chromium.launch(args=['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader'])
    for w, h in ((393, 852), (360, 640), (844, 390), (768, 1024), (1440, 900)):
        print('\n-- %dx%d --' % (w, h))
        pg = b.new_page(viewport={'width': w, 'height': h}); errs = []
        pg.on('pageerror', lambda e: errs.append(str(e)))
        pg.goto(BASE + '/'); pg.wait_for_function('() => window.__inner'); pg.wait_for_timeout(500)
        pg.click('#home-info'); pg.wait_for_timeout(300)
        for view, mid, back in (('info', '#view-info .menu', 'info-back'), ('ranks', '#ranks-sheet', 'ranks-back'),
                                ('gallery', '#catalog', 'gallery-back')):
            if view != 'info':
                pg.click('#info-' + view); pg.wait_for_timeout(400)
            r = pg.evaluate(LOOK, [view, mid, back])
            for k in ('back', 'kept', 'full', 'room', 'owl', 'motes', 'ticking'):
                check(view + ': ' + k, r[k], True)
            if w < 400 and h > 800:
                check(view + ': the room shows round it', r['share'] < .68, True)
            if view != 'info':
                end = pg.evaluate("""s => { const e = document.querySelector(s); e.scrollTop = e.scrollHeight;
                    const l = e.lastElementChild.getBoundingClientRect(), r = e.getBoundingClientRect();
                    return l.bottom <= r.bottom + 1; }""", mid)
                check(view + ': it scrolls to its end', end, True)
                check(view + ': and Back is still there', pg.evaluate(LOOK, [view, mid, back])['back'], True)
                pg.click('#' + back); pg.wait_for_timeout(200)
        check('nothing threw', errs, [])
        pg.close()
    b.close()
print('\n%d passed, %d failed' % (ok, fail)); sys.exit(1 if fail else 0)
