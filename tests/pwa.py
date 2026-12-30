# The home-screen app: does it install, and does it really play offline?
#
# A service worker is the one piece of this site that outlives the tab. Get
# it wrong and a returning player gets a stale game, or a broken page that no
# refresh will shift, with no way for them to clear it. So this does not
# inspect the worker -- it installs it, pulls the network out, and reloads.
#
# 127.0.0.1 counts as a secure origin, so the worker runs here exactly as it
# does on the live site. The page's own registration is guarded to https so
# that the other suites never get a worker; this registers it by hand.
import os, sys, json, threading, http.server, functools, socketserver
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
SITE = os.path.join(ROOT, 'public')
from playwright.sync_api import sync_playwright

class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a): pass

H = functools.partial(Quiet, directory=SITE)
socketserver.TCPServer.allow_reuse_address = True
srv = socketserver.TCPServer(("127.0.0.1", 8993), H)
threading.Thread(target=srv.serve_forever, daemon=True).start()
URL = 'http://127.0.0.1:8993/?play=1'

ok = fail = 0
def check(n, got, want):
    global ok, fail
    good = got == want
    print(f"  {'PASS' if good else 'FAIL'}  {n}: {got}" + ("" if good else f"   expected {want}"))
    ok, fail = ok + good, fail + (not good)

print("-- the version cannot be forgotten, because nobody chooses it --")
sys.path.insert(0, os.path.join(ROOT, 'tools'))
import stamp_sw
have, want, stale = stamp_sw.stamp(write=False)
if stale:
    print(f"  FAIL  sw.js says {have} but its cached files hash to {want}")
    print( "        a cached file changed without the version following it.")
    print( "        run:  python3 tools/stamp_sw.py")
else:
    print(f"  PASS  the cache version matches the files it caches: {have}")
ok, fail = ok + (not stale), fail + stale

hdr = os.path.join(SITE, '_headers')
rule = os.path.exists(hdr) and 'no-cache' in open(hdr).read().split('/sw.js')[-1][:120]
check("the worker itself is never served from an HTTP cache", rule, True)
check("and the page asks the browser not to either",
      "updateViaCache: 'none'" in open(os.path.join(SITE, 'index.html')).read(), True)

with sync_playwright() as pw:
    b = pw.chromium.launch(args=['--use-gl=angle', '--use-angle=swiftshader',
                                 '--enable-unsafe-swiftshader'])
    ctx = b.new_context(viewport={'width': 390, 'height': 844}, has_touch=True, is_mobile=True)
    p = ctx.new_page()
    p.goto(URL)
    p.wait_for_function("() => window.__inner", timeout=30000)

    print("\n-- what the home screen reads --")
    man = p.evaluate("""async () => {
        const link = document.querySelector('link[rel=manifest]');
        const res = await fetch(link.href);
        return { ok: res.ok, body: await res.json() }; }""")
    check("the manifest is served", man['ok'], True)
    check("it launches without browser chrome", man['body']['display'], 'standalone')
    check("it asks for portrait", man['body']['orientation'], 'portrait')
    check("it carries a maskable icon",
          any(i.get('purpose') == 'maskable' for i in man['body']['icons']), True)
    check("iOS is given its own icon link",
          p.evaluate("() => !!document.querySelector('link[rel=apple-touch-icon]')"), True)
    check("every icon it names actually exists", p.evaluate("""async () => {
        const links = [...document.querySelectorAll('link[rel=apple-touch-icon]')].map(l => l.href);
        const man = await (await fetch('/manifest.webmanifest')).json();
        const all = links.concat(man.icons.map(i => i.src));
        const res = await Promise.all(all.map(u => fetch(u).then(r => r.ok).catch(() => false)));
        return res.every(Boolean); }"""), True)

    print("\n-- install it, then take the network away --")
    p.evaluate("() => navigator.serviceWorker.register('/sw.js')")
    p.wait_for_function("() => navigator.serviceWorker.controller", timeout=20000)
    check("the worker is in charge", p.evaluate("() => !!navigator.serviceWorker.controller"), True)
    # give the install a moment to finish filling the cache
    p.wait_for_timeout(2500)
    cached = p.evaluate("""async () => {
        const names = await caches.keys();
        const c = await caches.open(names[0]);
        return (await c.keys()).map(r => new URL(r.url).pathname).sort(); }""")
    print(f"        cached: {', '.join(cached)}")
    check("three.js was kept", '/vendor/three.min.js' in cached, True)
    # Counted off sw.js rather than written down here. It said 2, the start
    # page brought four more faces, and a number in a test that has to be
    # edited every time a file is added is a number that will be wrong.
    want = len([l for l in open(os.path.join(SITE, 'sw.js')).read().split('\n')
                if '/vendor/fonts/' in l and not l.strip().startswith('//')])
    check("every font in sw.js was kept",
          sum(1 for u in cached if u.startswith('/vendor/fonts/')), want)

    ctx.set_offline(True)
    p.reload()
    p.wait_for_function("() => window.__inner && document.querySelectorAll('.card').length > 0",
                        timeout=30000)
    p.wait_for_timeout(2500)
    off = p.evaluate("""() => ({
        cards: document.querySelectorAll('.card').length,
        three: typeof THREE,
        stillLoading: document.body.innerText.includes('loading field'),
        gold: __inner.G.you.gold }) """)
    print("\n-- with no network at all --")
    check("the game still boots", off['cards'], 5)
    check("three.js came from the cache", off['three'], 'object')
    check("the field actually built", off['stillLoading'], False)
    check("a match is running", off['gold'] >= 0, True)

    print("\n-- neither the room nor the account is ever answered from a cache --")
    check("a live room is left to the network", p.evaluate("""async () => {
        try { const r = await fetch('/room/anything'); return r.status; }
        catch (e) { return 'refused'; } }"""), 'refused')
    # /api/me is a GET. Cached, it would answer with whoever was signed in
    # last, including after they signed out.
    check("the account is left to the network too", p.evaluate("""async () => {
        try { const r = await fetch('/api/me'); return r.status; }
        catch (e) { return 'refused'; } }"""), 'refused')

    ctx.set_offline(False)
    b.close()

print(f"\n{ok} passed, {fail} failed")
sys.exit(1 if fail else 0)
