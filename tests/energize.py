"""Energize: one boost at a time, and arrows that stop with it.

Two claims. The rate is read as a flat multiplier, so casting it twice on
one square cannot compound it to four times -- only the expiry moves. And
the arrows that say "this square is running hot" never outlive the thing
they report, so none is still climbing out of a square that has gone cold.
"""
import os
import sys
import threading
import http.server
import functools
import socketserver

from playwright.sync_api import sync_playwright

HERE = os.path.dirname(os.path.abspath(__file__))
SITE = os.path.join(os.path.dirname(HERE), 'public')
H = functools.partial(http.server.SimpleHTTPRequestHandler, directory=SITE)
socketserver.TCPServer.allow_reuse_address = True
srv = socketserver.TCPServer(('127.0.0.1', 9036), H)
threading.Thread(target=srv.serve_forever, daemon=True).start()

passed = failed = 0


def check(what, got, want):
    global passed, failed
    ok = got == want
    passed, failed = passed + ok, failed + (not ok)
    print(('  PASS  ' if ok else '  FAIL  ') + what + ': ' + repr(got)
          + ('' if ok else '  (wanted ' + repr(want) + ')'))


def main():
    with sync_playwright() as pw:
        b = pw.chromium.launch(args=['--use-gl=angle', '--use-angle=swiftshader',
                                     '--enable-unsafe-swiftshader'])
        page = b.new_page(viewport={'width': 1100, 'height': 820})
        broke = []
        page.on('pageerror', lambda e: broke.append(str(e)[:200]))
        page.goto('http://127.0.0.1:9036/index.html?seed=3&play=1')
        page.wait_for_timeout(1800)

        R = page.evaluate("() => ({ mult: __inner.R.warpMult, secs: __inner.R.warpSec,"
                          " cost: __inner.R.spell.timewarp.cost })")

        # a farmer on plains, so there is something for the boost to double
        setup = """() => { const G = __game();
            G.phase = 'war'; G.you.castle = 99999; G.ai.castle = 99999;
            G.you.gems = 99; G.you.gold = 99; G.you.wheat = 99;
            G.knights.length = 0;
            for (const s of G.slots) { s.units.length = 0; s.warpUntil = -1; }
            const f = __inner.slotOf('you', 1);
            f.field = 'plains';
            G.you.hand = ['timewarp','timewarp','knight','farmer','mine'];
            G.you.deck = ['miner','miner','miner','miner'];
            __inner.queuePlay('you','farmer',f);
            return 1; }"""

        print('\n  one boost at a time')
        page.evaluate(setup)
        page.wait_for_timeout(300)
        plain = page.evaluate("""() => { const s = __inner.slotOf('you', 1);
            return __inner.production(s, s.units[0]); }""")
        check('a farmer on plains produces something', plain > 0, True)

        once = page.evaluate("""() => { const G = __game(), s = __inner.slotOf('you', 1);
            __inner.playCard('you','timewarp',s,null,null);
            return { rate: __inner.production(s, s.units[0]),
                     until: +(s.warpUntil - G.t).toFixed(1) }; }""")
        check('one cast doubles it', round(once['rate'] / plain, 3), float(R['mult']))
        check('and it runs the full stretch', once['until'], float(R['secs']))

        twice = page.evaluate("""() => { const G = __game(), s = __inner.slotOf('you', 1);
            // wind the clock on, so the second cast lands on a boost already
            // part way through rather than on a fresh one
            s.warpUntil = G.t + 20;
            __inner.playCard('you','timewarp',s,null,null);
            return { rate: __inner.production(s, s.units[0]),
                     until: +(s.warpUntil - G.t).toFixed(1) }; }""")
        check('a second cast does not compound the rate',
              round(twice['rate'] / plain, 3), float(R['mult']))
        check('it is not four times', round(twice['rate'] / plain, 3) != R['mult'] ** 2, True)
        check('and the expiry moves out instead', twice['until'], float(R['secs']))
        check('which is longer than what was left', twice['until'] > 20, True)

        # a third and fourth cast must not creep either
        more = page.evaluate("""() => { const s = __inner.slotOf('you', 1);
            for (let i = 0; i < 3; i++) __inner.playCard('you','timewarp',s,null,null);
            return __inner.production(s, s.units[0]); }""")
        check('nor does casting it over and over', round(more / plain, 3), float(R['mult']))

        # and once it lapses the square is ordinary again
        lapsed = page.evaluate("""() => { const G = __game(), s = __inner.slotOf('you', 1);
            s.warpUntil = G.t - 1;
            return __inner.production(s, s.units[0]); }""")
        check('a lapsed boost leaves it as it was', round(lapsed / plain, 3), 1.0)

        print('\n  arrows that stop with it')
        # arrows rise while it runs
        page.evaluate("""() => { const G = __inner.G;
            for (const s of G.slots) s.warpUntil = -1;
            G.pops.length = 0;
            __inner.slotOf('you', 1).warpUntil = G.t + 60; }""")
        page.wait_for_timeout(1200)
        running = page.evaluate(
            "() => __inner.G.pops.filter(p => p.s.material.map === __inner.WARP_TEX).length")
        check('they rise while the boost runs', running > 0, True)

        # an arrow thrown in the last moment gets a short life, not a full one
        short = page.evaluate("""() => { const G = __inner.G;
            G.pops.length = 0;
            const s = __inner.slotOf('you', 1);
            s.warpUntil = G.t + 0.2;              // a fifth of a second left
            __inner.markColumn && 0;
            __inner.FX.quicken(s);
            const mine = G.pops.filter(p => p.s.material.map === __inner.WARP_TEX);
            return { n: mine.length, longest: Math.max(...mine.map(p => p.life)) }; }""")
        check('an arrow is thrown', short['n'] > 0, True)
        print('        longest life ' + str(short['longest']) + 'ms against 200ms of boost')
        check('but none outlives the boost it reports', short['longest'] <= 210, True)

        # and when it lapses they stop coming
        page.evaluate("""() => { const G = __inner.G;
            for (const s of G.slots) s.warpUntil = -1; G.pops.length = 0; }""")
        page.wait_for_timeout(1500)
        check('none is thrown after it lapses', page.evaluate(
            "() => __inner.G.pops.filter(p => p.s.material.map === __inner.WARP_TEX).length"), 0)

        check('no errors', broke, [])
        b.close()

    srv.shutdown()
    print('\n  ' + str(passed) + ' passed, ' + str(failed) + ' failed')
    return 1 if failed else 0


if __name__ == '__main__':
    sys.exit(main())
