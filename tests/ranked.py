"""Rated play: the queue, the pairing, and what a result is worth.

A match against a friend is a match you both chose, and anybody can choose
an opponent they beat, so those count on your own page and nowhere else.
A rated match is one the keep made: it picked the pairing, so it knows
which two accounts may report that match, and it settles the match once
however many times it is told about it. That is the whole reason the board
is worth looking at.

Elo rather than a flat number of points, so beating somebody above you is
worth more than beating somebody below and a standing cannot be farmed off
the weakest person online.

Needs the keep running.
"""
import os
import sys
import time

from playwright.sync_api import sync_playwright

BASE = os.environ.get('CONQUEST_BASE', 'http://127.0.0.1:8787')
STAMP = str(int(time.time() * 1000))[-7:]
PASS = 'a-long-enough-passphrase'

passed = failed = 0


def check(what, got, want):
    global passed, failed
    ok = got == want
    passed, failed = passed + ok, failed + (not ok)
    print(('  PASS  ' if ok else '  FAIL  ') + what + ': ' + repr(got)
          + ('' if ok else '  (wanted ' + repr(want) + ')'))


def call(pg, path, method='GET', body=None):
    return pg.evaluate(
        """async (a) => { const r = await fetch(a.path, {method: a.method,
             headers: {'Content-Type': 'application/json'},
             body: a.body === null ? undefined : JSON.stringify(a.body)});
             return {status: r.status, out: await r.json()}; }""",
        {'path': path, 'method': method, 'body': body})


def signUp(br, who):
    ctx = br.new_context(viewport={'width': 430, 'height': 920})
    pg = ctx.new_page()
    pg.goto(BASE + '/')
    pg.wait_for_function("() => window.__inner && window.__inner.SKIN", timeout=40000)
    pg.click('#home-account')
    pg.fill('#acc-name', who)
    pg.fill('#acc-pass', PASS)
    pg.click('#acc-new')
    pg.wait_for_function(
        "() => document.getElementById('acc-in-panel').hidden === false", timeout=40000)
    return ctx, pg


