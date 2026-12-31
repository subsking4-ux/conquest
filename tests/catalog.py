# The card catalog in How to play.
#
# Its whole point is that it is built from the rules rather than written out,
# so it cannot quietly disagree with the game. This checks exactly that: every
# card in the deck order appears, each shows its own face, and each price
# matches what CARD says it costs at that moment.
import os, sys, threading, http.server, functools, socketserver
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
SITE = os.path.join(ROOT, 'public')
from playwright.sync_api import sync_playwright

class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a): pass
socketserver.TCPServer.allow_reuse_address = True
srv = socketserver.TCPServer(("127.0.0.1", 8989), functools.partial(Quiet, directory=SITE))
threading.Thread(target=srv.serve_forever, daemon=True).start()

ok = fail = 0
def check(n, got, want):
    global ok, fail
    good = got == want
    print(f"  {'PASS' if good else 'FAIL'}  {n}: {got}" + ("" if good else f"   expected {want}"))
    ok, fail = ok + good, fail + (not good)

with sync_playwright() as pw:
    b = pw.chromium.launch(args=['--use-gl=angle', '--use-angle=swiftshader',
                                 '--enable-unsafe-swiftshader'])
    p = b.new_context(viewport={'width': 390, 'height': 844}).new_page()
    bad = []
    p.on('pageerror', lambda e: bad.append(str(e)[:200]))
    p.goto('http://127.0.0.1:8989/')
    p.wait_for_function("() => window.__inner", timeout=30000)
    p.wait_for_timeout(1200)
    p.click('#home-info'); p.click('#info-gallery')
    p.wait_for_timeout(2500)

    seen = p.evaluate("""() => [...document.querySelectorAll('.entry')].map(e => ({
        name: e.querySelector('.nm').textContent,
        price: e.querySelector('.pr').textContent,
        // the numbers moved behind the hover, and the tap on a phone: the
        // page itself now carries only the written description
        nums: e.querySelector('.tip').textContent,
        // the front of the card only: the panel lives in the same column
        // now, so reading the whole column would read the back as well
        onPage: e.querySelector('.say').textContent,
        inked: (() => { try { return e.querySelector('canvas').getContext('2d')
            .getImageData(0,0,32,32).data.some(v => v > 8); } catch (x) { return false; } })()
    }))""")
    want = p.evaluate("""() => __inner.DECK_ORDER.map(c => {
        const k = __inner.CARD[c];
        // both purses are drawn marks now, not characters, so the text
        // beside them is the figures alone -- two of them for the one card
        // that is paid for out of both.
        const q = __inner.priceOf(k);
        return { name: k.name,
                 price: !q.gold && !q.gems ? 'free'
                      : q.gold && q.gems ? q.gold + ' ' + q.gems
                      : String(q.gold || q.gems) };
    })""")

    check("every card is listed", len(seen), len(want))
    check("in the deck's own order", [e['name'] for e in seen], [w['name'] for w in want])
    check("each price is the one the game charges",
          [e['price'].strip() for e in seen], [w['price'].strip() for w in want])
    check("every card shows its face", [e['name'] for e in seen if not e['inked']], [])
    check("every card says something about itself",
          [e['name'] for e in seen if len(e['nums']) < 4], [])
    check("and the page itself keeps the numbers out of the way",
          [e['name'] for e in seen if 'health' in e['onPage'] or '/min' in e['onPage']], [])

    # a couple of numbers that must come from the rules, not from prose
    nums = {e['name']: e['nums'] for e in seen}
    check("the tank's swing is the rule's", 'every 4 seconds' in nums['tank'], True)
    check("the knight's health is the rule's", '5 health' in nums['knight'], True)
    check("no errors drawing it", bad, [])

    # A laptop is not a tall phone. The menus were built at phone width and
    # kept it on a 1440px screen, which left the guide a narrow column with
    # its own scrollbar in the middle of an empty page.
    print("\n-- and on a laptop --")
    wide = b.new_context(viewport={'width': 1440, 'height': 860}).new_page()
    wide.goto('http://127.0.0.1:8989/')
    wide.wait_for_function("() => window.__inner", timeout=30000)
    wide.wait_for_timeout(1200)
    # Two rooms wear .guide now, and the first one in the document is the
    # manual, which is hidden while the gallery is open and measures zero.
    # Each claim is asked of the room it is about.
    wide.click('#home-guide')
    wide.wait_for_timeout(1200)
    manual = wide.evaluate("""() => {
        const g = document.querySelector('#view-guide .guide');
        const secs = [...document.querySelectorAll('#view-guide .guide section')]
            .map(s => Math.round(s.getBoundingClientRect().left));
        return { width: Math.round(g.getBoundingClientRect().width),
                 proseColumns: new Set(secs).size }; }""")
    check("the guide uses the width", manual['width'] >= 900, True)
    check("the prose is in two columns", manual['proseColumns'], 2)
    wide.click('#guide-back')
    wide.click('#home-info'); wide.click('#info-gallery')
    wide.wait_for_timeout(2500)
    look = wide.evaluate("""() => {
        const g = document.querySelector('#view-gallery .guide');
        const tops = [...document.querySelectorAll('#view-gallery .entry')]
            .map(e => Math.round(e.getBoundingClientRect().top));
        const rows = new Set(tops).size, n = tops.length;
        return { width: Math.round(g.getBoundingClientRect().width), rows, n,
                 scroll: g.scrollHeight }; }""")
    check("the gallery uses the width", look['width'] >= 900, True)
    check("the cards are two abreast", look['rows'] <= (look['n'] + 1) // 2, True)
    # The claim is that the wide layout packs the guide into far less scroll
    # than the narrow one, not that it fits inside some particular number of
    # pixels: a fixed ceiling fails the day a card is added, which says
    # nothing about the layout. Measured against the phone, it holds however
    # many cards there are.
    narrow = b.new_context(viewport={'width': 420, 'height': 860}).new_page()
    narrow.goto('http://127.0.0.1:8989/')
    narrow.wait_for_function("() => window.__inner", timeout=30000)
    narrow.wait_for_timeout(1200)
    narrow.click('#home-info'); narrow.click('#info-gallery')
    narrow.wait_for_timeout(2500)
    tall = narrow.evaluate(
        "() => document.querySelector('#view-gallery .guide').scrollHeight")
    check("so there is far less to scroll", look['scroll'] < tall * 0.62, True)
    print(f"   (wide {look['scroll']}px against the phone's {tall}px)")
    b.close()

print(f"\n{ok} passed, {fail} failed")
sys.exit(1 if fail else 0)
