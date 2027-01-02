"""Skins: what you own, what you are wearing, and who can see it.

A skin changes two lookups -- the face on a card and the body on the field
-- and nothing a rule reads, so none of this can move the balance. What it
can get wrong is everything around it: wearing something you were never
granted, wearing two for one unit, or wearing a thing your opponent cannot
see, which would make a cosmetic worth nothing.

Needs the keep running, because ownership is the whole point and ownership
lives on the server. On a keep with no admin key set, only the oldest
account may take one -- so on a fresh database this wants running before
the suites that make accounts of their own, or it will have nobody to
grant with and will say so rather than pretend.
"""
import os
import sys
import json
import time
import urllib.error
import urllib.request

from playwright.sync_api import sync_playwright

BASE = os.environ.get('CONQUEST_BASE', 'http://127.0.0.1:8787')
STAMP = str(int(time.time() * 1000))[-7:]
WHO = 'wardrobe' + STAMP
PASS = 'a-long-enough-passphrase'
# The same key the accounts suite claims, so the two can share a keep: on a
# local database one of them gets there first and the other must still work.
KEY = os.environ.get('CONQUEST_ADMIN_KEY', 'a-key-for-the-tests')

passed = failed = 0


def check(what, got, want):
    global passed, failed
    ok = got == want
    passed, failed = passed + ok, failed + (not ok)
    print(('  PASS  ' if ok else '  FAIL  ') + what + ': ' + repr(got)
          + ('' if ok else '  (wanted ' + repr(want) + ')'))


def post(path, body, key=None, method='POST'):
    req = urllib.request.Request(
        BASE + path, data=json.dumps(body).encode(),
        headers={'Content-Type': 'application/json',
                 **({'X-Admin-Key': key} if key else {})},
        method=method)
    try:
        with urllib.request.urlopen(req) as r:
            return r.status, json.loads(r.read() or b'{}')
    except urllib.error.HTTPError as e:
        try:
            return e.code, json.loads(e.read() or b'{}')
        except Exception:
            return e.code, {}


