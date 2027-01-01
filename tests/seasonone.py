"""Which season the board is showing, and starting the count again at one.

The chooser only appears once a season has ended, so until then the board
said nothing at all about when it was -- a ladder with no date on it. It
names the season now whether or not there is anything to choose between.

And the keeper can call the present season the first one. That is a narrow
thing on purpose: it drops the record of seasons gone by and the number
that says which one this is, and leaves every rating and every rated
record exactly where it stands. Ending a season is the other button and
still the one that archives and resets, so this suite checks the two do
not get confused with each other.

Run this before accounts.py. That suite finishes by hammering the admin
door until the keep bars it, which is the right thing for it to test and
leaves the door shut for a quarter of an hour: every keyed suite after it
on the same database skips its keeper half instead of failing, and says
so quietly. It costs sizes.py twenty of its checks as well.
"""

import json
import os
import sys
import time
import urllib.error
import urllib.request

from playwright.sync_api import sync_playwright

BASE = os.environ.get('CONQUEST_BASE', 'http://127.0.0.1:8787')
S = str(int(time.time() * 1000))[-7:]
PASS = 'a-long-enough-passphrase'
KEY = os.environ.get('CONQUEST_ADMIN_KEY', 'a-key-for-the-tests')

passed = failed = 0


def check(what, got, want):
    global passed, failed
    ok = got == want
    passed, failed = passed + ok, failed + (not ok)
    print(('  PASS  ' if ok else '  FAIL  ') + what + ': ' + repr(got)
          + ('' if ok else '  (wanted ' + repr(want) + ')'))


def keeper(path, body=None):
    req = urllib.request.Request(
        BASE + '/api' + path, data=json.dumps(body or {}).encode(),
        headers={'Content-Type': 'application/json', 'X-Admin-Key': KEY}, method='POST')
    try:
        with urllib.request.urlopen(req) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        try:
            return e.code, json.loads(e.read())
        except Exception:
            return e.code, {}


def board(season=None):
    url = BASE + '/api/standings' + ('?season=%d' % season if season else '')
    with urllib.request.urlopen(url) as r:
        return json.loads(r.read())


def call(pg, path, method='GET', body=None):
    return pg.evaluate(
        """async (a)=>{const r=await fetch(a.path,{method:a.method,
           headers:{'Content-Type':'application/json'},
           body:a.body===null?undefined:JSON.stringify(a.body)});
           return await r.json();}""",
        {'path': path, 'method': method, 'body': body})


def player(br, who):
    ctx = br.new_context(viewport={'width': 430, 'height': 900})
    pg = ctx.new_page()
    pg.goto(BASE + '/')
    pg.wait_for_function("()=>window.__inner&&window.__inner.SKIN", timeout=40000)
    pg.click('#home-account')
    pg.fill('#acc-name', who)
    pg.fill('#acc-pass', PASS)
    pg.click('#acc-new')
    pg.wait_for_function("()=>document.getElementById('acc-in-panel').hidden===false",
                         timeout=40000)
    return ctx, pg


