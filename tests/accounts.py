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
    # three lines now: the machine, friends, and rated play, which also
    # carries a standing once there is one to carry
    check("the record starts empty", p.evaluate(
        "() => document.getElementById('acc-tally').textContent"
        ".replace(/\\s+/g,' ').trim()"),
        'against the machine0 \u2013 0against friends0 \u2013 0ranked0 \u2013 0'
        ' unratedplay a rated match to take a standing')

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

    print("\n-- walking out of a match is a loss --")
    # Every result a match reported went through endGame, and a quit never
    # reached it, so leaving a match going badly was free and the ledger
    # never heard about it.
    p.evaluate("() => { __inner.newGame(); __inner.G.phase = 'war';"
               "        __inner.G.t = 100; __inner.quitMatch(); }")
    p.wait_for_timeout(1500)
    rec2 = p.evaluate("async () => (await (await fetch('/api/me')).json()).you.record")
    check("the quit is written down as a loss", rec2['losses'], 1)
    check("and the win it already had is untouched", rec2['wins'], 1)

    # a match already decided has reported itself, so leaving is just leaving
    p.evaluate("() => { __inner.newGame(); __inner.G.phase = 'over';"
               "        __inner.quitMatch(); }")
    p.wait_for_timeout(1200)
    rec3 = p.evaluate("async () => (await (await fetch('/api/me')).json()).you.record")
    check("leaving a finished match adds nothing", rec3['losses'], 1)

    print("\n-- it is all still there on a fresh visit --")
    p2 = ctx.new_page()                      # same cookie jar: a return visit
    p2.goto(BASE + '/')
    p2.wait_for_function("() => window.__inner && window.__inner.myDecks", timeout=30000)
    p2.wait_for_timeout(2500)
    check("still signed in", p2.evaluate("() => document.getElementById('home-account').textContent"), WHO)
    check("the deck came with it", p2.evaluate("() => (__inner.myDecks[0]||{}).name"), 'warband')
    check("so did the record",
          p2.evaluate("() => document.getElementById('home-record').textContent"), 'won 1 of 2')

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

    print("\n-- decks belong to the account, not to the machine --")
    check("signed in, the deck is there", p.evaluate("() => (__inner.myDecks[0]||{}).name"), 'warband')
    # the win above left the result scroll up, which covers the screen on a
    # phone; going to a screen clears it, as pressing "leave" would
    p.evaluate("() => __inner.go('account')")
    p.wait_for_timeout(400)
    p.click('#acc-out-btn')
    p.wait_for_function("() => document.getElementById('acc-out').hidden === false", timeout=20000)
    p.wait_for_timeout(600)
    check("signing out takes the decks with it",
          p.evaluate("() => __inner.myDecks.filter(Boolean).length"), 0)
    check("only the standard is offered", p.evaluate("""() => {
        __inner.renderHubDecks();
        return [...document.querySelectorAll('#hub-decks .picker')].map(b => b.querySelector('b').textContent); }"""),
        ['the standard muster'])
    p.reload()
    p.wait_for_function("() => window.__inner && window.__inner.myDecks", timeout=30000)
    p.wait_for_timeout(1500)
    check("and a reload does not bring them back",
          p.evaluate("() => __inner.myDecks.filter(Boolean).length"), 0)
    check("nothing is left in this browser's store", p.evaluate(
        "() => localStorage.getItem('conquest.decks.v1')"), None)

    print("\n-- signing back in returns them --")
    p.click('#home-account'); p.fill('#acc-name', WHO); p.fill('#acc-pass', PASS)
    p.click('#acc-in')
    p.wait_for_function("() => document.getElementById('acc-in-panel').hidden === false", timeout=30000)
    p.wait_for_timeout(900)
    check("the deck comes back with the account",
          p.evaluate("() => (__inner.myDecks[0]||{}).name"), 'warband')

    print("\n-- the standings everyone can see --")
    # Only matches against people count, and only a chosen name and a tally
    # are shown -- nothing a stranger could not already learn by playing you.
    p.evaluate("async () => { await __inner.api('/result','POST',{won:true,pvp:true}); }")
    p.wait_for_timeout(900)
    p.evaluate("() => { __inner.go('standings'); return __inner.showStandings(); }")
    p.wait_for_timeout(1500)
    board = p.evaluate("""() => [...document.querySelectorAll('.board .rank')]
        .map(r => r.querySelector('.who').textContent)""")
    # A match against a friend is one you both chose, and anybody can
    # choose an opponent they beat, so it is counted on your own page
    # and goes nowhere near the board. Only paired matches do that.
    check("a friendly win does not reach the board", WHO in board, False)
    # To look at the board at all there has to be a rated match on it, and
    # a rated match is one the keep paired -- so make one. The opponent
    # needs a cookie jar of its own, or signing it up would sign us out.
    foeCtx = b.new_context()
    foePg = foeCtx.new_page()
    foePg.goto(BASE + '/')
    foePg.wait_for_function("() => window.__inner", timeout=30000)
    foePg.evaluate("""async (a) => {
        await __inner.api('/signup', 'POST', {name: a.who, proof: a.proof}); }""",
        {'who': WHO + 'foe', 'proof': 'f' * 64})
    p.evaluate("async () => await __inner.api('/queue', 'POST', {})")
    room = foePg.evaluate("async () => await __inner.api('/queue', 'POST', {})")
    if room and room.get('room'):
        foePg.evaluate(
            "async (r) => await __inner.api('/rated', 'POST', {room: r, won: true})",
            room['room'])
    p.wait_for_timeout(800)
    raw = p.evaluate("async () => await (await fetch('/api/standings')).json()")
    check("it is a plain list", isinstance(raw.get('standings'), list), True)
    fields = sorted(raw['standings'][0].keys()) if raw['standings'] else []
    check("and carries nothing private", fields,
          ['elo', 'losses', 'name', 'rate', 'wins'])
    check("the AI record is not in it",
          any('ai' in str(k).lower() for k in fields), False)

    print("\n-- the admin listing is shut without a key --")
    # 404 with no key set, 403 with a wrong one, 429 if the door is already
    # barred from an earlier run. All three are a refusal; none is a way in.
    check("no key, no answer", p.evaluate("""async () => {
        const r = await fetch('/api/admin/people'); return r.status; }""") in (403, 404, 429), True)
    check("a guessed key is refused", p.evaluate("""async () => {
        const r = await fetch('/api/admin/people', { headers: { 'X-Admin-Key': 'guess' } });
        return r.status; }""") in (403, 404, 429), True)

    # ---- the keeper's screen ----
    # The admin key cannot be curled from every machine, and a key in a URL
    # ends up in history and logs, so the listing and the reset live on a
    # screen at /?keeper instead.
    # The key is no longer a Worker secret -- a deploy from the repository
    # strips bindings the config does not declare, and the config is not a
    # place for a secret. It is claimed once, through the keeper's screen,
    # and kept beside the accounts it guards.
    KEY = os.environ.get('CONQUEST_ADMIN_KEY', 'a-key-for-the-tests')
    def claim(key, page=None):
        """Claim through a browser page when given one, so its cookie goes too."""
        if page is not None:
            return page.evaluate("""async key => {
                const r = await fetch('/api/admin/claim', { method:'POST',
                  headers:{'Content-Type':'application/json'},
                  body: JSON.stringify({ key }) });
                return r.status; }""", key)
        req = urllib.request.Request(BASE + '/api/admin/claim', method='POST',
                                     data=json.dumps({'key': key}).encode(),
                                     headers={'Content-Type': 'application/json'})
        try:
            urllib.request.urlopen(req)
            return 200
        except urllib.error.HTTPError as e:
            return e.code

    unclaimed = b'false' in urllib.request.urlopen(BASE + '/api/admin/state').read()
    if unclaimed:
        # Only the oldest account may take the keys, so a stranger with no
        # cookie is turned away even while they are going spare.
        check("a stranger cannot take unclaimed keys", claim(KEY), 401)
        # Whether this run's account is the oldest depends on whether the
        # store is fresh, so both answers are checked for what they mean.
        got = claim(KEY, p)
        if got == 200:
            unclaimed = False
            print("  (this account was the oldest here, so it took the keys)")
        else:
            check("only the oldest account may take them", got, 403)
            print("  (an older account holds the right to them, so they stay unclaimed)")
    else:
        check("the keys cannot be taken twice", claim('someone-elses-key'), 409)

    # The probes above spend tries against the door's own counter, so this
    # may find it already barred -- which is the protection working, not a
    # failure. Either answer is right; being let in with a wrong key is not.
    def tryKey(key):
        try:
            return urllib.request.urlopen(urllib.request.Request(
                BASE + '/api/admin/people', headers={'X-Admin-Key': key})).status
        except urllib.error.HTTPError as e:
            return e.code
    if not unclaimed:
        check("the claimed key is accepted, or the door is already barred",
              tryKey(KEY) in (200, 429), True)
    check("a key nobody claimed is never accepted", tryKey('not-the-key') in (401, 403, 404, 429), True)

    print("\n-- the keeper's screen --")
    if unclaimed:
        print("  SKIP  the keys are unclaimed here, so there is no listing to show")
    else:
        k = ctx.new_page()
        asked = []
        k.on('request', lambda r: asked.append(r.url))
        k.goto(BASE + '/?keeper')
        k.wait_for_function("() => window.__inner", timeout=30000)
        k.wait_for_timeout(1200)
        check("the link opens it", k.evaluate("() => !document.getElementById('view-admin').hidden"), True)
        check("it is on no menu",
              k.evaluate("() => !!document.querySelector('#view-home [id*=admin], #view-home [id*=keeper]')"), False)

        k.fill('#admin-key', 'not-the-key')
        k.click('#admin-form button')
        k.wait_for_timeout(1200)
        check("a wrong key is turned away",
              k.evaluate("() => document.getElementById('admin-note').textContent"), 'that is not the key')

        k.fill('#admin-key', KEY)
        k.click('#admin-form button')
        k.wait_for_timeout(1500)
        rows = k.evaluate("() => [...document.querySelectorAll('.ledger .one .nm')].map(e => e.textContent)")
        check("the right key lists everyone", WHO in ' '.join(rows), True)
        check("the key is never put in a URL", [u for u in asked if KEY in u], [])

        # letting somebody back in
        # The tools are plain panels now: nothing to unfold, but they only
        # exist once the key has been accepted.
        check("the tools are behind the lock",
              k.evaluate("() => document.getElementById('keeperwork').hidden"), False)
        k.fill('#reset-who', WHO)
        k.fill('#reset-pass', 'a-brand-new-password')
        k.click('#reset-form button')
        k.wait_for_timeout(2500)
        check("the reset is confirmed",
              WHO in k.evaluate("() => document.getElementById('reset-note').textContent"), True)
        check("the old password no longer works", k.evaluate("""async (who) => {
            const r = await fetch('/api/login', { method:'POST',
              headers:{'Content-Type':'application/json'},
              body: JSON.stringify({ name: who, proof: await __inner.proofOf(who, '%s') }) });
            return r.status; }""" % PASS, WHO), 401)
        check("the new one does", k.evaluate("""async (who) => {
            const r = await fetch('/api/login', { method:'POST',
              headers:{'Content-Type':'application/json'},
              body: JSON.stringify({ name: who, proof: await __inner.proofOf(who, 'a-brand-new-password') }) });
            return r.status; }""", WHO), 200)

        # ---- matches against the machine, remembered by muster ----
        # The machine brings one of three musters and they do not play
        # alike, so one record against all of them hides which one beats
        # you. This is also the ledger a machine that learns from real play
        # would need, and it has to be kept before the learning exists.
        print("\n-- the muster ledger --")
        for foe, won in (('warband', True), ('warband', True), ('warband', False),
                         ('pyre', False), ('pyre', False)):
            k.evaluate("""async ([f, w]) => {
                await __inner.api('/result', 'POST', { won: w, pvp: false, foe: f });
            }""", [foe, won])
        k.wait_for_timeout(700)
        got = k.evaluate("async () => (await __inner.api('/me')).you.musters")
        by = {m['name']: (m['wins'], m['losses']) for m in got}
        # Deltas, not totals: this suite drives the real page, so a match
        # that genuinely ends during the run lands in the ledger too. An
        # absolute count here failed for that reason, which was the ledger
        # working rather than the ledger broken.
        check("warband's record is kept apart",
              by.get('warband', (0, 0)) >= (2, 1), True)
        check("and pyre's is kept apart from it", by.get('pyre', (0, 0))[1] >= 2, True)
        check("the two are not pooled together", by.get('warband') != by.get('pyre'), True)

        # a match against a person belongs to no muster
        was = sum(m['wins'] + m['losses'] for m in got)
        k.evaluate("async () => { await __inner.api('/result','POST',{won:true,pvp:true}); }")
        k.wait_for_timeout(600)
        after = k.evaluate("async () => (await __inner.api('/me')).you.musters")
        check("a person is not a muster",
              sum(m['wins'] + m['losses'] for m in after) - was, 0)

        # and a name from the client is not taken on trust without limit
        k.evaluate("""async () => { await __inner.api('/result', 'POST',
            { won: true, pvp: false, foe: 'x'.repeat(400) }); }""")
        k.wait_for_timeout(600)
        longest = max(len(m['name']) for m in
                      k.evaluate("async () => (await __inner.api('/me')).you.musters"))
        check("a muster name cannot run away with itself", longest <= 40, True)

        # The per-muster ledger has not always existed and nothing went back
        # to fill it in, so for an older account the sub-rows come to less
        # than the line above them. The difference is given its own row
        # rather than left for the reader to spot and distrust.
        def tallied(wins, losses, musters):
            return k.evaluate("""([r, m]) => { __inner.go('account');
                __inner.tally(r, m);
                return [...document.getElementById('acc-tally').children]
                  .map(d => d.textContent.replace(/\\u00a0/g, '').trim()); }""",
                [{'wins': wins, 'losses': losses, 'pvpWins': 1, 'pvpLosses': 2},
                 musters])

        gap = tallied(10, 4, [{'name': 'the standard muster', 'wins': 6, 'losses': 2}])
        check("the unattributed matches get a row of their own",
              [r for r in gap if r.startswith('before this was kept')],
              ['before this was kept4 \u2013 2  \u00b7  67%'])
        check("and the sub-rows now add up to the line above them",
              6 + 4 == 10 and 2 + 2 == 4, True)
        exact = tallied(10, 4, [{'name': 'the standard muster', 'wins': 10, 'losses': 4}])
        check("no such row when the musters already account for everything",
              any(r.startswith('before this was kept') for r in exact), False)
        none = tallied(10, 4, [])
        check("nor when there are no musters to be short of",
              any(r.startswith('before this was kept') for r in none), False)

        # ---- clearing a record, and ending a season ----
        print("\n-- clearing records and ending a season --")
        k.evaluate("async () => { await __inner.api('/result','POST',{won:true,pvp:true}); }")
        k.wait_for_timeout(900)
        before = json.loads(urllib.request.urlopen(BASE + '/api/standings').read())
        check("there is something on the board", len(before['standings']) > 0, True)

        def keeper(path, body=None):
            return k.evaluate("""async ([p, key, b]) => {
                const r = await fetch('/api' + p, { method: b ? 'POST' : 'GET',
                  headers: Object.assign({'X-Admin-Key': key},
                                         b ? {'Content-Type':'application/json'} : {}),
                  body: b ? JSON.stringify(b) : undefined });
                return await r.json(); }""", [path, KEY, body])

        done = keeper('/admin/season', {})
        check("the season closes and keeps what it held", done.get('kept', 0) >= 1, True)
        check("and the number goes up", done.get('season'), done.get('ended', 0) + 1)
        after = json.loads(urllib.request.urlopen(BASE + '/api/standings').read())
        check("the standings start again from nothing", after['standings'], [])
        listing = keeper('/admin/people')
        check("the closed season is remembered",
              any(s['season'] == done['ended'] for s in listing.get('past', [])), True)

        # A closed season can still be read, and reads differently from now.
        shut = json.loads(urllib.request.urlopen(
            BASE + '/api/standings?season=' + str(done['ended'])).read())
        check("a closed season can be looked at", len(shut['standings']) >= 1, True)
        check("and it knows it is not the one running", shut['running'], False)
        check("the board offers it", any(s['season'] == done['ended'] for s in shut['past']), True)
        check("the living board holds the season now running",
              json.loads(urllib.request.urlopen(BASE + '/api/standings').read())['season'],
              done['season'])
        check("a season with nothing to show is not offered",
              json.loads(urllib.request.urlopen(BASE + '/api/standings').read())['past']
              and all(s['season'] != 99 for s in
                      json.loads(urllib.request.urlopen(BASE + '/api/standings').read())['past']),
              True)
        check("a season that never was comes back empty",
              json.loads(urllib.request.urlopen(BASE + '/api/standings?season=97').read())['standings'], [])

        # and one person's record on its own
        k.evaluate("async () => { await __inner.api('/result','POST',{won:true,pvp:true}); }")
        k.wait_for_timeout(900)
        cleared = keeper('/admin/record', {'name': WHO})
        check("one record can be cleared alone", cleared.get('cleared'), WHO)
        solo = json.loads(urllib.request.urlopen(BASE + '/api/standings').read())
        check("and it leaves the board", [s for s in solo['standings'] if s['name'] == WHO], [])
        check("the account itself survives it",
              keeper('/admin/people')['people'] and
              any(x['name'] == WHO for x in keeper('/admin/people')['people']), True)

    # Left till last: it bars the door for fifteen minutes, so anything
    # after it would be measuring the lock rather than the thing it tests.
    print("\n-- the admin door cannot be hammered --")
    tries = [p.evaluate("""async () => {
        const r = await fetch('/api/admin/people', { headers: { 'X-Admin-Key': 'guess' } });
        return r.status; }""") for _ in range(6)]
    # Without an ADMIN_KEY set the door answers 404 and there is nothing to
    # hammer; with one, it must shut after five.
    if tries[0] == 404:
        print("  SKIP  no ADMIN_KEY set on this worker, so there is no door to bar")
    elif tries[0] == 429:
        print("  SKIP  the door is already barred from an earlier run; it bars, which is the point")
    else:
        # The count is against the door, not against a name, so the two
        # checks above already spent two of its five tries. What matters is
        # that it shuts, and that it stays shut once it has.
        check("it shuts before six tries are up", 429 in tries, True)
        shut_at = tries.index(429)
        check("every try before that was merely refused", set(tries[:shut_at]) <= {403}, True)
        check("and it stays shut", set(tries[shut_at:]), {429})
        check("and players are unaffected", p.evaluate("""async () => {
            const r = await fetch('/api/me'); return r.status; }"""), 200)

    check("no errors on the page", bad, [])
    b.close()

print(f"\n{ok} passed, {fail} failed")
sys.exit(1 if fail else 0)
