# Accounts, end to end, against the real Worker.
#
# Not a mock: `wrangler dev` runs src/worker.js and src/vault.js on the same
# runtime Cloudflare uses, with a real Durable Object and real SQLite behind
# it. A browser signs up, saves a deck, wins a match, signs out and comes
# back -- because auth that has never been executed is worse than none.
#
# Start the server yourself before running this:
#   cd conquest && npx wrangler dev --port 8787
import os, sys, json, time, urllib.request, urllib.error
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
from playwright.sync_api import sync_playwright

BASE = os.environ.get('CONQUEST_DEV', 'http://127.0.0.1:8787')

try:
    urllib.request.urlopen(BASE + '/api/me', timeout=5).read()
except Exception as e:
    sys.exit(f"no dev server at {BASE} ({e}).\n"
             f"  cd {ROOT} && npx wrangler dev --port 8787")

ok = fail = 0
def check(n, got, want):
    global ok, fail
    good = got == want
    print(f"  {'PASS' if good else 'FAIL'}  {n}: {got}" + ("" if good else f"   expected {want}"))
    ok, fail = ok + good, fail + (not good)

WHO = 'tester' + str(int(time.time()))[-6:]      # a fresh name each run
PASS = 'a-long-enough-password'

with sync_playwright() as pw:
    b = pw.chromium.launch(args=['--use-gl=angle', '--use-angle=swiftshader',
                                 '--enable-unsafe-swiftshader'])
    ctx = b.new_context(viewport={'width': 390, 'height': 844}, has_touch=True, is_mobile=True)
    p = ctx.new_page()
    bad = []
    p.on('pageerror', lambda e: bad.append(str(e)[:200]))
    p.goto(BASE + '/')
    p.wait_for_function("() => window.__inner", timeout=30000)
    p.wait_for_timeout(1500)

    print("\n-- making an account --")
    check("starts signed out", p.evaluate("() => document.getElementById('home-account').textContent"), 'Sign in')
    p.click('#home-account')
    p.fill('#acc-name', WHO)
    p.fill('#acc-pass', PASS)
    p.click('#acc-new')
    p.wait_for_function("() => document.getElementById('acc-in-panel').hidden === false", timeout=30000)
    check("the name is shown back", p.evaluate("() => document.getElementById('acc-who').textContent"), WHO)
    check("the record starts empty",
          p.evaluate("""() => document.getElementById('acc-tally').textContent.replace(/\\s+/g,' ').trim()"""),
          'against the machine0 – 0against people0 – 0'.replace('0 – 0against', '0 – 0against'))

    print("\n-- the password itself never goes anywhere --")
    # Watch the wire: the raw password must appear in no request we send.
    seen = []
    p.on('request', lambda r: seen.append((r.url, (r.post_data or '')[:4000])))
    p.click('#acc-out-btn'); p.wait_for_timeout(700)
    p.click('#home-account'); p.fill('#acc-name', WHO); p.fill('#acc-pass', PASS)
    p.click('#acc-in')
    p.wait_for_function("() => document.getElementById('acc-in-panel').hidden === false", timeout=30000)
    leaked = [u for u, d in seen if PASS in (d or '') or PASS in u]
    check("the raw password is in no request", leaked, [])
    check("something was posted to the keep", any('/api/login' in u for u, d in seen), True)
    check("signing back in worked",
          p.evaluate("() => document.getElementById('acc-who').textContent"), WHO)

    print("\n-- a deck saved to the account --")
    p.evaluate("""async () => {
        const cards = Object.assign({}, __inner.STANDARD);
        await __inner.saveDeck(0, 'warband', cards); }""")
    p.wait_for_timeout(1200)
    far = p.evaluate("async () => (await (await fetch('/api/me')).json()).you.decks")
    check("the keep has it", far[0]['name'] if far else None, 'warband')

    print("\n-- a win is recorded --")
    p.evaluate("() => { __inner.G.you.castle = 40; __inner.endGame('you'); }")
    p.wait_for_timeout(1500)
    rec = p.evaluate("async () => (await (await fetch('/api/me')).json()).you.record")
    check("one win against the machine", rec['wins'], 1)
    check("and nothing against people", rec['pvpWins'] + rec['pvpLosses'], 0)

    print("\n-- it is all still there on a fresh visit --")
    p2 = ctx.new_page()                      # same cookie jar: a return visit
    p2.goto(BASE + '/')
    p2.wait_for_function("() => window.__inner && window.__inner.myDecks", timeout=30000)
    p2.wait_for_timeout(2500)
    check("still signed in", p2.evaluate("() => document.getElementById('home-account').textContent"), WHO)
    check("the deck came with it", p2.evaluate("() => (__inner.myDecks[0]||{}).name"), 'warband')
    check("so did the record",
          p2.evaluate("() => document.getElementById('home-record').textContent"), 'won 1 of 1')

    print("\n-- and a stranger in another browser sees none of it --")
    other = b.new_context()                  # no cookies
    p3 = other.new_page()
    p3.goto(BASE + '/')
    p3.wait_for_function("() => window.__inner", timeout=30000)
    p3.wait_for_timeout(1800)
    check("signed out", p3.evaluate("() => document.getElementById('home-account').textContent"), 'Sign in')
    check("no decks of ours", p3.evaluate("() => (__inner.myDecks[0]||{}).name"), None)
    check("the wrong password is refused", p3.evaluate("""async () => {
        const r = await fetch('/api/login', { method:'POST',
          headers:{'Content-Type':'application/json'},
          body: JSON.stringify({ name: '%s', proof: 'bm90LXRoZS1yaWdodC1wcm9vZi12YWx1ZS1oZXJlPT0=' }) });
        return r.status; }""" % WHO), 401)

    check("no errors on the page", bad, [])
    b.close()

print(f"\n{ok} passed, {fail} failed")
sys.exit(1 if fail else 0)