def main():
    A, B, C = 'rankA' + STAMP, 'rankB' + STAMP, 'rankC' + STAMP
    with sync_playwright() as pw:
        br = pw.chromium.launch(args=['--use-gl=angle', '--use-angle=swiftshader',
                                      '--enable-unsafe-swiftshader'])
        ca, pa = signUp(br, A)
        cb, pb = signUp(br, B)
        cc, pc = signUp(br, C)

        print('\neverybody starts level')
        me = call(pa, '/api/me')['out']['you']
        check('a new account is rated but unplayed',
              [me['rated']['elo'], me['rated']['played']], [1000, 0])
        onBoard = [r['name'] for r in call(pa, '/api/standings')['out']['standings']]
        check('and the board does not list the unplayed',
              [n for n in onBoard if n in (A, B, C)], [])

        print('\nthe queue')
        first = call(pa, '/api/queue', 'POST')['out']
        check('the first to ask waits', first.get('waiting'), True)
        second = call(pb, '/api/queue', 'POST')['out']
        check('the second is paired at once', bool(second.get('room')), True)
        check('and is told who with', second.get('foe'), A)
        back = call(pa, '/api/queue', 'POST')['out']
        check('the one who waited is given the same room',
              back.get('room'), second.get('room'))
        check('and keeps the board, having been there first',
              [back.get('host'), second.get('host')], [True, False])

        print('\nwhat a rated result is worth')
        room = second['room']
        won = call(pa, '/api/rated', 'POST', {'room': room, 'won': True})
        check('the winner is told their new standing', won['status'], 200)
        ra = call(pa, '/api/me')['out']['you']['rated']
        rb = call(pb, '/api/me')['out']['you']['rated']
        check('the winner climbs from level', ra['elo'] > 1000, True)
        check('the loser falls by the same', 1000 - rb['elo'], ra['elo'] - 1000)
        check('and it is written in both tallies',
              [ra['wins'], ra['losses'], rb['wins'], rb['losses']], [1, 0, 0, 1])

        print('\nand only once')
        again = call(pb, '/api/rated', 'POST', {'room': room, 'won': True})
        check('the other side reporting the same match is answered',
              again['status'], 200)
        rb2 = call(pb, '/api/me')['out']['you']['rated']
        check('but nothing moves a second time', rb2['elo'], rb['elo'])
        check('nor does the tally', [rb2['wins'], rb2['losses']], [0, 1])

        print('\nwhose match it was')
        theirs = call(pc, '/api/rated', 'POST', {'room': room, 'won': True})
        check('somebody who was not in it cannot report it', theirs['status'], 403)
        nowhere = call(pc, '/api/rated', 'POST', {'room': 'rnosuchroom', 'won': True})
        check('nor can anybody report a match that was never made',
              nowhere['status'], 404)
        rc = call(pc, '/api/me')['out']['you']['rated']
        check('and that account is untouched', [rc['elo'], rc['played']], [1000, 0])

        print('\nthe board')
        board = call(pa, '/api/standings')['out']['standings']
        ours = [r for r in board if r['name'] in (A, B, C)]
        check('holds the two who played', [r['name'] for r in ours], [A, B])
        check('in the order of their standing',
              ours[0]['elo'] > ours[1]['elo'], True)
        check('and the board is sorted by standing throughout',
              [r['elo'] for r in board] == sorted((r['elo'] for r in board),
                                                  reverse=True), True)

        print('\na friendly match stays off it')
        call(pc, '/api/result', 'POST', {'won': True, 'pvp': True, 'foe': ''})
        board2 = [r['name'] for r in call(pa, '/api/standings')['out']['standings']]
        check('winning against a friend does not reach the board',
              [n for n in board2 if n in (A, B, C)], [A, B])
        mec = call(pc, '/api/me')['out']['you']
        check('but it is on that account of its own',
              [mec['record']['pvpWins'], mec['rated']['played']], [1, 0])

        print('\nleaving the queue')
        call(pc, '/api/queue', 'POST')
        call(pc, '/api/queue', 'DELETE')
        alone = call(pa, '/api/queue', 'POST')['out']
        check('somebody who stopped looking is not paired with',
              alone.get('waiting'), True)
        call(pa, '/api/queue', 'DELETE')

        print('\nthe herald, and no stopping a rated match')
        # Through the doors this time rather than the API: both press
        # Ranked, the keep pairs them, and each is shown who the other is
        # before anything moves. A rated match is the one place in this
        # game where who you are playing matters.
        for pg in (pa, pb):
            pg.evaluate("() => { __inner.go('hub'); __inner.hubStep('foe'); }")
            pg.click('#hub-ranked')
            pg.wait_for_timeout(200)
            pg.click('#hub-go')
        pa.wait_for_timeout(2800)
        up = "() => document.getElementById('herald').classList.contains('on')"
        check('both sides are heralded',
              [pa.evaluate(up), pb.evaluate(up)], [True, True])
        said = "() => document.getElementById('herald').textContent"
        check('and each is told who the other is, not themselves',
              [B in pa.evaluate(said), A in pb.evaluate(said)], [True, True])
        check('with a rank beside the name',
              'FOOTMAN' in pa.evaluate(said) or 'MAN-AT-ARMS' in pa.evaluate(said), True)
        check('a rated match cannot be stopped', pa.evaluate(
            "() => document.getElementById('pause').hidden"), True)
        pa.wait_for_timeout(3200)
        check('the card steps aside and the match begins', pa.evaluate(
            """() => [document.getElementById('herald').classList.contains('on'),
                   __game().cd > 0 || __game().t > 0]"""), [False, True])

        br.close()

    print('\n  %d passed, %d failed' % (passed, failed))
    return 1 if failed else 0


if __name__ == '__main__':
    sys.exit(main())
