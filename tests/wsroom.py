# The real transport, end to end.
#
# Every other PvP suite installs a stand-in for the room and hands messages
# between the two pages itself, which proves the game's logic but never the
# socket. This one serves the page and relays a room from one process -- the
# same split the Worker makes -- and lets two real browsers find each other
# over a real WebSocket, with no clock of ours and no help in the middle.
import os, sys, asyncio, threading, json, time
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
SITE = os.path.join(ROOT, 'public')
from aiohttp import web, WSMsgType
from playwright.sync_api import sync_playwright

PORT = 8997
ok = fail = 0
def check(n, got, want):
    global ok, fail
    good = got == want
    print(f"  {'PASS' if good else 'FAIL'}  {n}: {got}" + ("" if good else f"   expected {want}"))
    ok, fail = ok + good, fail + (not good)

# ---- the server: files, plus one relay per room code (this is src/worker.js) ----
ROOMS = {}

async def room(request):
    code = request.match_info['code']
    ws = web.WebSocketResponse()
    await ws.prepare(request)
    here = ROOMS.setdefault(code, set())
    here.add(ws)
    try:
        async for msg in ws:
            if msg.type is not WSMsgType.TEXT: continue
            for other in list(here):
                if other is not ws and not other.closed:
                    await other.send_str(msg.data)
    finally:
        here.discard(ws)
        if not here: ROOMS.pop(code, None)
    return ws

def serve():
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    app = web.Application()
    app.router.add_get('/room/{code}', room)
    app.router.add_get('/', lambda r: web.FileResponse(os.path.join(SITE, 'index.html')))
    app.router.add_static('/', SITE)
    runner = web.AppRunner(app)
    loop.run_until_complete(runner.setup())
    loop.run_until_complete(web.TCPSite(runner, '127.0.0.1', PORT).start())
    loop.run_forever()

threading.Thread(target=serve, daemon=True).start()
time.sleep(1.5)

URL = f'http://127.0.0.1:{PORT}/?play=1'
CODE = 'wstest'

def settle(pages, seconds=3.0, step=0.25):
    """Let real time pass on both pages -- the sockets run on their own clock."""
    for _ in range(int(seconds / step)):
        for p in pages: p.wait_for_timeout(int(step * 1000))

