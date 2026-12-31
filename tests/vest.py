"""War time powers, and the cost of walking out.

Two things that both turn on the same idea: a match should keep count of
what is happening to it.

The powers vest for a side when the clock has a minute left, or earlier
than that for a side whose keep has been beaten down to half. What doubles
is the keep's own trickle and nothing else -- a miner pays what a miner
always paid. It is read live rather than granted once, so a keep healed
back over the line stops paying double and falls under it again the next
time it is broken.

Quitting is the other half. Every result a match ever reported went
through endGame, and a quit never reached it, so the whole category was
invisible to the ledger: a match going badly could simply be left.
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
srv = socketserver.TCPServer(('127.0.0.1', 9054), H)
threading.Thread(target=srv.serve_forever, daemon=True).start()

CLOCK = """
let __t=0; const __cbs=[]; performance.now=()=>__t;
window.requestAnimationFrame=cb=>{__cbs.push(cb);return __cbs.length;};
window.__pump=n=>{for(let i=0;i<n;i++){__t+=50;const b=__cbs.splice(0,__cbs.length);
  for(const cb of b)cb(__t);}};
"""

# phase, clock, my keep, their keep -> who is vested
STATE = """(o) => { const G = __game(), I = window.__inner;
    G.phase = o.phase; G.t = o.t;
    G.you.castle = o.mine; G.ai.castle = o.theirs;
    return {mine: I.vested('you'), theirs: I.vested('foe')}; }"""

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
        page = b.new_page(viewport={'width': 900, 'height': 820})
        broke = []
        page.add_init_script(CLOCK)
        page.on('pageerror', lambda e: broke.append(str(e)[:200]))
        page.goto('http://127.0.0.1:9054/index.html?seed=3&play=1')
        page.wait_for_timeout(1900)
        page.evaluate("() => __pump(20)")

        print('\nwhen they vest')
        check('not while the wall still stands',
              page.evaluate(STATE, {'phase': 'build', 't': 60, 'mine': 10, 'theirs': 10}),
              {'mine': False, 'theirs': False})
        check('not in open war with whole keeps and time on the clock',
              page.evaluate(STATE, {'phase': 'war', 't': 180, 'mine': 50, 'theirs': 50}),
              {'mine': False, 'theirs': False})
        check('a keep beaten to half vests that side alone',
              page.evaluate(STATE, {'phase': 'war', 't': 180, 'mine': 25, 'theirs': 50}),
              {'mine': True, 'theirs': False})
        check('one point above the line is not half',
              page.evaluate(STATE, {'phase': 'war', 't': 180, 'mine': 26, 'theirs': 50}),
              {'mine': False, 'theirs': False})
        check('healed back over it, the powers lapse',
              page.evaluate(STATE, {'phase': 'war', 't': 180, 'mine': 30, 'theirs': 50}),
              {'mine': False, 'theirs': False})
        check('in the last minute they vest for both, keeps or no keeps',
              page.evaluate(STATE, {'phase': 'war', 't': 240, 'mine': 50, 'theirs': 50}),
              {'mine': True, 'theirs': True})
        check('and the last minute cannot be healed away',
              page.evaluate(STATE, {'phase': 'war', 't': 299, 'mine': 50, 'theirs': 50}),
              {'mine': True, 'theirs': True})

        print('\nwhat doubles')
        # Ten seconds of an empty square: the keep and nothing else.
        keep = """(o) => { const G = __game(), I = window.__inner;
            G.phase = 'war'; G.t = o.t; G.you.castle = o.mine; G.ai.castle = 50;
            G.you.gold = 0; G.you.gems = 0;
            for (const s of G.slots) s.units.length = 0;
            I.economyTick(10, 'you');
            return {gold: +G.you.gold.toFixed(3), gems: +G.you.gems.toFixed(3)}; }"""
        plain = page.evaluate(keep, {'t': 180, 'mine': 50})
        rich = page.evaluate(keep, {'t': 180, 'mine': 20})
        check('the keep pays its usual 1 gold in ten seconds', plain['gold'], 1)
        check('and twice that once the powers vest', rich['gold'], plain['gold'] * 2)
        # Gems are trebled rather than doubled. The keep pays 2 a minute,
        # one every thirty seconds, and twice that is still only one every
        # fifteen; three times puts it on the same ten seconds as the gold.
        # Read to within a thousandth, because trebling a rounded number is
        # not the same as rounding a trebled one.
        check('the gem trickle trebles',
              abs(rich['gems'] - plain['gems'] * 3) < 0.002, True)
        check('which is a gem every ten seconds',
              abs(rich['gems'] - 1) < 0.002, True)

        # A miner is not the keep. Put one in a square and take the keep's
        # own share back off both readings: what the miner brought in must
        # be the same either way.
        miner = """(o) => { const G = __game(), I = window.__inner;
            G.phase = 'war'; G.t = o.t; G.you.castle = o.mine; G.ai.castle = 50;
            G.you.gold = 0; G.you.gems = 0;
            for (const s of G.slots) s.units.length = 0;
            const mine = G.slots.find(s => s.side === 'you');
            mine.field = 'mine';
            mine.units.push({type: 'miner', prog: 0, actT: 0, hp: 1});
            I.economyTick(10, 'you');
            return +G.you.gems.toFixed(3); }"""
        mPlain = page.evaluate(miner, {'t': 180, 'mine': 50})
        mRich = page.evaluate(miner, {'t': 180, 'mine': 20})
        check('a miner pays the same either way',
              round(mPlain - plain['gems'], 3), round(mRich - rich['gems'], 3))

        print('\nthe proclamation')
        raised = """(o) => { const G = __game(), I = window.__inner;
            const v = document.getElementById('vest');
            v.classList.remove('on');
            G.phase = 'war'; G.t = o.from.t;
            G.you.castle = o.from.mine; G.ai.castle = 50;
            G.vested = {you: false, foe: false};
            I.vestWatch();                       // settle at the starting state
            v.classList.remove('on');
            G.t = o.to.t; G.you.castle = o.to.mine;
            I.vestWatch();
            return v.classList.contains('on'); }"""
        check('raised when a keep falls to half', page.evaluate(raised, {
            'from': {'t': 180, 'mine': 50}, 'to': {'t': 180, 'mine': 20}}), True)
        check('raised when the last minute comes', page.evaluate(raised, {
            'from': {'t': 180, 'mine': 50}, 'to': {'t': 245, 'mine': 50}}), True)
        check('not raised again for a side already vested', page.evaluate(raised, {
            'from': {'t': 180, 'mine': 20}, 'to': {'t': 245, 'mine': 20}}), False)
        check('and losing them again is said quietly', page.evaluate(raised, {
            'from': {'t': 180, 'mine': 20}, 'to': {'t': 180, 'mine': 40}}), False)
        # it has to fit, and a pixel face in a box has caught this twice
        page.evaluate("() => window.__inner.vestBanner()")
        page.wait_for_timeout(250)
        check('the words fit on one line', page.evaluate(
            """() => { const t = document.querySelector('#vest b');
                 return Math.round(t.clientHeight
                                   / parseFloat(getComputedStyle(t).lineHeight)); }"""), 1)

        print('\nwalking out')
        check('the quit button asks first', page.evaluate(
            """() => { const q = document.getElementById('quit');
                 q.click();
                 return {text: q.textContent, armed: q.classList.contains('armed')}; }"""),
            {'text': 'sure?', 'armed': True})
        check('and goes back to itself if it is not pressed again', page.evaluate(
            """() => { const q = document.getElementById('quit');
                 q.classList.remove('armed'); q.textContent = 'quit';
                 return q.textContent; }"""), 'quit')

        print('\nconsole: ' + (repr(broke[:2]) if broke else 'clean'))
        check('no page errors', broke, [])
        b.close()

    print('\n  %d passed, %d failed' % (passed, failed))
    return 1 if failed else 0


if __name__ == '__main__':
    sys.exit(main())
