"""A traitor played across a real pair of clients.

The traitor is the first card that reaches across and changes the other
player's hand, and the only one whose whole visible effect runs on the
machine that did not play it. The host works the betrayal out; the guest
learns of it from an event, and if that event did not turn end for end
with everything else, the guest would see their own five cards replaced
with no account of why -- or worse, see the marks struck over the host's
hand instead of their own.

Unit tests covered the mirroring. This plays the card down a real pair.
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
srv = socketserver.TCPServer(('127.0.0.1', 9044), H)
threading.Thread(target=srv.serve_forever, daemon=True).start()

BOOT = open(os.path.join(HERE, 'pvp.py')).read().split('BOOT = """')[1].split('"""')[0]

passed = failed = 0


def check(what, got, want):
    global passed, failed
    ok = got == want
    passed, failed = passed + ok, failed + (not ok)
    print(('  PASS  ' if ok else '  FAIL  ') + what + ': ' + repr(got)
          + ('' if ok else '  (wanted ' + repr(want) + ')'))


def flush(a, b):
    ms = a.evaluate("() => { const o = window.__out; window.__out = []; return o; }")
    if ms:
        b.evaluate("(ms) => ms.forEach(m => window.__deliver(m))", ms)


def tick(h, g, n=4):
    for _ in range(n):
        h.evaluate("() => __pump(3)")
        flush(h, g)
        flush(g, h)
        g.evaluate("() => __pump(3)")


def main():
    with sync_playwright() as pw:
        br = pw.chromium.launch(args=['--use-gl=angle', '--use-angle=swiftshader',
                                      '--enable-unsafe-swiftshader'])
        errs = []
        host = br.new_page(viewport={'width': 900, 'height': 620})
        guest = br.new_page(viewport={'width': 900, 'height': 620})
        host.add_init_script(BOOT)
        guest.add_init_script(BOOT)
        for pg, who in ((host, 'host'), (guest, 'guest')):
            pg.on('pageerror', lambda e, w=who: errs.append(w + ': ' + str(e)[:160]))
            pg.goto('http://127.0.0.1:9044/index.html?seed=52&play=1')
            pg.wait_for_function('() => window.__game && window.__inner', timeout=60000)

        # the host validates every play against the hand it believes you hold,
        # so a deck that really contains the card is not optional
        for pg in (host, guest):
            pg.evaluate("([n, c]) => __inner.useDeck(n, c)",
                        ['turncoats', {'traitor': 30, 'farmer': 30}])
        for pg, bt in ((host, 'lob-host'), (guest, 'lob-join')):
            pg.evaluate("() => __inner.showLobby(true)")
            pg.fill('#lob-code', 'elm')
            pg.click('#' + bt)
            pg.wait_for_timeout(350)
        tick(host, guest, 14)
        # The count-in holds the match for three seconds, and nothing in the
        # inbox is played while it runs. Wait it out rather than assuming a
        # number of ticks covers it.
        for _ in range(40):
            if host.evaluate("() => __game().cd") <= 0:
                break
            tick(host, guest, 2)

        check('they are paired', host.evaluate("() => !!window.__inner.NET.partner"), True)
        check('and the count-in is done', host.evaluate("() => __game().cd") <= 0, True)

        # ---- the guest robs the host ----------------------------------------
        print('\n  the guest plays it')
        host.evaluate("""() => { const G = __game();
            G.phase = 'war'; G.you.castle = 99999; G.ai.castle = 99999;
            G.you.wheat = 9999; G.ai.wheat = 9999;
            G.you.gold = 9; G.you.gems = 9; G.ai.gold = 9; G.ai.gems = 9;
            G.you.hand = ['knight','tank','farmer','plains','heal'];
            G.you.deck = ['miner','arrows','mine','barracks']; }""")
        guest.evaluate("""() => { const G = __game();
            G.phase = 'war'; G.you.gold = 9; G.you.gems = 9;
            G.you.hand = ['traitor','farmer','farmer','farmer','farmer']; }""")
        tick(host, guest, 2)

        before = host.evaluate("() => __game().you.hand.slice()")
        gold0 = guest.evaluate("() => __game().you.gold")
        gems0 = guest.evaluate("() => __game().you.gems")
        guest.evaluate("() => __inner.queuePlay('you', 'traitor', null, null, null)")
        tick(host, guest, 3)                 # inside the beat, marks still up
        marks = host.evaluate("() => document.querySelectorAll('.xmark').length")
        gmarks = guest.evaluate("() => document.querySelectorAll('.xmark').length")
        sealed = host.evaluate(
            "() => document.getElementById('hand').classList.contains('sealed')")
        gsealed = guest.evaluate(
            "() => document.getElementById('hand').classList.contains('sealed')")
        tick(host, guest, 8)

        after = host.evaluate("() => __game().you.hand.slice()")
        check('the host keeps five cards', len(after), len(before))
        gone = [c for c in before if before.count(c) > after.count(c)]
        check('two of the host\'s cards left', len(gone), 2)
        check('and neither is anywhere in the host\'s deck', host.evaluate(
            "(g) => { const d = __game().you.deck;"
            " return g.every(c => d.indexOf(c) < 0); }", gone), True)

        # the marks must be struck on the robbed hand, which is the host's
        print('\n  and the host is the one who sees it')
        check('the host is shown the marks', marks > 0, True)
        check('the guest is shown none', gmarks, 0)
        check('the host\'s hand is held while they are up', sealed, True)
        check('the guest\'s hand is not', gsealed, False)
        check('and the marks are gone once the beat is over', host.evaluate(
            "() => document.querySelectorAll('.xmark').length"), 0)

        # and it was the guest who paid. The purses fill as the match runs, so
        # this asks that it went down, not what it landed on.
        check('the guest paid gold for it',
              guest.evaluate("() => __game().you.gold") < gold0, True)
        check('and a gem with it',
              guest.evaluate("() => __game().you.gems") < gems0, True)

        # ---- now the other way round ----------------------------------------
        print('\n  and the host plays it back')
        tick(host, guest, 30)                      # let the beat finish
        host.evaluate("""() => { const G = __game();
            G.you.gold = 9; G.you.gems = 9;
            G.you.hand = ['traitor','farmer','farmer','farmer','farmer']; }""")
        # The host is authoritative over both hands: setting the guest's
        # copy and ticking lets a snapshot put it straight back, which is
        # what happened the day a deck stopped being fifty cards. Set the
        # one the host actually holds, and read it from there.
        hand = ['knight', 'tank', 'mine', 'plains', 'heal']
        host.evaluate("(h) => { __game().ai.hand = h.slice(); }", hand)
        guest.evaluate("(h) => { __game().you.hand = h.slice(); }", hand)
        tick(host, guest, 2)
        host.evaluate("(h) => { __game().ai.hand = h.slice(); }", hand)
        gbefore = host.evaluate("() => __game().ai.hand.slice()")
        host.evaluate("() => __inner.queuePlay('you', 'traitor', null, null, null)")
        tick(host, guest, 3)                 # inside the beat again
        gm = guest.evaluate("() => document.querySelectorAll('.xmark').length")
        hm = host.evaluate("() => document.querySelectorAll('.xmark').length")
        gs = guest.evaluate(
            "() => document.getElementById('hand').classList.contains('sealed')")
        tick(host, guest, 8)
        gafter = host.evaluate("() => __game().ai.hand.slice()")
        print('        before', gbefore, '\n        after ', gafter)
        # Count the cards that went, not the entries that changed. Over a
        # hand holding two of a kind the old reading counted one loss three
        # times, so it only ever gave the right answer for a hand of five
        # different cards -- which is a property of the fixture, not of the
        # card being tested.
        gone = sum(max(0, gbefore.count(c) - gafter.count(c)) for c in set(gbefore))
        check('the guest loses two this time', gone, 2)
        check('and the guest is the one shown the marks', gm > 0, True)
        check('with their hand held for it', gs, True)
        check('the host sees none of his own', hm, 0)

        check('no errors either side', errs, [])
        br.close()

    srv.shutdown()
    print('\n  ' + str(passed) + ' passed, ' + str(failed) + ' failed')
    return 1 if failed else 0


if __name__ == '__main__':
    sys.exit(main())
