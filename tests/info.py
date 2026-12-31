# Info, and the two rooms behind it.
#
# The gate's standings button became Info, and standings moved down to a
# plank of its own beside the account. Behind Info are the card gallery --
# which is the catalogue that used to sit at the foot of the guide -- and
# the ranks, which are drawn off TIERS rather than written out, so the page
# cannot come to disagree with the board.
#
# What is worth testing here is mostly navigation and the fact that nothing
# was left behind in the guide, plus the two things a reader would notice
# first: that the ranks say the same numbers the game uses, and that the
# gallery is still legible once a card is opened. That last one is the
# reason this suite exists at all -- the numbers panel is a dark card and
# the rooms re-cut --cream to ink, so for a while it was ink on near-black
# and no audit saw it, because it is hidden until you hover or tap.

import sys
from playwright.sync_api import sync_playwright

BASE = 'http://127.0.0.1:8787'
passed = failed = 0


def check(what, got, want):
    global passed, failed
    ok = got == want
    passed, failed = passed + ok, failed + (not ok)
    print(('  PASS  ' if ok else '  FAIL  ') + what + ': ' + repr(got)
          + ('' if ok else ' (wanted ' + repr(want) + ')'))


def ok(what, cond):
    check(what, bool(cond), True)


# contrast of every line in a node, against the first solid colour above it
LUM = """(sel) => {
  const lum = c => { const [r,g,b] = c.match(/[\\d.]+/g).slice(0,3).map(Number);
    const f = v => { v/=255; return v<=.03928 ? v/12.92 : Math.pow((v+.055)/1.055,2.4); };
    return .2126*f(r)+.7152*f(g)+.0722*f(b); };
  const solid = e => { for (let n=e; n; n=n.parentElement) {
      const b = getComputedStyle(n).backgroundColor;
      if (b && !/rgba\\(0, 0, 0, 0\\)|transparent/.test(b)) {
        const a = Number((b.match(/[\\d.]+/g)||[])[3] ?? 1);
        if (a > .85) return b; } }
    return 'rgb(255,255,255)'; };
  const out = [];
  for (const d of document.querySelectorAll(sel)) {
    if (!d.textContent.trim()) continue;
    const a = lum(getComputedStyle(d).color) + .05, b = lum(solid(d)) + .05;
    out.push([d.textContent.trim().slice(0,40), Math.max(a,b)/Math.min(a,b)]);
  }
  return out;
}"""

shown = "(v) => !document.getElementById('view-' + v).hidden"

