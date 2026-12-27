"""The swing bar over a body must mean what it shows.

The sim gives every fighter its own interval -- a tank four seconds, Igris
one and a half, a knight three -- but the bar divided by the knight's three
whatever it was standing over. A tank's bar filled in three seconds and then
sat full for a fourth; Igris struck at half a bar. Both made the thing
useless for judging when a blow was coming, which is the only reason it is
drawn.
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
        page = b.new_page()
        page.goto(BASE + '/?play=1')
        page.wait_for_function('() => window.__inner && window.__inner.G', timeout=30000)
        page.wait_for_timeout(600)

        # Every fighter, held at nine tenths of its own swing. The bar should
        # read nine tenths for each of them, not three different lies.
        for kind, flag, every in (('knight', None, 3), ('tank', 'isTank', 4),
                                  ('Igris', 'isIgris', 1.5)):
            frac = page.evaluate("""([flag, every]) => {
                const G = __inner.G;
                const k = { side: 'you', lane: 1, col: 0, type: 'knight',
                            hp: 9, maxHp: 9, x: 0, z: 0, state: 'fight',
                            swingT: every * 0.9, prog: 0, actT: 0, born: G.t };
                if (flag) k[flag] = true;
                __inner.attachVisual(k, 'you');
                __inner.placeVisual(k, 0, 0);
                const seen = k.barFg.scale.x / 1.08;
                __inner.dropVisual(k);
                return Math.round(seen * 100) / 100;
            }""", [flag, every])
            check(kind + " at nine tenths of its own swing reads nine tenths", frac, 0.9)

        # And the far end: a tank one tick from striking is nearly full, not
        # pinned at full for a whole second beforehand.
        nearly = page.evaluate("""() => {
            const G = __inner.G;
            const k = { side: 'you', lane: 1, col: 0, type: 'knight', isTank: true,
                        hp: 9, maxHp: 9, x: 0, z: 0, state: 'fight',
                        swingT: 3.2, prog: 0, actT: 0, born: G.t };
            __inner.attachVisual(k, 'you'); __inner.placeVisual(k, 0, 0);
            const seen = k.barFg.scale.x / 1.08; __inner.dropVisual(k);
            return Math.round(seen * 100) / 100;
        }""")
        check("a tank at 3.2s of a 4s swing is not already full", nearly, 0.8)
        b.close()

    print('\n' + str(passed) + ' passed, ' + str(failed) + ' failed')
    return 1 if failed else 0


if __name__ == '__main__':
    sys.exit(main())
