"""The bowman: the one body that chooses, and then stops choosing.

Everything else on the field hits whatever is in front of it. The archer
picks a mark out of a circle that crosses lanes, and from that moment the
choice is made: a man who closes to arm's length does not steal him, a
nearer man does not steal him, and a keep -- which can never die the way a
man does -- holds him for the rest of the match.

The other half of this file is the shaft itself. Where it points is not a
fact about the board, it is a fact about the screen: the camera looks down
the field at an angle, so a run up the lane covers less of the picture than
the same run across it, and an angle worked out from world coordinates is
wrong by more than the foreshortening -- it was a quarter turn out as well,
which had every arrow flying broadside. These check the angle where it is
actually seen.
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
srv = socketserver.TCPServer(('127.0.0.1', 9052), H)
threading.Thread(target=srv.serve_forever, daemon=True).start()

CLOCK = """
let __t=0; const __cbs=[]; performance.now=()=>__t;
window.requestAnimationFrame=cb=>{__cbs.push(cb);return __cbs.length;};
window.__pump=n=>{for(let i=0;i<n;i++){__t+=50;const b=__cbs.splice(0,__cbs.length);
  for(const cb of b)cb(__t);}};
"""

# A quiet board. The machine stands down and both keeps are unkillable, so a
# count that drifts is the bowman's doing and nobody else's.
CALM = """() => { const G = __game();
    G.phase = 'war'; G.t = 10;
    G.you.castle = 99999; G.ai.castle = 99999;
    G.you.wheat = 9999; G.ai.wheat = 9999;
    G.you.gold = 99; G.you.gems = 99;
    G.ai.hand.length = 0; G.ai.deck.length = 0; G.ai.gold = 0; G.ai.gems = 0;
    G.knights.length = 0; G.boars.length = 0;
    for (const s of G.slots) { s.units.length = 0; s.field = 'plains'; }
    return 1; }"""

passed = failed = 0


def check(what, got, want):
    global passed, failed
    ok = got == want
    passed, failed = passed + ok, failed + (not ok)
    print(('  PASS  ' if ok else '  FAIL  ') + what + ': ' + repr(got)
          + ('' if ok else '  (wanted ' + repr(want) + ')'))


def near(what, got, want, slack):
    global passed, failed
    ok = got is not None and abs(got - want) <= slack
    passed, failed = passed + ok, failed + (not ok)
    print(('  PASS  ' if ok else '  FAIL  ') + what + ': ' + repr(got)
          + ('' if ok else '  (wanted ' + repr(want) + ' +/- ' + repr(slack) + ')'))


def main():
    with sync_playwright() as pw:
        b = pw.chromium.launch(args=['--use-gl=angle', '--use-angle=swiftshader',
                                     '--enable-unsafe-swiftshader'])
        page = b.new_page(viewport={'width': 1100, 'height': 820})
        broke = []
        page.add_init_script(CLOCK)
        page.on('pageerror', lambda e: broke.append(str(e)[:200]))
        page.goto('http://127.0.0.1:9052/index.html?seed=3&play=1')
        page.wait_for_timeout(1900)
        page.evaluate("() => __pump(20)")

        print('\nhis seat')
        # He shares the warder's corner of the square but not his numbers, so
        # that one can be moved without dragging the other along with it.
        # The two pairs used to hold the same values, so this asked whether
        # the seats came out identical. They do not any more: the bowman was
        # squared up behind his square and the warder kept his offset. Ask
        # the question that still means something -- that each man is seated
        # by his own pair and neither is reading the other's.
        seat = page.evaluate("""() => { const I = window.__inner;
            const m = I.magePos({side:'you', lane:1}, false);
            const a = I.magePos({side:'you', lane:1}, true);
            const lane = I.LANE_X[1];
            return { archFromOwn: Math.abs((a.x - lane) - I.ARCH_SIDE) < 1e-9,
                     mageFromOwn: Math.abs((m.x - lane) - I.MAGE_SIDE) < 1e-9,
                     apart: Math.abs(m.x - a.x) > 1e-9,
                     side: I.ARCH_SIDE, back: I.ARCH_BACK }; }""")
        check('the bowman has two numbers of his own',
              isinstance(seat['side'], (int, float)) and isinstance(seat['back'], (int, float)),
              True)
        check('and his seat comes off them', seat['archFromOwn'], True)
        check('the warder reads his own, not the bowman\'s', seat['mageFromOwn'], True)
        check('so moving one does not drag the other', seat['apart'], True)

        print('\nwhere the shaft points')
        # Zero is up the screen, and the texture is drawn with its head at the
        # top, so a shaft loosed straight away from the camera needs no turn.
        ang = page.evaluate("""() => { const A = window.__inner.shaftAngle;
            const deg = r => Math.round(A.apply(null, r) * 180 / Math.PI);
            return {away: deg([0, 4, 0, -1]), toward: Math.abs(deg([0, -1, 0, 4])),
                    right: deg([0, 4, 4, 4]), left: deg([0, 4, -4, 4]),
                    awayRight: deg([0, 4, 3, 1]), awayLeft: deg([0, 4, -3, 1])}; }""")
        check('straight up the field needs no turn', ang['away'], 0)
        check('straight at the camera is half a turn', ang['toward'], 180)
        check('across to the right is a quarter turn', ang['right'], -90)
        check('across to the left is a quarter turn the other way', ang['left'], 90)
        # The camera is tilted, so a diagonal on the board is not a diagonal on
        # the screen. These must sit between the square directions and must not
        # be 45, which is what the old world-space arithmetic produced.
        check('away and right lies between up and right',
              -90 < ang['awayRight'] < 0, True)
        check('away and left mirrors it', ang['awayLeft'], -ang['awayRight'])
        check('and the tilt is accounted for, not assumed away',
              abs(ang['awayRight']) != 45, True)

        print('\nthe mark')
        page.evaluate(CALM)
        # A bowman, the man he picks, and a second man who then walks closer.
        page.evaluate("""() => { const I = window.__inner;
            I.launchKnight('you', 1, false, false, false, false, true);
            I.launchKnight('foe', 1, false, false, false, false, false);
            I.launchKnight('foe', 1, false, false, false, false, false);
            // they spawn at their own keep, far outside his circle; walk them
            // into it so there is something to choose between
            const G = __game(), a = G.knights.find(k => k.isArcher);
            const foes = G.knights.filter(k => k.side === 'foe');
            foes[0].z = a.z - 4.2; foes[1].z = a.z - 5.2;
            for (const f of foes) { f.x = a.x; f.lane = a.lane; f.state = 'hold'; } }""")
        page.evaluate("() => __pump(6)")
        first = page.evaluate("""() => { const G = __game();
            const a = G.knights.find(k => k.isArcher);
            return a && a.mark ? G.knights.indexOf(a.mark) : -1; }""")
        check('he takes a mark', first >= 0, True)

        # drag a different man to his feet: nearer, and in his face
        page.evaluate("""() => { const G = __game();
            const a = G.knights.find(k => k.isArcher);
            const other = G.knights.find(k => k.side === 'foe' && k !== a.mark);
            if (other) { other.z = a.z - 0.3; other.x = a.x; other.lane = a.lane; } }""")
        page.evaluate("() => __pump(6)")
        after = page.evaluate("""() => { const G = __game();
            const a = G.knights.find(k => k.isArcher);
            return a && a.mark ? G.knights.indexOf(a.mark) : -1; }""")
        check('a nearer man does not steal him', after, first)

        # and when the mark falls he looks around again
        page.evaluate("""() => { const G = __game();
            const a = G.knights.find(k => k.isArcher);
            a.mark.hp = 0; a.mark.dead = true; }""")
        page.evaluate("() => __pump(6)")
        relooked = page.evaluate("""() => { const G = __game();
            const a = G.knights.find(k => k.isArcher);
            return !!(a.mark && !a.mark.dead); }""")
        check('a dead mark frees him to choose again', relooked, True)

        print('\nthe keep')
        page.evaluate(CALM)
        page.evaluate("""() => { const G = __game(), I = window.__inner;
            I.launchKnight('you', 1, false, false, false, false, true);
            const a = G.knights.find(k => k.isArcher);
            a.onKeep = true;
            I.launchKnight('foe', 1, false, false, false, false, false);
            const f = G.knights.find(k => k.side === 'foe');
            f.z = a.z - 3; f.x = a.x; f.state = 'hold'; }""")
        page.evaluate("() => __pump(8)")
        keep = page.evaluate("""() => { const G = __game();
            const a = G.knights.find(k => k.isArcher);
            return {mark: !!a.mark, onKeep: !!a.onKeep, engaged: !!a.engaged}; }""")
        check('on the keep he takes no mark', keep['mark'], False)
        check('a man walking into his circle does not call him off',
              keep['onKeep'], True)
        check('and he is not in the melee while he works',
              keep['engaged'], False)

        # Tactics is the one thing that lifts him off it
        page.evaluate("""() => { const G = __game(), I = window.__inner;
            const a = G.knights.find(k => k.isArcher);
            I.orderTactic([a], I.slotOf('you', 2) || {side:'you', lane:2}); }""")
        off = page.evaluate("""() => { const G = __game();
            const a = G.knights.find(k => k.isArcher); return !!a.onKeep; }""")
        check('carried away, he looks again', off, False)

        print('\nthe wall and his orders')
        # While the wall stands he is a posted body and what must be free is
        # his own back place. Once it is down he answers like a knight, with
        # one exception: called home to a square of yours whose back place is
        # already held, there is nowhere for him to stand.
        page.evaluate(CALM)
        page.evaluate("() => { const I = window.__inner;"
                      "  __game().phase = 'wall';"
                      "  I.launchKnight('you', 1, false, false, false, false, true); }")
        standing = page.evaluate(
            "() => { const I = window.__inner, G = __game();"
            "  const a = G.knights.find(k => k.isArcher);"
            "  return {own: I.tacticTakes(a, I.slotOf('you', 2))}; }")
        check('with the wall up he may still change square', standing['own'], True)

        page.evaluate("() => { __game().phase = 'war'; }")
        page.evaluate("() => { const I = window.__inner;"
                      "  I.launchKnight('you', 2, false, false, false, true, false); }")
        page.evaluate("() => __pump(4)")
        down = page.evaluate(
            "() => { const I = window.__inner, G = __game();"
            "  const a = G.knights.find(k => k.isArcher);"
            "  return {mine: I.tacticTakes(a, I.slotOf('you', 2)),"
            "          theirs: I.tacticTakes(a, I.slotOf('foe', 2)),"
            "          emptyMine: I.tacticTakes(a, I.slotOf('you', 0))}; }")
        check('a square of mine with a back body will not take him',
              down['mine'], False)
        check('the same square on their side will', down['theirs'], True)
        check('and a square of mine with the place free will',
              down['emptyMine'], True)

        # and the order is carried out: across the field, into a file, not
        # back on to a post
        page.evaluate(CALM)
        page.evaluate("() => { const I = window.__inner, G = __game();"
                      "  G.phase = 'war';"
                      "  I.launchKnight('you', 1, false, false, false, false, true);"
                      "  const a = G.knights.find(k => k.isArcher);"
                      "  a.z = a.z - 4;"
                      "  I.orderTactic([a], I.slotOf('foe', 2)); }")
        page.evaluate("() => __pump(200)")
        went = page.evaluate(
            "() => { const G = __game(), I = window.__inner;"
            "  const a = G.knights.find(k => k.isArcher);"
            "  return {atPost: I.atBackPost(a),"
            "          arrived: Math.abs(a.x - I.LANE_X[2]) < 2.5}; }")
        check('sent across, he goes', went['arrived'], True)
        check('and stands in a file, not on a post', went['atPost'], False)

        print('\nwhich way he is turned')
        page.evaluate(CALM)
        page.evaluate("""() => { const I = window.__inner;
            I.launchKnight('you', 1, false, false, false, false, true);
            I.launchKnight('foe', 0, false, false, false, false, false);
            const G = __game(), a = G.knights.find(k => k.isArcher);
            const f = G.knights.find(k => k.side === 'foe');
            // the lanes are 5.4 apart and his circle is 6, so he only reaches
            // the next one over when a man is nearly level with him -- and a
            // marching man stands in one of three files, up to 1.6 further out
            // again, which is enough on its own to put him beyond it
            f.z = a.z - 1; f.x = I.LANE_X[0]; f.xoff = 0; f.state = 'hold'; }""")
        page.evaluate("() => __pump(6)")
        check('a mark to his left turns him left', page.evaluate(
            "() => { const a = __game().knights.find(k => k.isArcher); return a.art; }"),
            'archer_l')
        page.evaluate("""() => { const G = __game();
            const a = G.knights.find(k => k.isArcher);
            const f = G.knights.find(k => k.side === 'foe');
            f.lane = 2; f.x = window.__inner.LANE_X[2]; f.xoff = 0;
            f.z = a.z - 1; f.state = 'hold'; }""")
        page.evaluate("() => __pump(6)")
        check('and to his right turns him right', page.evaluate(
            "() => { const a = __game().knights.find(k => k.isArcher); return a.art; }"),
            'archer_r')

        # a man standing dead in front of him must not flip him either way
        page.evaluate("""() => { const G = __game(), I = window.__inner;
            const a = G.knights.find(k => k.isArcher);
            const f = G.knights.find(k => k.side === 'foe');
            f.lane = a.lane; f.x = I.LANE_X[a.lane]; f.xoff = 0; f.z = a.z - 3; }""")
        before = page.evaluate(
            "() => { const a = __game().knights.find(k => k.isArcher); return a.art; }")
        page.evaluate("() => __pump(10)")
        check('a man straight ahead leaves him as he was', page.evaluate(
            "() => { const a = __game().knights.find(k => k.isArcher); return a.art; }"),
            before)

        print('\nconsole: ' + (repr(broke[:2]) if broke else 'clean'))
        check('no page errors', broke, [])
        b.close()

    print('\n  %d passed, %d failed' % (passed, failed))
    return 1 if failed else 0


if __name__ == '__main__':
    sys.exit(main())