with sync_playwright() as pw:
    # Both pages must keep animating. Chrome throttles a page it thinks is in
    # the background, which stops its frame loop -- and the heartbeat rides on
    # the frame loop, so the other side would rightly decide its partner had
    # walked away. That is the harness, not the game.
    b = pw.chromium.launch(args=['--use-gl=angle', '--use-angle=swiftshader',
                                 '--enable-unsafe-swiftshader',
                                 '--disable-background-timer-throttling',
                                 '--disable-backgrounding-occluded-windows',
                                 '--disable-renderer-backgrounding'])
    host, guest = b.new_page(), b.new_page()
    for p in (host, guest):
        p.goto(URL)
        p.wait_for_function("() => window.__inner && window.__inner.NET", timeout=30000)

    # nothing of the platform is left to lean on
    check("no claude global on the page", host.evaluate("() => typeof window.claude"), "undefined")

    host.evaluate(f"() => window.__inner.NET.open('{CODE}', true)")
    settle([host, guest], 1.5)
    guest.evaluate(f"() => window.__inner.NET.open('{CODE}', false)")
    settle([host, guest], 4.0)

    check("host took the host chair", host.evaluate("() => __inner.NET.role"), "host")
    check("guest took the guest chair", guest.evaluate("() => __inner.NET.role"), "guest")
    check("each got a room to itself", host.evaluate("() => __inner.NET.shared"), False)
    check("host heard the guest arrive", host.evaluate("() => !!__inner.NET.partner"), True)
    check("guest heard the host", guest.evaluate("() => !!__inner.NET.partner"), True)
    check("host learned the guest's deck", host.evaluate("() => !!__inner.NET.theirDeck"), True)
    check("guest learned the host's deck", guest.evaluate("() => !!__inner.NET.theirDeck"), True)
    check("the count-in fired for the host", host.evaluate("() => __inner.G.cd > 0 || __inner.G.t > 0"), True)
    # Both frame loops must actually be running, or the heartbeat test below
    # would be measuring Chrome's throttling instead of the game.
    t0h, t0g = (p.evaluate("() => __inner.G.t") for p in (host, guest))
    settle([host, guest], 2.0)
    check("the host's clock is running", host.evaluate("() => __inner.G.t") > t0h, True)
    check("the guest's clock is running", guest.evaluate("() => __inner.G.t") > t0g, True)
    check("the host still hears the guest", host.evaluate("() => !__inner.NET.quiet()"), True)
    check("the guest still hears the host", guest.evaluate("() => !__inner.NET.quiet()"), True)
    check("the match is not held", host.evaluate("() => __inner.G.hold"), False)

    # a word spoken by one is heard by the other, and by nobody else
    eaves = b.new_page()
    eaves.goto(URL)
    eaves.wait_for_function("() => window.__inner && window.__inner.NET", timeout=30000)
    eaves.evaluate("() => { window.__overheard = 0; __inner.NET.on('probe', () => window.__overheard++); }")
    eaves.evaluate("() => __inner.NET.open('someoneelse', true)")
    guest.evaluate("() => { window.__got = 0; __inner.NET.on('probe', () => window.__got++); }")
    host.evaluate("() => { window.__got = 0; __inner.NET.on('probe', () => window.__got++); }")
    settle([host, guest, eaves], 2.0)

    host.evaluate("() => __inner.NET.send('probe', { n: 1 })")
    settle([host, guest, eaves], 2.5)
    check("the guest heard it", guest.evaluate("() => window.__got"), 1)
    check("it did not come back to the sender", host.evaluate("() => window.__got"), 0)
    check("the other room heard nothing", eaves.evaluate("() => window.__overheard"), 0)

    # and the socket survives being spoken through repeatedly
    for i in range(5):
        host.evaluate("() => __inner.NET.send('probe', { n: 2 })")
    settle([host, guest], 2.5)
    check("five more all arrived", guest.evaluate("() => window.__got"), 6)

    # leaving really leaves
    guest.evaluate("() => __inner.NET.close()")
    settle([host, guest], 1.5)
    host.evaluate("() => __inner.NET.send('probe', { n: 3 })")
    settle([host, guest], 2.0)
    check("a player who left hears no more", guest.evaluate("() => window.__got"), 6)

    # ---- a guest's deck does not outlive the visit ----
    # Decks belong to an account now. Built while signed out they work for
    # this tab and are gone on reload, and nothing of them is left behind in
    # the browser. (What happens WITH an account is in tests/accounts.py,
    # which needs a real Worker; this suite serves no /api.)
    keep = b.new_page()
    keep.goto(URL)
    keep.wait_for_function("() => window.__inner && window.__inner.saveDeck", timeout=30000)
    keep.evaluate("""() => __inner.saveDeck(0, 'warband',
        Object.assign({}, __inner.STANDARD, { knight: 12, farmer: 6 }))""")
    settle([keep], 1.0)
    check("a guest is told it will not be kept",
          keep.evaluate("async () => await __inner.saveDeck(1, 'pyre', __inner.STANDARD)"),
          'kept for this visit only \u2014 sign in to keep a deck')
    check("but it works for this visit", keep.evaluate("() => (__inner.myDecks[0]||{}).name"), 'warband')
    keep.reload()
    keep.wait_for_function("() => window.__inner && window.__inner.myDecks", timeout=30000)
    settle([keep], 1.2)
    check("and is gone on reload", keep.evaluate("() => __inner.myDecks.filter(Boolean).length"), 0)
    check("with nothing left in the browser",
          keep.evaluate("() => localStorage.getItem('conquest.decks.v1')"), None)
    check("so only the standard is on offer", keep.evaluate("""() => {
        __inner.renderHubDecks();
        return [...document.querySelectorAll('#hub-decks .picker')].map(b => b.querySelector('b').textContent); }"""),
        ['the standard muster'])

    b.close()

print(f"\n{ok} passed, {fail} failed")
sys.exit(1 if fail else 0)
