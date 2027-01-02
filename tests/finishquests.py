"""The keeper calls somebody's quests finished.

It has to open the choice they would have earned and nothing beyond it: no
skin handed over, one pick, and the real counts still there underneath, so a
name typed wrong can be put back. Run before accounts.py, which bars the
admin door on its way out.
"""
import json
import os
import sys
import time
import urllib.error
import urllib.request

from playwright.sync_api import sync_playwright
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import quests as Q

BASE, S = Q.BASE, Q.S
KEY = os.environ.get('CONQUEST_ADMIN_KEY', 'a-key-for-the-tests')
check = Q.check


def keeper(body, key=KEY):
    req = urllib.request.Request(BASE + '/api/admin/quests', method='POST', data=json.dumps(body).encode(),
                                 headers={'Content-Type': 'application/json', 'X-Admin-Key': key})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read() or b'{}')


with sync_playwright() as pw:
    br = pw.chromium.launch(args=['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader'])
    broke = []
    a, b = 'fA' + S, 'fB' + S
    ca, pa = Q.player(br, a); cb, pb = Q.player(br, b)
    for p in (pa, pb): p.on('pageerror', lambda e: broke.append(str(e)[:200]))
    Q.call(pa, '/api/admin/claim', 'POST', {'key': KEY})
    code, _ = keeper({'name': 'nobody' + S})
    if code in (403, 429):
        print('  SKIP  the keys here belong to somebody else, or the door is barred'); sys.exit(0)
    check('a name that is not there is refused', code, 404)
    check('so is anyone without the key', Q.call(pa, '/api/admin/quests', 'POST', {'name': a})['code'], 403)

    Q.call(pa, '/api/result', 'POST', {'won': True, 'deck': 'standard'})
    before = Q.standing(pa)
    print('\nfrom the keeper screen')
    k = ca.new_page(); k.on('pageerror', lambda e: broke.append(str(e)[:200]))
    k.goto(BASE + '/?keeper=1'); k.wait_for_function("() => window.__inner")
    k.fill('#admin-key', KEY); k.click('#admin-go')
    k.wait_for_function("() => !document.getElementById('keeperwork').hidden", timeout=20000)

    def press(name, what):
        k.fill('#fin-who', name); k.click(what)
        k.wait_for_function("() => document.getElementById('fin-who').value === '' ||"
                            " document.getElementById('fin-note').textContent === 'nobody by that name'")
        return k.inner_text('#fin-note')
    go, undo = '#fin-form button[type=submit]', '#fin-undo'
    check('it says so, whatever the case typed', press(a.upper(), go), a + ' is done \u2014 they can choose a prize now')
    now = Q.standing(pa)
    check('all three are done', [q['done'] for q in now['quests']], [True] * 3)
    check('and the true counts are underneath', [q['n'] for q in now['quests']], [q['n'] for q in before['quests']])
    check('no prize was chosen for them', now['chose'], None)
    check('nobody else moved', Q.standing(pb)['all'], False)

    print('\nundone, then done again')
    check('undo says so', press(a, undo), a + ' is back to their own counts')
    check('and puts them back exactly', Q.standing(pa), before)
    check('the claim is shut again', Q.call(pa, '/api/quests/claim', 'POST', {'skin': 'elven'})['code'], 403)
    press(a, go); press(a, go)

    print('\nthe player')
    pa.evaluate("() => __inner.go('hub')"); pa.wait_for_timeout(800)
    check('the board on the wall says done', pa.evaluate(
        "() => [...document.querySelectorAll('.qb-note i')].map(e => e.textContent)"), ['done'] * 3)
    check('and the seal is up', pa.evaluate("() => document.getElementById('quest-dot').hidden"), False)
    pa.click('#hub-quests'); pa.wait_for_timeout(700)
    check('both prizes can be taken', pa.evaluate(
        "() => [...document.querySelectorAll('.prize-card')].map(c => c.disabled)"), [False, False])
    check('the bars are full', pa.evaluate(
        "() => [...document.querySelectorAll('.q-bar span')].map(e => e.style.width)"), ['100%'] * 3)
    check('they take one', Q.call(pa, '/api/quests/claim', 'POST', {'skin': 'elven'})['code'], 200)
    check('and not the other', Q.call(pa, '/api/quests/claim', 'POST', {'skin': 'samurai'})['code'], 409)
    check('finishing again gives no second pick', press(a, go), a + ' has already taken Elven')
    check('and undoing leaves it theirs', press(a, undo), a + ' is back to their own counts \u2014 they keep Elven')
    check('a wrong name is said plainly', press('nobody' + S, go), 'nobody by that name')
    k.fill('#fin-who', b)
    k.evaluate("() => document.getElementById('fin-note').textContent = ''")
    k.locator('.kpanel', has=k.locator('#fin-form')).screenshot(path='/tmp/fin.png')
    check('nothing threw', broke, [])
    br.close()
print('\n%d passed, %d failed' % (Q.passed, Q.failed)); sys.exit(1 if Q.failed else 0)
