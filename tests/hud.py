"""The resource readout has to look alive.

Gold arrives at a tenth of one a second and gems at a thirtieth. Floored to
whole numbers, the gold figure sits unchanged for ten seconds and the gem
figure for thirty, which reads as a frozen display rather than a slow
economy -- it was reported as a phone bug, and it happened on every machine.

The numbers stay whole, because costs are whole and that is what a player
reasons about. Underneath each one a sliver shows how much of the next has
been earned, so the readout moves every frame.
"""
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


def main():
    with sync_playwright() as pw:
        b = pw.chromium.launch(args=['--use-gl=angle', '--use-angle=swiftshader',
                                     '--enable-unsafe-swiftshader'])
        for tag, w, h, touch in (('phone', 390, 844, True), ('laptop', 1440, 900, False)):
            print('\n-- ' + tag + ' --')
            ctx = b.new_context(viewport={'width': w, 'height': h},
                                has_touch=touch, is_mobile=touch)
            page = ctx.new_page()
            page.goto(BASE + '/?play=1')
            page.wait_for_function('() => window.__inner && window.__inner.G', timeout=30000)
            page.wait_for_timeout(500)
            page.evaluate('() => { __inner.G.you.gold = 0; }')

            seen = []
            for _ in range(5):
                page.wait_for_timeout(600)
                seen.append(page.evaluate(
                    "() => document.getElementById('r-goldtick').style.width"))
            check('the gold sliver advances every time it is looked at',
                  all(seen[i] != seen[i + 1] for i in range(len(seen) - 1)), True)
            check('and it climbs rather than wanders',
                  [float(s.rstrip('%')) for s in seen]
                  == sorted(float(s.rstrip('%')) for s in seen), True)

            # whole numbers are what a player spends, so they stay whole
            check('the figure itself is a whole number',
                  page.evaluate("() => /^\\d+$/.test(document.getElementById('r-gold').textContent)"),
                  True)
            # and it resets as the next one is earned, never running past full
            over = page.evaluate("""() => { __inner.G.you.gold = 4.75; return new Promise(r =>
                requestAnimationFrame(() => requestAnimationFrame(() => r({
                    num: document.getElementById('r-gold').textContent,
                    tick: document.getElementById('r-goldtick').style.width })))); }""")
            check('four and three quarters reads as four', over['num'], '4')
            # the economy does not stop while the test looks, so a frame or
            # two of income lands between setting the figure and reading it
            along = float(over['tick'].rstrip('%'))
            check('with the sliver three quarters along', 75 <= along <= 79, True)

            # --- the tubes beside the keep ---
            # These sat empty for a whole match on a real iPhone while the
            # same figures animated in Chrome: the width is rewritten every
            # frame, and a 100ms transition restarted that often never leaves
            # its start value on WebKit. Nothing to smooth, so no transition.
            check('the tube has no transition to restart',
                  page.evaluate("() => getComputedStyle("
                                "document.getElementById('tick-gold')).transitionDuration"),
                  '0s')
            tube = page.evaluate("""() => {
                __inner.G.you.gold = 3.6; __inner.G.you.gems = 2.4;
                return new Promise(r => requestAnimationFrame(() => requestAnimationFrame(() => {
                    const f = document.getElementById('tick-gold');
                    const t = f.parentElement.getBoundingClientRect();
                    const ti = document.querySelector('.ticks').getBoundingClientRect();
                    const cb = document.getElementById('cbar-you').getBoundingClientRect();
                    r({ fill: Math.round(100 * f.getBoundingClientRect().width / t.width),
                        onScreen: ti.right <= innerWidth && ti.left >= 0,
                        below: Math.round(ti.top) >= Math.round(cb.bottom) - 1 });
                })));
            }""")
            check('the gold tube fills to the part earned', 58 <= tube['fill'] <= 68, True)
            check('and both tubes are on the screen', tube['onScreen'], True)
            # on a phone they go under the bar; beside it they landed on the
            # village and ran at the screen edge
            check('placed for the shape of the screen', tube['below'], tag == 'phone')

            check('the row does not spill off the side', page.evaluate(
                "() => { const r = document.querySelector('.res');"
                " return r.scrollWidth > r.clientWidth + 1; }"), False)

            # The enemy's pile, in the corner of the board. Only the count is
            # theirs to give away: what is in it stays hidden.
            # The machine has to be stood down first. It goes on playing
            # through the wait, and playing draws: the pile was read a card
            # lighter than it was set, and whether it was depended on where
            # its own clock happened to sit.
            page.evaluate("() => { const G = __game();"
                          " G.phase = 'war'; G.you.castle = 99999; G.ai.castle = 99999;"
                          " G.ai.gold = 0; G.ai.gems = 0; G.ai.hand.length = 0;"
                          " G.ai.deck.length = 23; }")
            page.wait_for_timeout(600)
            check('their pile shows what they have left',
                  page.eval_on_selector('#foedeckcount', 'n => n.textContent'), '23')
            # Not a number set a moment ago: the match is running and the
            # machine draws, so the only true claim is that the figure on
            # screen is the pile as it stands when both are read together.
            page.evaluate("() => { __game().ai.deck.length = 7; }")
            page.wait_for_timeout(600)
            check('and follows it down', page.evaluate(
                "() => { const n = +document.getElementById('foedeckcount').textContent;"
                " return n <= 7 && n === __game().ai.deck.length; }"), True)
            check('it is not your own count', page.evaluate(
                "() => document.getElementById('deckcount').textContent"
                " !== document.getElementById('foedeckcount').textContent"), True)

            where = page.evaluate(
                "() => { const d = document.getElementById('foedeck').getBoundingClientRect();"
                " const s = document.getElementById('stage').getBoundingClientRect();"
                " const bar = document.getElementById('cbar-foe').getBoundingClientRect();"
                " return { left: (d.left - s.left) / s.width,"
                "          top: (d.top - s.top) / s.height,"
                "          clearsBar: d.right < bar.left || d.bottom < bar.top,"
                "          inside: d.right < s.right && d.bottom < s.bottom }; }")
            check('it sits in the top left of the board',
                  where['left'] < 0.15 and where['top'] < 0.15, True)
            check('clear of the enemy castle bar', where['clearsBar'], True)
            check('and inside the board', where['inside'], True)
            ctx.close()
        b.close()

    print('\n' + str(passed) + ' passed, ' + str(failed) + ' failed')
    return 1 if failed else 0


if __name__ == '__main__':
    sys.exit(main())
