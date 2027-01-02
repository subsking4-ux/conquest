"""The tavern behind the battle menu, the quest board on its wall, and no way
to read the enemy's purse.

Taking the enemy's panel out once left a closing tag behind, which threw the
board and the hand out of the page while every rule still passed, so the
match's own layout is measured here too.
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


with sync_playwright() as pw:
    b = pw.chromium.launch(args=['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader'])
    for w, h in ((390, 844), (360, 640), (844, 390), (768, 1024), (1024, 720), (1440, 900)):
        print('\n-- %dx%d --' % (w, h))
        pg = b.new_page(viewport={'width': w, 'height': h}); errs = []
        pg.on('pageerror', lambda e: errs.append(str(e)))
        pg.goto(BASE + '/'); pg.wait_for_function('() => window.__inner'); pg.wait_for_timeout(600)
        pg.click('#home-play'); pg.wait_for_timeout(250)
        r = pg.evaluate("""() => { const q = s => document.querySelector(s).getBoundingClientRect();
            const a = q('#hub-quests'), s = q('.qb-sign'), m = q('#view-hub .view-in'), c = __inner.TAV.cv;
            const d = c.getContext('2d').getImageData(0, 0, c.width, c.height).data;
            let red = 0, blue = 0; for (let i = 0; i < d.length; i += 4) { red += d[i]; blue += d[i + 2]; }
            return { seen: a.left >= 0 && s.top >= 0 && a.right <= innerWidth && a.bottom <= innerHeight,
              apart: a.bottom <= m.top || a.right <= m.left,
              middle: Math.abs((m.left + m.right) / 2 - innerWidth / 2) < 2,
              notes: [...document.querySelectorAll('.qb-note i')].map(e => e.textContent),
              fits: [...document.querySelectorAll('.qb-note')].every(e => e.scrollWidth <= e.clientWidth + 1),
              warm: red > blue * 1.5, ticking: !!__inner.TAV.timer }; }""")
        for k, want in (('seen', True), ('apart', True), ('middle', True), ('fits', True), ('warm', True),
                        ('ticking', True), ('notes', ['0/3', '0/10', '0/5'])):
            check('board and room: ' + k, r[k], want)
        pg.click('#hub-quests'); pg.wait_for_timeout(150)
        check('the board opens the quests', pg.evaluate("() => !document.getElementById('view-quests').hidden"), True)
        pg.evaluate("() => __inner.go('match')"); pg.wait_for_timeout(200)
        m = pg.evaluate("""() => { const wrap = document.querySelector('.wrap');
            return { in: ['.topbar', '.stage', '.tray'].every(s => wrap.contains(document.querySelector(s))),
              spy: !!document.querySelector('#spytoggle,#spy'), timer: __inner.TAV.timer }; }""")
        check('the match is still one piece', m['in'], True)
        check("no enemy purse to open", m['spy'], False)
        check('the fire stops when you leave', m['timer'], 0)
        check('nothing threw', errs, [])
        pg.close()
    b.close()
print('\n%d passed, %d failed' % (ok, fail)); sys.exit(1 if fail else 0)