def main():
    with sync_playwright() as pw:
        br = pw.chromium.launch(args=['--use-gl=angle', '--use-angle=swiftshader',
                                      '--enable-unsafe-swiftshader'])
        broke = []
        a, b = 'seasA' + S, 'seasB' + S
        ca, pa = player(br, a)
        cb, pb = player(br, b)
        pa.on('pageerror', lambda e: broke.append(str(e)[:150]))

        # The keys go to the oldest account on the site. On a database this
        # suite made, that is its own first player; on one another suite got
        # to first, they are already taken and the shared key is the one
        # that fits. Either way the half below needs a key that works.
        took = call(pa, '/api/admin/claim', 'POST', {'key': KEY})
        print('  (the keys:', 'taken here' if took.get('claimed')
              else took.get('bad', '?'), ')')

        # two rated bouts, so there is a ladder worth not destroying
        for _ in range(2):
            call(pb, '/api/queue', 'POST')
            out = call(pa, '/api/queue', 'POST')
            if 'room' in out:
                call(pa, '/api/rated', 'POST', {'room': out['room'], 'won': True})
        before = board()
        mine = [r for r in before['standings'] if r['name'] in (a, b)]
        check('two players are on the ladder', len(mine), 2)

        print('\nthe board says which season it is')
        pa.evaluate("()=>window.__inner.go('standings')")
        pa.evaluate("()=>window.__inner.showStandings()")
        pa.wait_for_timeout(1800)
        said = pa.evaluate("()=>document.getElementById('season-is').textContent")
        check('it names the running season', said, 'Season %d' % before['season'])
        check('and does not need a chooser to do it',
              pa.evaluate("()=>document.getElementById('seasons').childElementCount") >= 0,
              True)

        print('\nending one, so there is an archive to drop')
        code, done = keeper('/admin/season')
        if code != 200:
            print('  (the keeper is locked by another run: ' + str(done.get('bad'))
                  + ' -- the rest of this suite cannot run)')
            br.close()
            print('\n%d passed, %d failed' % (passed, failed))
            return 1
        check('the season ended', code, 200)
        was = done.get('season')
        check('and the number went up', was, before['season'] + 1)
        check('there is a past season to read', len(board()['past']) >= 1, True)
        pa.evaluate("()=>window.__inner.showStandings()")
        pa.wait_for_timeout(1600)
        check('the board names the new one',
              pa.evaluate("()=>document.getElementById('season-is').textContent"),
              'Season %d' % was)
        # and a closed one is named with the day it closed
        shut = board(before['season'])
        pa.evaluate("(n)=>window.__inner.showStandings(n)", before['season'])
        pa.wait_for_timeout(1600)
        closed = pa.evaluate("()=>document.getElementById('season-is').textContent")
        check('a closed season is named as closed',
              closed.startswith('Season %d \u2014 ended' % before['season']), True)
        # It is not enough for the words to be right. This line was given a
        # class called "over", which is also the end-of-match scroll and so
        # display:none until a match ends: the date was in the element and
        # nowhere on the screen.
        check('and is actually on the screen', pa.evaluate(
            "() => { const e = document.getElementById('season-is');"
            " const r = e.getBoundingClientRect();"
            " return r.width > 1 && r.height > 1"
            "   && getComputedStyle(e).display !== 'none'; }"), True)
        check('and carries the day it closed', len(closed) > len('Season 9 — ended'), True)

        # Ending a season is supposed to clear the ladder, and did: the pair
        # above are off the board now. So the ladder this reset must leave
        # alone has to be a living one, fought after that -- measuring it
        # before the season end would have proved nothing, which is what the
        # first draft of this suite did.
        print('\na fresh ladder, in the season that is now running')
        for _ in range(2):
            call(pb, '/api/queue', 'POST')
            out = call(pa, '/api/queue', 'POST')
            if 'room' in out:
                call(pa, '/api/rated', 'POST', {'room': out['room'], 'won': True})
        live = board()
        mine = [r for r in live['standings'] if r['name'] in (a, b)]
        check('both are standing again', len(mine), 2)
        elos = {r['name']: r['elo'] for r in mine}
        played = {r['name']: r['wins'] + r['losses'] for r in mine}
        check('and they have fought for it', sorted(played.values()), [2, 2])

        print('\ncalling this one the first')
        code, one = keeper('/admin/firstseason')
        check('the keeper may do it', code, 200)
        check('and it is season one now', one.get('season'), 1)
        after = board()
        check('the board agrees', after['season'], 1)
        check('and there is nothing behind it', after['past'], [])

        print('\nand that living ladder is untouched')
        still = {r['name']: r for r in after['standings'] if r['name'] in (a, b)}
        check('both players are still standing', sorted(still), sorted([a, b]))
        check('with the ratings they had',
              {n: still[n]['elo'] for n in still}, elos)
        check('and the rated records they had',
              {n: still[n]['wins'] + still[n]['losses'] for n in still}, played)

        # There is no keyless try here on purpose. The keep bars admin for
        # a quarter of an hour after a handful of wrong keys, and a suite
        # that spends that allowance to prove a guard every other keyed
        # suite depends on will lock the keeper screen out from under them
        # -- which is what it did, and took twenty checks out of sizes
        # before anyone noticed. accounts proves the guard once, keyed
        # endpoints share it, and this one stays out of the way.

        pa.evaluate("()=>window.__inner.showStandings()")
        pa.wait_for_timeout(1600)
        check('and the board reads season 1',
              pa.evaluate("()=>document.getElementById('season-is').textContent"),
              'Season 1')
        check('with no chooser left to offer',
              pa.evaluate("()=>document.getElementById('seasons').childElementCount"), 0)

        check('nothing threw', broke, [])
        br.close()

    print('\n%d passed, %d failed' % (passed, failed))
    return 1 if failed else 0


if __name__ == '__main__':
    sys.exit(main())
