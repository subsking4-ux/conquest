"""A match ends at five minutes, on what is still standing.

The wall drops at two minutes, so the war is three. Before this a siege
neither side could finish ran until somebody quit. Now the horns sound at
five and the keep with more left wins; level keeps are a draw, which is a
third outcome the result scroll had never had to show.

Whether the horns sounded or a keep actually fell is read off the clock
rather than sent, so a guest reading the end out of a snapshot works it
out the same way and the wire needed nothing added to it.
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


def ends_at(page, mine, theirs):
    """Put the clock on five minutes with those two keeps and see."""
    page.evaluate(
        "([mine, theirs]) => { const G = __inner.G;"
        " G.phase = 'war'; G.winner = null;"
        " document.getElementById('over').classList.remove('on');"
        " G.t = 299.8; G.you.castle = mine; G.ai.castle = theirs; }", [mine, theirs])
    page.wait_for_timeout(450)
    return page.evaluate(
        "() => ({ phase: __inner.G.phase, winner: __inner.G.winner,"
        " head: document.getElementById('over-h').textContent,"
        " body: document.getElementById('over-p').textContent.replace(/\\s+/g, ' '),"
        " cls: document.querySelector('.scroll').className })")


def main():
    with sync_playwright() as pw:
        b = pw.chromium.launch(args=['--use-gl=angle', '--use-angle=swiftshader',
                                     '--enable-unsafe-swiftshader'])
        page = b.new_page()
        broke = []
        page.on('pageerror', lambda e: broke.append(str(e)[:160]))
        page.goto(BASE + '/?play=1')
        page.wait_for_function('() => window.__inner && window.__inner.G', timeout=30000)
        page.wait_for_timeout(800)

        check('five minutes in all', page.evaluate('() => __inner.R.matchSec'), 300)
        check('three of them after the wall', page.evaluate(
            '() => __inner.R.matchSec - __inner.R.wallSec'), 180)

        # the clock counts what is left, not what has gone
        page.evaluate("() => { const G = __inner.G; G.phase = 'war'; G.t = 250;"
                      " G.you.castle = 40; G.ai.castle = 20; }")
        page.wait_for_timeout(400)
        check('the war clock counts down', page.evaluate(
            "() => document.getElementById('timer').textContent"), '0:50')
        check('and the match is still running', page.evaluate(
            '() => __inner.G.phase'), 'war')

        won = ends_at(page, 40, 20)
        check('the fuller keep takes it', won['winner'], 'you')
        check('and is told so', won['head'], 'you hold the field')
        check('with both keeps named', 'theirs at 20/50' in won['body'], True)

        lost = ends_at(page, 12, 33)
        check('the emptier keep loses it', lost['winner'], 'foe')
        check('and is told so', lost['head'], 'they hold the field')

        level = ends_at(page, 25, 25)
        check('level keeps are a draw', level['winner'], 'draw')
        check('which says so rather than claiming a winner',
              level['head'], 'the horns sound')
        check('and is neither won nor lost on the scroll',
              'win' in level['cls'].split() or 'lose' in level['cls'].split(), False)
        check('having a face of its own', 'drawn' in level['cls'].split(), True)

        # a keep that actually falls still reads as it always did
        page.evaluate("() => { const G = __inner.G; G.phase = 'war'; G.winner = null;"
                      " G.t = 140; G.you.castle = 25; G.ai.castle = 0;"
                      " document.getElementById('over').classList.remove('on');"
                      " __inner.endGame('you'); }")
        page.wait_for_timeout(350)
        fell = page.evaluate(
            "() => ({ head: document.getElementById('over-h').textContent,"
            " body: document.getElementById('over-p').textContent.replace(/\\s+/g, ' ') })")
        check('a keep taken before time still reads that way',
              fell['head'], 'castle taken')
        check('and says when', 'in 2:20' in fell['body'], True)

        # a draw crosses the wire as a draw, not as somebody's win
        check('a draw mirrors to a draw', page.evaluate(
            "() => { const s = __inner.snapshot(); s.win = 'draw';"
            " return __inner.mirrorSnap(s).win; }"), 'draw')
        check('where a win still swaps sides', page.evaluate(
            "() => { const s = __inner.snapshot(); s.win = 'you';"
            " return __inner.mirrorSnap(s).win; }"), 'foe')

        check('no errors', broke, [])
        b.close()

    print('\n' + str(passed) + ' passed, ' + str(failed) + ' failed')
    return 1 if failed else 0


if __name__ == '__main__':
    sys.exit(main())