with sync_playwright() as pw:
    br = pw.chromium.launch(args=['--use-gl=angle', '--use-angle=swiftshader',
                                  '--enable-unsafe-swiftshader'])
    broke = []
    ctx = br.new_context(viewport={'width': 430, 'height': 900})
    page = ctx.new_page()
    page.on('pageerror', lambda e: broke.append(str(e)[:160]))
    page.goto(BASE + '/')
    page.wait_for_function('() => window.__inner', timeout=30000)
    page.wait_for_timeout(600)

    print('the gate')
    labels = page.evaluate(
        "() => [...document.querySelectorAll('#view-home .sp-menu button')]"
        ".map(b => [b.id, b.textContent.trim()])")
    ids = [a for a, _ in labels]
    check('the buttons, in order', ids,
          ['home-play', 'home-decks', 'home-info', 'home-guide',
           'home-standings', 'home-account'])
    check('info is labelled', dict(labels)['home-info'], 'INFO')
    # standings left the two-up row and stands full width, like the account
    widths = page.evaluate(
        "() => ['home-standings','home-account','home-info'].map("
        "  id => Math.round(document.getElementById(id).getBoundingClientRect().width))")
    check('standings is as wide as the account plank', widths[0], widths[1])
    ok('and wider than the one it replaced', widths[0] > widths[2])
    # the gate's entrance names its children one by one; a sixth must not
    # arrive before the board it sits on
    delays = page.evaluate(
        "() => [...document.querySelectorAll('#view-home .sp-menu > *')]"
        ".map(e => parseFloat(getComputedStyle(e).animationDelay))")
    ok('every plank waits for the board', all(d >= 0.8 for d in delays))
    ok('and they come up in order', delays == sorted(delays))

    print('the way in and out')
    page.click('#home-info')
    page.wait_for_timeout(400)
    ok('info opens', page.evaluate(shown, 'info'))
    page.click('#info-gallery')
    page.wait_for_timeout(900)
    ok('the gallery opens', page.evaluate(shown, 'gallery'))
    page.click('#gallery-back')
    page.wait_for_timeout(400)
    ok('and comes back to info, not home', page.evaluate(shown, 'info'))
    page.click('#info-ranks')
    page.wait_for_timeout(500)
    ok('the ranks open', page.evaluate(shown, 'ranks'))
    page.click('#ranks-back')
    page.wait_for_timeout(400)
    ok('and come back to info', page.evaluate(shown, 'info'))
    page.click('#info-back')
    page.wait_for_timeout(400)
    ok('info goes home', page.evaluate(shown, 'home'))

    print('the catalogue went with it')
    page.click('#home-guide')
    page.wait_for_timeout(700)
    check('the guide holds no cards',
          page.evaluate("() => document.querySelectorAll('#view-guide .catalog').length"), 0)
    ok('but still holds its prose',
       page.evaluate("() => document.querySelectorAll('#view-guide .bits section').length") >= 6)
    page.click('#guide-back')
    page.wait_for_timeout(300)
    page.click('#home-info')
    page.click('#info-gallery')
    page.wait_for_timeout(1200)
    cards = page.evaluate("() => document.querySelectorAll('#view-gallery .catalog .entry').length")
    deck = page.evaluate("() => __inner.DECK_ORDER.length")
    check('every card in the order is on the shelf', cards, deck)

    print('a card opened')
    page.evaluate("() => document.querySelectorAll('#view-gallery .catalog .entry')[1]"
                  ".classList.add('open')")
    page.wait_for_timeout(400)
    lines = page.evaluate(LUM, '#view-gallery .catalog .entry.open .tip div')
    ok('the numbers panel says something', len(lines) >= 3)
    faint = [[t, round(c, 2)] for t, c in lines if c < 4.5]
    check('and every line of it is readable', faint, [])

    print('the ranks')
    page.click('#gallery-back')
    page.click('#info-ranks')
    page.wait_for_timeout(500)
    rows = page.evaluate(
        "() => [...document.querySelectorAll('#view-ranks .tier')]"
        ".map(r => [r.querySelector('.nm').textContent, r.querySelector('.bd').textContent])")
    tiers = page.evaluate("() => __inner.TIERS")
    check('one rung per tier', len(rows), len(tiers))
    check('named as the game names them', [r[0] for r in rows], [t[1] for t in tiers])
    check('the top rung is open-ended', rows[0][1], str(tiers[0][0]) + ' and up')
    check('the bottom has no floor', rows[-1][1], 'under ' + str(tiers[-2][0]))
    # a band must start where the one above it leaves off, with no gap
    gaps = [i for i in range(1, len(tiers) - 1)
            if rows[i][1] != str(tiers[i][0]) + ' \u2013 ' + str(tiers[i - 1][0] - 1)]
    check('and the bands meet with no gap between them', gaps, [])
    # the names here must be the ones the board and the account print
    agree = page.evaluate(
        "() => __inner.TIERS.every(([f, n]) => __inner.tierOf(f) === n"
        " && __inner.tierOf(f + 49) === n)")
    ok('a standing on a rung is called by that rung', agree)

    print('it fits')
    for w, h in [(360, 640), (390, 844), (1440, 900)]:
        page.set_viewport_size({'width': w, 'height': h})
        page.wait_for_timeout(500)
        reach = page.evaluate("""() => {
            const i = document.querySelector('#view-ranks .view-in');
            const b = document.getElementById('ranks-back').getBoundingClientRect();
            const s = getComputedStyle(i).overflowY;
            // either it fits, or the panel it sits in can scroll to it
            return b.bottom <= innerHeight + 1
                || (s === 'auto' || s === 'scroll');
        }""")
        ok('back is reachable at %dx%d' % (w, h), reach)

    check('nothing threw', broke, [])
    ctx.close()
    br.close()

print('\n%d passed, %d failed' % (passed, failed))
sys.exit(1 if failed else 0)
