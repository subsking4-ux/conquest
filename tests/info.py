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

import io as _io
import sys

from PIL import Image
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


# Contrast, measured off the rendered page rather than off the cascade.
# Walking up for the first solid ancestor colour is what a stylesheet says,
# not what the screen shows: the back of a card has no background of its
# own and sits on a gradient, which has no backgroundColor at all, so that
# walk goes straight past the paper and lands on the night behind it and
# calls legible ink 1.65. The paper is photographed instead, with the text
# taken out of the picture so only what is under it is sampled.
BOXES = """(sel) => [...document.querySelectorAll(sel)]
  .filter(d => d.textContent.trim())
  .map(d => { const r = d.getBoundingClientRect();
    return { t: d.textContent.trim().slice(0,40), fg: getComputedStyle(d).color,
             box: [Math.round(r.left), Math.round(r.top),
                   Math.round(r.right), Math.round(r.bottom)] }; })"""
INK = "(sel, on) => { for (const d of document.querySelectorAll(sel))" \
      " d.style.color = on ? '' : 'transparent'; }"


def _lum(c):
    def f(v):
        v /= 255
        return v / 12.92 if v <= .03928 else ((v + .055) / 1.055) ** 2.4
    return .2126 * f(c[0]) + .7152 * f(c[1]) + .0722 * f(c[2])


def contrast(page, sel):
    """(text, ratio) for each line matching sel, off the pixels."""
    rows = page.evaluate(BOXES, sel)
    if not rows:
        return []
    page.evaluate(INK, [sel, False])
    page.wait_for_timeout(150)
    shot = Image.open(_io.BytesIO(page.screenshot())).convert('RGB')
    page.evaluate(INK, [sel, True])
    out = []
    for r in rows:
        x0, y0, x1, y1 = r['box']
        x0, y0 = max(0, x0), max(0, y0)
        x1, y1 = min(shot.width, x1), min(shot.height, y1)
        if x1 - x0 < 2 or y1 - y0 < 2:
            continue
        bg = shot.crop((x0, y0, x1, y1)).resize((1, 1), Image.BOX).getpixel((0, 0))
        fg = [int(v) for v in r['fg'].replace('rgba', 'rgb').split('(')[1]
              .split(')')[0].split(',')[:3]]
        a, b = _lum(fg) + .05, _lum(bg) + .05
        out.append([r['t'], max(a, b) / min(a, b)])
    return out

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

    print('a card turned over')
    # the shelf keeps its scroll between visits, and a card measured off
    # the top of the window is clipped to nothing rather than read
    page.evaluate("() => { const e = document.querySelectorAll("
                  "'#view-gallery .catalog .entry')[1];"
                  " e.classList.add('open');"
                  " e.scrollIntoView({ block: 'center' }); }")
    page.wait_for_timeout(600)
    turned = page.evaluate(
        "() => { const e = document.querySelectorAll('#view-gallery .entry')[1];"
        " return [getComputedStyle(e.querySelector('.tip')).display,"
        " getComputedStyle(e.querySelector('.say')).display,"
        " getComputedStyle(e.querySelector('.tip')).position]; }")
    check('the numbers take the description\'s place', turned[:2], ['block', 'none'])
    check('in the flow, not hanging over the list', turned[2], 'static')
    lines = contrast(page, '#view-gallery .catalog .entry.open .tip div')
    ok('the back of the card says something', len(lines) >= 3)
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
