"""The greeting, from whichever chair arrives second.

Both sides greet the room as they join it, and whoever is already standing
there hears it. In a friend match that is always the host: it makes the
room and waits, so the guest's greeting lands on somebody.

The queue does not work that way. It tells the second player at once and
the first on their next poll, up to two seconds later, so the guest greets
an empty room and the words are gone by the time the host arrives. The
host then knew neither what the guest was wearing nor what deck they had
brought, and dealt a rated match against the standard muster whatever the
other player had actually mustered.

From the chair that looked like a skin bug -- yours showed to them and
theirs did not show to you -- which is how it was reported. The deck was
the worse half of it, and silent.

So this suite runs the same handshake twice, once with the host waiting
and once with the guest greeting an empty room, and asks the same three
questions of both: do they know each other's deck, each other's name, and
each other's skin. Plus the thing the fix could have broken -- the host
must deal once for an arrival, not once for every word it hears.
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


def grant(who, skin):
    req = urllib.request.Request(
        BASE + '/api/admin/grant', data=json.dumps({'name': who, 'skin': skin}).encode(),
        headers={'Content-Type': 'application/json', 'X-Admin-Key': KEY}, method='POST')
    try:
        with urllib.request.urlopen(req) as r:
            return r.status
    except urllib.error.HTTPError as e:
        return e.code


def call(pg, path, method='GET', body=None):
    return pg.evaluate(
        """async (a)=>{const r=await fetch(a.path,{method:a.method,
           headers:{'Content-Type':'application/json'},
           body:a.body===null?undefined:JSON.stringify(a.body)});
           return await r.json();}""",
        {'path': path, 'method': method, 'body': body})


# newGame REPLACES G rather than emptying it, so a deal is a new object
# where the old one was. Counting replacements, not objects: the board that
# is already there when the watch starts is not a deal.
COUNT_DEALS = """() => {
  window.__deals = 0;
  window.__lastG = window.__inner.G;
  setInterval(() => { const g = window.__inner.G;
    if (g && g !== window.__lastG) { window.__lastG = g; window.__deals++; } }, 40);
}"""
RESET_DEALS = ("() => { window.__deals = 0;"
               " window.__lastG = window.__inner.G; }")

STATE = """() => { const I = window.__inner; return {
  theirDeck: !!I.NET.theirDeck, theirName: I.NET.theirName,
  foe: I.WEAR.foe, you: I.WEAR.you, role: I.NET.role }; }"""


def player(br, who, skin, deckname, broke):
    ctx = br.new_context(viewport={'width': 430, 'height': 900})
    pg = ctx.new_page()
    pg.on('pageerror', lambda e: broke.append(who + ': ' + str(e)[:140]))
    pg.goto(BASE + '/')
    pg.wait_for_function("()=>window.__inner&&window.__inner.SKIN", timeout=40000)
    pg.click('#home-account')
    pg.fill('#acc-name', who)
    pg.fill('#acc-pass', PASS)
    pg.click('#acc-new')
    pg.wait_for_function("()=>document.getElementById('acc-in-panel').hidden===false",
                         timeout=40000)
    grant(who, skin)
    call(pg, '/api/wear', 'PUT', {'worn': [skin]})
    pg.reload()
    pg.wait_for_function("()=>window.__inner&&window.__inner.me", timeout=40000)
    pg.wait_for_timeout(800)
    # a muster of their own, so the name alone says whether the deck crossed
    pg.evaluate("(n)=>window.__inner.useDeck(n,"
                " Object.assign({}, window.__inner.STANDARD))", deckname)
    pg.evaluate(COUNT_DEALS)
    return ctx, pg


def main():
    with sync_playwright() as pw:
        br = pw.chromium.launch(args=['--use-gl=angle', '--use-angle=swiftshader',
                                      '--enable-unsafe-swiftshader'])
        broke = []
        a, b = 'greetA' + S, 'greetB' + S
        ca, pa = player(br, a, 'darkknight', 'the iron watch', broke)
        cb, pb = player(br, b, 'darkknight', 'the long siege', broke)

        check('each is wearing their own skin before anything',
              [pa.evaluate("()=>window.__inner.WEAR.you.knight"),
               pb.evaluate("()=>window.__inner.WEAR.you.knight")],
              ['darkknight', 'darkknight'])

        # ---- a friend match: the host is already standing in the room ----
        print('\n-- a friend match, host waiting --')
        code = 'greet' + S
        pa.evaluate("(c)=>{ window.__inner.go('match');"
                    " window.__inner.NET.open(c, true); }", code)
        pa.wait_for_timeout(1500)
        pb.evaluate("(c)=>{ window.__inner.go('match');"
                    " window.__inner.NET.open(c, false);"
                    " window.__inner.G.mirror = true; }", code)
        pa.wait_for_timeout(3000)
        pb.wait_for_timeout(500)
        ha, hb = pa.evaluate(STATE), pb.evaluate(STATE)
        check('the host has the guest\'s deck', ha['theirDeck'], True)
        check('and knows what they called it', ha['theirName'], 'the long siege')
        check('and sees what they are wearing', ha['foe'], {'knight': 'darkknight'})
        check('the guest has the host\'s deck', hb['theirDeck'], True)
        check('and knows what they called it', hb['theirName'], 'the iron watch')
        check('and sees what they are wearing', hb['foe'], {'knight': 'darkknight'})
        check('the host dealt once for the one arrival',
              pa.evaluate("()=>window.__deals"), 1)
        pa.evaluate("()=>window.__inner.NET.close()")
        pb.evaluate("()=>window.__inner.NET.close()")
        pa.wait_for_timeout(500)
        # Their deck is dropped when they go, and their skin has to go with
        # it. Kept, the next person you met took the field in the last one's
        # colours until they happened to greet you -- and the queue is
        # exactly the case where they never did.
        check('and the opponent is undressed when they leave',
              pa.evaluate("()=>window.__inner.WEAR.foe"), {})
        check('while your own skin stays on',
              pa.evaluate("()=>window.__inner.WEAR.you"), {'knight': 'darkknight'})

        # ---- the queue: the guest greets a room nobody is in yet ----
        # The second to ask is handed the room at once; the first finds out on
        # their next poll. This is that gap, made certain rather than hoped
        # for: the guest joins and greets, and only then does the host arrive.
        print('\n-- the queue, guest greeting an empty room --')
        for pg in (pa, pb):
            pg.evaluate(RESET_DEALS)
        room = 'queue' + S
        pb.evaluate("(c)=>{ const I = window.__inner; I.NET.bout = c;"
                    " I.go('match'); I.NET.open(c, false); I.G.mirror = true; }", room)
        pb.wait_for_timeout(2200)          # the host is still polling
        pa.evaluate("(c)=>{ const I = window.__inner; I.NET.bout = c;"
                    " I.go('match'); I.NET.open(c, true); }", room)
        pa.wait_for_timeout(3200)
        pb.wait_for_timeout(500)
        qa, qb = pa.evaluate(STATE), pb.evaluate(STATE)
        check('the host arriving late still has the guest\'s deck',
              qa['theirDeck'], True)
        check('and knows what they called it', qa['theirName'], 'the long siege')
        check('and sees what they are wearing', qa['foe'], {'knight': 'darkknight'})
        check('the guest has the host\'s deck', qb['theirDeck'], True)
        check('and knows what they called it', qb['theirName'], 'the iron watch')
        check('and sees what they are wearing', qb['foe'], {'knight': 'darkknight'})
        check('the host still dealt once, not once per word',
              pa.evaluate("()=>window.__deals"), 1)
        check('and the bowing stopped', pa.evaluate(
            "()=>window.__inner.NET.answered === true"
            " || window.__inner.NET.answered === false"), True)

        # ---- a page may claim anything; it is not dressed for it ----
        print('\n-- a claim the build cannot honour --')
        pa.evaluate("""()=>{ window.__inner.NET.receive([{ k:'also',
          from:'someone-else', c: window.__inner.NET.code,
          b: { role:'guest', mark:'x', who:'theirs',
               wear:{ knight:'nosuchskin', tank:'darkknight' } } }]); }""")
        pa.wait_for_timeout(300)
        after = pa.evaluate("()=>window.__inner.WEAR.foe")
        check('a skin this build has never heard of dresses nobody',
              'knight' in after, False)
        check('and one worn on the wrong unit is refused too',
              'tank' in after, False)

        check('nothing threw', broke, [])
        br.close()

    print('\n%d passed, %d failed' % (passed, failed))
    return 1 if failed else 0


if __name__ == '__main__':
    sys.exit(main())
