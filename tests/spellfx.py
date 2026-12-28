"""Heal, energize and tactics have to be seen by both players.

All three drew themselves by calling firePop straight, with no note. A
one-shot that is not an event happens only on the screen of whoever cast
it, so the other player watched men mend and a square run hot with nothing
at all to show for it. They are events now, and the side is turned over
when the snapshot is mirrored, or the mark would appear on the wrong half.

Energize also lasts a minute, which is state rather than a moment: the
square it is on now travels in the snapshot so the arrows rise on both
screens, and keep rising until it runs out.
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
        page = b.new_context(viewport={'width': 1280, 'height': 820}).new_page()
        broke = []
        page.on('pageerror', lambda e: broke.append(str(e)[:160]))
        page.goto(BASE + '/?play=1')
        page.wait_for_function('() => window.__inner && window.__inner.G', timeout=30000)
        page.wait_for_timeout(800)

        for name, call in (('heal', 'mend'), ('energize', 'quicken'), ('tactics', 'shift')):
            out = page.evaluate("""(call) => {
                const G = __inner.G; G.ev = [];
                const before = G.pops.length;
                __inner.FX[call](G.slots[0]);
                const noted = (G.ev || []).slice(-1)[0];
                return { drew: G.pops.length > before, noted: noted && noted[0] };
            }""", call)
            check(name + ' draws something', out['drew'], True)
            check(name + ' leaves a note for the other player',
                  out['noted'] is not None, True)

        # mirrored, the mark belongs on the other half of the field
        side = page.evaluate("""() => {
            const G = __inner.G; G.ev = [];
            __inner.FX.mend(__inner.slotOf('you', 0));
            const m = __inner.mirrorSnap(__inner.snapshot());
            const e = (m.ev || []).find(x => x[0] === 'mend');
            return e ? e[1] : 'not carried';
        }""")
        check('and the side is turned over with the field', side, 'foe')

        # a quickened square is state, and state travels
        carried = page.evaluate("""() => {
            const G = __inner.G; const s = __inner.slotOf('you', 2);
            s.warpUntil = G.t + 30;
            const row = __inner.snapshot().sl.find(r => r.s === 'you' && r.l === 2);
            return row.w > 0;
        }""")
        check('a quickened square travels in the snapshot', carried, True)

        # and it keeps sending arrows up for as long as it runs
        page.evaluate("""() => { const G = __inner.G; G.pops.length = 0;
            for (const s of G.slots) s.warpUntil = -1;
            __inner.slotOf('you', 1).warpUntil = G.t + 60; }""")
        alive = []
        for _ in range(4):
            page.wait_for_timeout(600)
            alive.append(page.evaluate('() => __inner.G.pops.length'))
        check('arrows keep rising while it runs', all(n > 0 for n in alive), True)

        page.evaluate("""() => { const G = __inner.G;
            for (const s of G.slots) s.warpUntil = -1; G.pops.length = 0; }""")
        page.wait_for_timeout(1600)
        # Count the arrows, not everything in the air. The match is running
        # while this test watches, and harvests and deaths push their own
        # marks into the same list -- counting all of them made this assert
        # that nothing at all was animating, which is a different and untrue
        # claim.
        check('and stop when it runs out', page.evaluate(
            "() => __inner.G.pops.filter(p => p.s.material.map === __inner.WARP_TEX).length"), 0)

        check('no errors', broke, [])
        b.close()

    print('\n' + str(passed) + ' passed, ' + str(failed) + ' failed')
    return 1 if failed else 0


if __name__ == '__main__':
    sys.exit(main())
