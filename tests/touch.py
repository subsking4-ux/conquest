# Can the game be played with a thumb?
#
# Two things made it unplayable on a phone, and neither showed up in any
# logic suite: the cards did not claim the touch gesture, so Safari read the
# start of every drag as a page scroll and cancelled it; and the hand wrapped
# to one card per row, five rows deep, pushing itself off the bottom of the
# screen. Both are layout, so both are measured here.
#
# What this canNOT prove is the gesture itself. Whether a browser hands a drag
# to the page or keeps it for scrolling is decided by the browser, and
# headless Chromium does not arbitrate it the way iOS Safari does. What is
# checked is that the rule reaches the element, which is the mechanism.
import os, sys, threading, http.server, functools, socketserver
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
SITE = os.path.join(ROOT, 'public')
from playwright.sync_api import sync_playwright

H = functools.partial(http.server.SimpleHTTPRequestHandler, directory=SITE)
socketserver.TCPServer.allow_reuse_address = True
srv = socketserver.TCPServer(("127.0.0.1", 8996), H)
threading.Thread(target=srv.serve_forever, daemon=True).start()

ok = fail = 0
def check(n, got, want):
    global ok, fail
    good = got == want
    print(f"  {'PASS' if good else 'FAIL'}  {n}: {got}" + ("" if good else f"   expected {want}"))
    ok, fail = ok + good, fail + (not good)

LOOK = """() => {
    const cards = [...document.querySelectorAll('.card')];
    const last  = cards[cards.length - 1].getBoundingClientRect();
    const stage = document.querySelector('.stage').getBoundingClientRect();
    const s = getComputedStyle(cards[0]);
    const deck = document.querySelector('.deckpile').getBoundingClientRect();
    return { n: cards.length,
             deckInRow: Math.abs(deck.top - cards[0].getBoundingClientRect().top) < 8,
             fov: +window.__inner.camera.fov.toFixed(1),
             blankBelow: Math.round(innerHeight - document.querySelector('.tray')
                            .getBoundingClientRect().bottom),
             rows: new Set(cards.map(c => Math.round(c.getBoundingClientRect().top))).size,
             handOnScreen: last.bottom <= innerHeight + 1 && last.right <= innerWidth + 1,
             touch: s.touchAction, select: s.webkitUserSelect || s.userSelect,
             boardW: Math.round(stage.width), boardH: Math.round(stage.height),
             boardArea: Math.round(stage.width * stage.height / (innerWidth * innerHeight) * 100) }; }"""

with sync_playwright() as pw:
    b = pw.chromium.launch(args=['--use-gl=angle', '--use-angle=swiftshader',
                                 '--enable-unsafe-swiftshader'])
    seen = {}
    for tag, w, h in (('portrait', 390, 844), ('landscape', 844, 390)):
        ctx = b.new_context(viewport={'width': w, 'height': h}, has_touch=True,
                            is_mobile=True, device_scale_factor=2)
        p = ctx.new_page()
        p.goto('http://127.0.0.1:8996/?play=1')
        p.wait_for_function("() => window.__inner && document.querySelectorAll('.card').length > 0",
                            timeout=30000)
        p.wait_for_timeout(2000)
        seen[tag] = p.evaluate(LOOK)
        ctx.close()

    print("\n-- the gesture belongs to the card, not the page --")
    check("a card claims the touch gesture", seen['portrait']['touch'], 'none')
    check("and is not text-selected under the finger", seen['portrait']['select'], 'none')

    for tag in ('portrait', 'landscape'):
        s = seen[tag]
        print(f"\n-- {tag}: board {s['boardW']}x{s['boardH']}, {s['boardArea']}% of the screen --")
        check(f"{tag}: the whole hand is dealt", s['n'], 5)
        # Portrait lays the hand in one row; sideways it stands in two short
        # columns beside the board, which is three rows of two.
        check(f"{tag}: the hand is not a column", s['rows'] <= (1 if tag == 'portrait' else 3), True)
        check(f"{tag}: every card is on screen", s['handOnScreen'], True)
        # Portrait is the one that gets looked after; sideways only has to work.
        check(f"{tag}: the board is worth looking at", s['boardArea'] >= (50 if tag == 'portrait' else 25), True)
        # Portrait only: sideways the deck deliberately sits under the
        # two-column grid that stands beside the board.
        if tag == 'portrait':
            check(f"{tag}: the deck sits in the row with the cards", s['deckInRow'], True)
        # The camera opens up rather than slicing a lane off the edge.
        check(f"{tag}: the camera did not crop past the lanes", s['fov'] >= 36, True)
    print("\n-- no dead space under the page --")
    check("portrait leaves little blank below", seen['portrait']['blankBelow'] < 90, True)

    b.close()

print(f"\n{ok} passed, {fail} failed")
sys.exit(1 if fail else 0)
