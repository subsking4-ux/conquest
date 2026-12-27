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
    p.click('#home-guide')
    p.wait_for_timeout(2500)

    seen = p.evaluate("""() => [...document.querySelectorAll('.entry')].map(e => ({
        name: e.querySelector('.nm').textContent,
        price: e.querySelector('.pr').textContent,
        nums: e.querySelector('.nums').textContent,
        inked: (() => { try { return e.querySelector('canvas').getContext('2d')
            .getImageData(0,0,32,32).data.some(v => v > 8); } catch (x) { return false; } })()
    }))""")
    want = p.evaluate("""() => __inner.DECK_ORDER.map(c => {
        const k = __inner.CARD[c];
        return { name: k.name,
                 price: k.cost === 0 ? 'free'
                   : k.cost + ' ' + (k.pay === 'gem' ? (k.cost === 1 ? 'gem' : 'gems') : 'gold') };
    })""")

    check("every card is listed", len(seen), len(want))
    check("in the deck's own order", [e['name'] for e in seen], [w['name'] for w in want])
    check("each price is the one the game charges",
          [e['price'] for e in seen], [w['price'] for w in want])
    check("every card shows its face", [e['name'] for e in seen if not e['inked']], [])
    check("every card says something about itself",
          [e['name'] for e in seen if len(e['nums']) < 4], [])

    # a couple of numbers that must come from the rules, not from prose
    nums = {e['name']: e['nums'] for e in seen}
    check("the tank's swing is the rule's", 'every 4s' in nums['tank'], True)
    check("the knight's health is the rule's", '5 health' in nums['knight'], True)
    check("no errors drawing it", bad, [])
    b.close()

print(f"\n{ok} passed, {fail} failed")
sys.exit(1 if fail else 0)