def main():
    with sync_playwright() as pw:
        br = pw.chromium.launch(args=['--use-gl=angle', '--use-angle=swiftshader',
                                      '--enable-unsafe-swiftshader'])
        ctx = br.new_context(viewport={'width': 430, 'height': 920})
        p = ctx.new_page()
        broke = []
        p.on('pageerror', lambda e: broke.append(str(e)[:200]))
        p.goto(BASE + '/')
        p.wait_for_function("() => window.__inner && window.__inner.SKIN", timeout=40000)

        print('\nmaking somebody to dress')
        p.click('#home-account')
        p.fill('#acc-name', WHO)
        p.fill('#acc-pass', PASS)
        p.click('#acc-new')
        p.wait_for_function(
            "() => document.getElementById('acc-in-panel').hidden === false",
            timeout=40000)
        check('signed in', p.evaluate(
            "() => document.getElementById('acc-who').textContent"), WHO)
        # signing in is the whole of the gate: owning nothing is something
        # to find in there, not a reason to hide the door
        check('the wardrobe is there for anyone signed in', p.evaluate(
            "() => document.getElementById('acc-wr-menu').hidden"), False)
        p.click('#acc-wardrobe-btn')
        p.wait_for_timeout(600)
        check('and owning nothing it says so rather than sitting blank',
              p.evaluate("() => document.querySelectorAll('#wr-lib .wr-card').length"), 0)
        p.click('#wr-home')
        p.wait_for_timeout(400)

        print('\nthe keeper grants one')
        # Whoever made the first account here holds the keys. On a keep that
        # already has them this call is refused, which is fine: the grant
        # below then needs the real key and the test says so rather than
        # pretending it passed.
        # Claimed through the page, because the claim wants a session and
        # this account is the one holding it. On a keep whose keys are
        # already somebody's this is refused, and the test says so instead
        # of reporting a pass it did not earn.
        claim = p.evaluate(
            """async (key) => { const r = await fetch('/api/admin/claim',
                 {method: 'POST', headers: {'Content-Type': 'application/json'},
                  body: JSON.stringify({key: key})});
                 return r.status; }""", KEY)
        # 409 means a previous run already claimed them with this same value,
        # which is fine; the grant below is what actually proves it.
        code, out = post('/api/admin/grant', {'name': WHO, 'skin': 'darkknight'}, KEY)
        if code == 401:
            print('  SKIP  the keys here belong to somebody else (claim said'
                  ' %d), so there is nobody this test may grant with' % claim)
            print('\n  %d passed, %d failed' % (passed, failed))
            br.close()
            return 1 if failed else 0
        check('the grant is taken', (code, out.get('granted')), (200, True))
        code, _ = post('/api/admin/grant', {'name': 'nobody' + STAMP,
                                            'skin': 'darkknight'}, KEY)
        check('granting to somebody who is not there is refused', code, 404)

        print('\nwhat the page is told')
        p.reload()
        p.wait_for_function("() => window.__inner && window.__inner.SKIN", timeout=40000)
        p.click('#home-account')
        p.wait_for_timeout(1200)
        p.click('#acc-wardrobe-btn')
        p.wait_for_timeout(700)
        check('and it opens a page of its own', p.evaluate(
            "() => document.getElementById('view-wardrobe').hidden"), False)
        check('with the account put away behind it', p.evaluate(
            "() => document.getElementById('view-account').hidden"), True)
        check('the skin is in the library', p.evaluate(
            "() => document.querySelectorAll('#wr-lib .wr-card').length"), 1)
        check('and nothing is in play yet', p.evaluate(
            "() => document.querySelectorAll('#wr-field .wr-card').length"), 0)
        check('the card carries its own name and the unit it dresses', p.evaluate(
            """() => { const c = document.querySelector('#wr-lib .wr-card');
                 return [c.querySelector('.nm').textContent,
                         c.querySelector('.ut').textContent]; }"""),
            ['Dark Knight', 'knight'])

        print('\nputting it on')
        # a tap with no travel moves a card across, which is the drag's own
        # short path and the only one that works one-handed
        p.evaluate("""() => { const c = document.querySelector('#wr-lib .wr-card');
            c.dispatchEvent(new PointerEvent('pointerdown',
              {bubbles: true, clientX: 10, clientY: 10, pointerId: 1}));
            c.dispatchEvent(new PointerEvent('pointerup',
              {bubbles: true, clientX: 10, clientY: 10, pointerId: 1})); }""")
        p.wait_for_timeout(900)
        check('it moves into the field', p.evaluate(
            "() => document.querySelectorAll('#wr-field .wr-card').length"), 1)
        check('the game knows it is worn', p.evaluate(
            "() => (window.__inner.WEAR.you || {}).knight"), 'darkknight')
        check('and the keep was told', p.evaluate(
            """async () => { const j = await (await fetch('/api/me')).json();
                 return (j.you.skins || []).filter(s => s.worn).map(s => s.skin); }"""),
            ['darkknight'])

        print('\nonly one to a unit')
        # a second skin for the same unit, owned and all, must be refused
        p.evaluate("""() => { window.__inner.SKIN.testknight =
            {unit: 'knight', name: 'Test Knight', art: 'knight',
             face: window.__inner.SKIN.darkknight.face};
            const M = window.__inner.me;
            M.skins = M.skins.concat([{skin: "testknight", worn: false}]);
            window.__inner.renderWardrobe(); }""")
        p.wait_for_timeout(400)
        p.evaluate("""() => { const c = document.querySelector('#wr-lib .wr-card');
            c.dispatchEvent(new PointerEvent('pointerdown',
              {bubbles: true, clientX: 10, clientY: 10, pointerId: 1}));
            c.dispatchEvent(new PointerEvent('pointerup',
              {bubbles: true, clientX: 10, clientY: 10, pointerId: 1})); }""")
        p.wait_for_timeout(500)
        check('the second one stays in the library', p.evaluate(
            "() => document.querySelectorAll('#wr-field .wr-card').length"), 1)
        check('and it says why', p.evaluate(
            "() => document.getElementById('wr-note').textContent.slice(0, 34)"),
            'You are already wearing Dark Knigh')

        print('\nwearing what is not yours')
        # no session on this one, so it is turned away before ownership is
        # even looked at
        code, out = post('/api/wear', {'worn': ['somethingelse']}, method='PUT')
        check('a stranger cannot set what somebody wears', code, 401)
        # and signed in, a skin that was never granted is still refused
        owned = p.evaluate(
            """async () => { const r = await fetch('/api/wear',
                 {method: 'PUT', headers: {'Content-Type': 'application/json'},
                  body: JSON.stringify({worn: ['somethingelse']})});
                 return r.status; }""")
        check('and nor can its owner wear what they were never given', owned, 403)

        print('\ntaking it off again')
        # dragging a worn card back down to the library, with a real drag
        # rather than the tap, because the two are different paths
        fld = p.query_selector('#wr-field .wr-card')
        lib = p.query_selector('#wr-lib')
        fb, lb = fld.bounding_box(), lib.bounding_box()
        p.mouse.move(fb['x'] + fb['width'] / 2, fb['y'] + fb['height'] / 2)
        p.mouse.down()
        p.mouse.move(lb['x'] + lb['width'] / 2, lb['y'] + lb['height'] / 2, steps=10)
        p.mouse.up()
        p.wait_for_timeout(900)
        check('it goes back to the library', p.evaluate(
            "() => [document.querySelectorAll('#wr-field .wr-card').length,"
            "       document.querySelectorAll('#wr-lib .wr-card').length]"), [0, 2])
        check('and nothing is worn for that unit any more', p.evaluate(
            "() => (window.__inner.WEAR.you || {}).knight || null"), None)
        # put it back on for the rest of the run
        p.evaluate("""() => { const c = [...document.querySelectorAll('#wr-lib .wr-card')]
                 .find(c => c.dataset.skin === 'darkknight');
            c.dispatchEvent(new PointerEvent('pointerdown',
              {bubbles: true, clientX: 10, clientY: 10, pointerId: 1}));
            c.dispatchEvent(new PointerEvent('pointerup',
              {bubbles: true, clientX: 10, clientY: 10, pointerId: 1})); }""")
        p.wait_for_timeout(700)
        p.click('#wr-home')
        p.wait_for_timeout(600)
        check('Back returns to the account', p.evaluate(
            "() => [document.getElementById('view-wardrobe').hidden,"
            "       document.getElementById('view-account').hidden]"), [True, False])

        print('\nhanding one out from the keeper screen')
        # The same grant, done the way it will actually be done: the key is
        # typed into that screen and never leaves it.
        k = ctx.new_page()
        k.goto(BASE + '/?keeper=1')
        k.wait_for_function("() => document.getElementById('admin-key')", timeout=40000)
        k.fill('#admin-key', KEY)
        k.click('#admin-go')
        k.wait_for_timeout(1800)
        shut = k.evaluate("() => document.getElementById('keeperwork').hidden")
        if shut:
            # the keep bars admin tries after a few bad keys, which is the
            # point of the guard; say so rather than call it a break
            why = k.evaluate("() => document.getElementById('admin-note').textContent")
            print('  SKIP  the screen would not open: ' + repr(why))
        else:
            check('the key opens the screen', shut, False)
            # every skin the build knows, not a fixed list: this named
            # only the Dark Knight and broke the day two sets were added,
            # which is the test being wrong rather than the screen
            opts = k.evaluate("() => [...document.querySelectorAll('#grant-skin option')]"
                              ".map(o => o.value)")
            known = k.evaluate("() => Object.keys(window.__inner.SKIN)")
            check('every skin the build knows is there to choose from',
                  sorted(opts), sorted(known))
            check('including the one this suite hands out',
                  'darkknight' in opts, True)
            # and it is the one handed out, whatever the list is ordered by
            k.select_option('#grant-skin', 'darkknight')
            k.fill('#grant-who', WHO)
            k.click('#grant-form button[type=submit]')
            k.wait_for_timeout(1500)
            check('it says who has it now', 'Dark Knight' in k.evaluate(
                "() => document.getElementById('grant-note').textContent"), True)
            k.fill('#grant-who', 'nobody' + STAMP)
            k.click('#grant-form button[type=submit]')
            k.wait_for_timeout(1500)
            check('and refuses a name that is not there', k.evaluate(
                "() => document.getElementById('grant-note').textContent"),
                'nobody by that name')

        # A grant with no key is refused, but proving it here is not free:
        # a wrong key counts against the keep's guard, and enough of them
        # bar the door for a quarter of an hour -- which would then be
        # spent out of the accounts suite's allowance rather than this
        # one's. That suite already proves a bad key is turned away.

        print('\nconsole: ' + (repr(broke[:2]) if broke else 'clean'))
        check('no page errors', broke, [])
        br.close()

    print('\n  %d passed, %d failed' % (passed, failed))
    return 1 if failed else 0


if __name__ == '__main__':
    sys.exit(main())
