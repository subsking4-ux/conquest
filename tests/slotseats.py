"""Nobody stands inside anybody else.

A square has three places. A worker lives in slot.units and a tank lives
loose in G.knights, and each used to number those places without consulting
the other: the workers counted their own index in the slot, the tanks
counted the workers and then themselves. Placed in the wrong order that
handed the same place to two men, and they stood in exactly the same spot --
to the decimal, not merely close.

Marching men are a different matter and are left alone here: once the wall
is down, knights and generals cross the field in files and are expected to
pass through one another's lanes.
"""
import itertools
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
srv = socketserver.TCPServer(('127.0.0.1', 9041), H)
threading.Thread(target=srv.serve_forever, daemon=True).start()

CLOCK = """
let __t=0; const __cbs=[]; performance.now=()=>__t;
window.requestAnimationFrame=cb=>{__cbs.push(cb);return __cbs.length;};
window.__pump=n=>{for(let i=0;i<n;i++){__t+=50;const b=__cbs.splice(0,__cbs.length);
  for(const cb of b)cb(__t);}};
"""

# Everyone holding a place in the square, whichever list they live in.
STAND = """([mix, phase]) => { const G = __game(), I = window.__inner;
    G.phase = phase; G.t = 5;
    G.you.gold = 99; G.you.gems = 99; G.you.wheat = 9999;
    G.ai.castle = 99999; G.you.castle = 99999;
    G.knights.length = 0; G.boars.length = 0;
    for (const s of G.slots) s.units.length = 0;
    const sl = I.slotOf('you', 1); sl.field = 'plains';
    for (const c of mix) { G.you.hand.push(c); I.queuePlay('you', c, sl); __pump(3); }
    __pump(80);
    const men = sl.units.map(u => ({ t: u.type, x: u.x, z: u.z }));
    for (const k of G.knights)
      if (k.side === 'you' && k.lane === sl.lane && !k.dead && !k.gone)
        men.push({ t: k.isTank ? 'tank' : 'knight', x: k.x, z: k.z });
    let worst = 99;
    for (let i = 0; i < men.length; i++)
      for (let j = i + 1; j < men.length; j++)
        worst = Math.min(worst, Math.hypot(men[i].x - men[j].x, men[i].z - men[j].z));
    return { n: men.length, worst: Math.round(worst * 100) / 100 }; }"""

APART = 0.9          # closer than this and the sprites are inside one another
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
        page = b.new_page(viewport={'width': 1180, 'height': 840})
        broke = []
        page.add_init_script(CLOCK)
        page.on('pageerror', lambda e: broke.append(str(e)[:200]))
        page.goto('http://127.0.0.1:9041/index.html?seed=3&play=1')
        page.wait_for_timeout(1800)

        # Every order of a tank among workers, in both phases. The order is
        # the whole point: tank-first and tank-last took different paths
        # through the seating and only one of them was wrong.
        print('\n  a tank among workers, every order')
        worst_seen, worst_case = 99, None
        for phase in ('build', 'war'):
            for mix in sorted(set(itertools.permutations(['tank', 'farmer', 'miner']))):
                r = page.evaluate(STAND, [list(mix), phase])
                if r['worst'] < worst_seen:
                    worst_seen, worst_case = r['worst'], phase + ' ' + '+'.join(mix)
                check(phase + ': ' + '+'.join(mix), r['worst'] >= APART, True)
        print('        closest anywhere: ' + str(worst_seen) + ' (' + str(worst_case) + ')')

        print('\n  and the awkward squares')
        for phase in ('build', 'war'):
            for mix in (['tank', 'tank', 'farmer'], ['farmer', 'tank', 'tank'],
                        ['tank', 'tank', 'tank'], ['knight', 'tank', 'farmer'],
                        ['farmer', 'farmer', 'miner']):
                r = page.evaluate(STAND, [mix, phase])
                check(phase + ': ' + '+'.join(mix), r['worst'] >= APART, True)

        # the square still holds what it should
        print('\n  and the square still holds three')
        r = page.evaluate(STAND, [['tank', 'farmer', 'miner'], 'build'])
        check('three men stand in it', r['n'], 3)
        check('spread across the places', r['worst'] >= 1.4, True)

        # one roster, so a tank knows its place before it has joined the list
        print('\n  one roster')
        seats = page.evaluate("""() => { const G = __game(), I = window.__inner;
            const sl = I.slotOf('you', 1);
            const men = I.slotRoster('you', 1);
            return { n: men.length, ids: men.map(m => m.id),
                     sorted: men.map(m => m.id).join() ===
                             men.map(m => m.id).sort((a,b) => a-b).join() }; }""")
        check('it counts everyone in the square', seats['n'], 3)
        check('in the order they were made', seats['sorted'], True)

        check('no errors', broke, [])
        b.close()

    srv.shutdown()
    print('\n  ' + str(passed) + ' passed, ' + str(failed) + ' failed')
    return 1 if failed else 0


if __name__ == '__main__':
    sys.exit(main())
