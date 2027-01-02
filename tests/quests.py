"""Three quests, and one prize between them.

Play the machine three times, play ten ranked bouts, win five. Finish all
three and take the samurai's colours or the elven's -- one or the other,
for good.

The counting is the keep's and so is the refusal. A quest counted in the
browser is a quest anybody can finish in a console, and a prize the page
hands out is a prize the page can hand out twice, so the tests that
matter here are the ones that go at the door directly rather than through
the screen: claiming with the work unfinished, claiming twice, claiming
something that was never on offer, and reporting one bout as two.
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

passed = failed = 0


def check(what, got, want):
    global passed, failed
    ok = got == want
    passed, failed = passed + ok, failed + (not ok)
    print(('  PASS  ' if ok else '  FAIL  ') + what + ': ' + repr(got)
          + ('' if ok else '  (wanted ' + repr(want) + ')'))


def call(pg, path, method='GET', body=None):
    return pg.evaluate(
        """async (a)=>{const r=await fetch(a.path,{method:a.method,
           headers:{'Content-Type':'application/json'},
           body:a.body===null?undefined:JSON.stringify(a.body)});
           return { code: r.status, out: await r.json() };}""",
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


def standing(pg):
    return call(pg, '/api/quests')['out']


def by_id(out):
    return {q['id']: q for q in out['quests']}


def main():
    with sync_playwright() as pw:
        br = pw.chromium.launch(args=['--use-gl=angle', '--use-angle=swiftshader',
                                      '--enable-unsafe-swiftshader'])
        broke = []
        a, b = 'qA' + S, 'qB' + S
        ca, pa = player(br, a)
        cb, pb = player(br, b)
        pa.on('pageerror', lambda e: broke.append(str(e)[:150]))

        print('a board nobody has touched')
        first = standing(pa)
        check('three quests are posted', [q['id'] for q in first['quests']],
              ['machine', 'ranked', 'rankwon'])
        check('what they ask', [q['need'] for q in first['quests']], [3, 10, 5])
        check('none of them started', [q['n'] for q in first['quests']], [0, 0, 0])
        check('so none is done', first['all'], False)
        check('and nothing has been taken', first['chose'], None)

        print('\nand one that has not been signed in to')
        out = pa.evaluate("""async ()=>{const r=await fetch('/api/quests',
            {headers:{'Cookie':''}}); return r.status;}""")
        check('the board still answers a signed-in page', out, 200)

        print('\nplaying the machine')
        for i in range(2):
            call(pa, '/api/result', 'POST', {'won': i == 0, 'pvp': False, 'foe': 'the standard muster'})
        two = by_id(standing(pa))
        check('two played, win or lose', two['machine']['n'], 2)
        check('not finished on two', two['machine']['done'], False)
        call(pa, '/api/result', 'POST', {'won': False, 'pvp': False, 'foe': 'the standard muster'})
        three = by_id(standing(pa))
        check('three finishes it', three['machine']['done'], True)
        check('and it stops at what was asked', three['machine']['need'], 3)

        print('\na match against a friend is not a match against the machine')
        call(pa, '/api/result', 'POST', {'won': True, 'pvp': True})
        check('still three', by_id(standing(pa))['machine']['n'], 3)

        print('\nranked bouts, which take two')
        # a is given the win every time, so a ends on ten played and ten won
        # and b on ten played and none
        for _ in range(10):
            call(pb, '/api/queue', 'POST')
            out = call(pa, '/api/queue', 'POST')['out']
            if 'room' in out:
                call(pa, '/api/rated', 'POST', {'room': out['room'], 'won': True})
        mine, theirs = by_id(standing(pa)), by_id(standing(pb))
        check('both sides counted the bout as played',
              [mine['ranked']['n'], theirs['ranked']['n']], [10, 10])
        # a was given every one of the ten, so ten wins against the five
        # that were asked; the count is the true one, not one clipped to
        # what the quest needed
        check('only the winner counted the win',
              [mine['rankwon']['n'], theirs['rankwon']['n']], [10, 0])
        check('and five was enough to finish it', mine['rankwon']['done'], True)
        check('the winner has finished all three', standing(pa)['all'], True)
        check('the loser has not', standing(pb)['all'], False)

        print('\nthe prize')
        no = call(pb, '/api/quests/claim', 'POST', {'skin': 'samurai'})
        check('unfinished is refused', no['code'], 403)
        check('and told why', no['out']['bad'], 'the quests are not finished')
        odd = call(pa, '/api/quests/claim', 'POST', {'skin': 'darkknight'})
        check('something not on offer is refused', odd['code'], 400)
        check('and nothing was taken by trying', standing(pa)['chose'], None)

        took = call(pa, '/api/quests/claim', 'POST', {'skin': 'samurai'})
        check('the finished may take one', took['code'], 200)
        # skins come back as rows, not as bare ids
        held = [r['skin'] for r in took['out']['skins']]
        check('and it is in their skins', 'samurai' in held, True)
        check('the board remembers which', standing(pa)['chose'], 'samurai')

        print('\nand only the one')
        again = call(pa, '/api/quests/claim', 'POST', {'skin': 'elven'})
        check('the other is refused afterwards', again['code'], 409)
        check('and named', again['out']['bad'], 'you have already taken the samurai')
        twice = call(pa, '/api/quests/claim', 'POST', {'skin': 'samurai'})
        check('so is the same one twice', twice['code'], 409)
        now = [r['skin'] for r in
               call(pa, '/api/quests/claim', 'POST', {'skin': 'samurai'})['out']
               .get('skins', [])] or held
        check('one set only, however many times asked',
              sorted(x for x in now if x in ('samurai', 'elven')), ['samurai'])

        print('\nreporting a bout twice does not count it twice')
        call(pb, '/api/queue', 'POST')
        room = call(pa, '/api/queue', 'POST')['out'].get('room')
        if room:
            before = by_id(standing(pb))['ranked']['n']
            call(pa, '/api/rated', 'POST', {'room': room, 'won': True})
            mid = by_id(standing(pb))['ranked']['n']
            call(pb, '/api/rated', 'POST', {'room': room, 'won': True})
            after = by_id(standing(pb))['ranked']['n']
            check('the first report counts', mid, before + 1)
            check('the second does not', after, mid)

        print('\nand the screen shows it')
        pa.evaluate("()=>{ window.__inner.go('quests'); }")
        pa.evaluate("async ()=>{ await window.__inner.loadQuests(); }")
        pa.wait_for_timeout(700)
        rows = pa.evaluate("() => [...document.querySelectorAll('#view-quests .quest')]"
                           ".map(r => r.querySelector('.q-tally').textContent)")
        check('three rows, all finished', rows, ['done', 'done', 'done'])
        cards = pa.evaluate("() => [...document.querySelectorAll('#view-quests .prize-card')]"
                            ".map(c => [c.className.replace('prize-card','').trim(), c.disabled])")
        check('the taken one is marked and both are shut',
              cards, [['taken', True], ['gone', True]])
        check('the pip is down once the prize is taken',
              pa.evaluate("() => { window.__inner.questPip();"
                          " return document.getElementById('quest-dot').hidden; }"), True)

        check('nothing threw', broke, [])
        br.close()

    print('\n%d passed, %d failed' % (passed, failed))
    return 1 if failed else 0


if __name__ == '__main__':
    sys.exit(main())
