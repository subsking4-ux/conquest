import os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
SITE = os.path.join(ROOT, 'public')
import threading, http.server, functools, socketserver
from playwright.sync_api import sync_playwright
H = functools.partial(http.server.SimpleHTTPRequestHandler, directory=SITE)
socketserver.TCPServer.allow_reuse_address = True
srv = socketserver.TCPServer(("127.0.0.1", 9011), H)
threading.Thread(target=srv.serve_forever, daemon=True).start()
BOOT = open(os.path.join(HERE, r'pvp.py')).read().split('BOOT = """')[1].split('"""')[0]
def flush(a,b):
    ms=a.evaluate("() => { const o=window.__out; window.__out=[]; return o; }")
    if ms: b.evaluate("(ms) => ms.forEach(m => window.__deliver(m))", ms)
def tick(h,g,n=4):
    for _ in range(n):
        h.evaluate("() => __pump(3)"); flush(h,g); flush(g,h); g.evaluate("() => __pump(3)")
ok=fail=0
def check(n,g,w):
    global ok,fail
    good=g==w
    print(f"  {'PASS' if good else 'FAIL'}  {n}: {g}"+("" if good else f"   expected {w}")); ok,fail=ok+good,fail+(not good)
with sync_playwright() as pw:
    br=pw.chromium.launch(args=["--use-gl=angle","--use-angle=swiftshader","--enable-unsafe-swiftshader"])
    errs=[]
    host=br.new_page(viewport={"width":900,"height":600}); host.add_init_script(BOOT)
    guest=br.new_page(viewport={"width":900,"height":600}); guest.add_init_script(BOOT)
    for pg,t in ((host,'host'),(guest,'guest')):
        pg.on("pageerror", lambda e,t=t: errs.append(f"{t}: {str(e)[:150]}"))
        pg.goto("http://127.0.0.1:9011/index.html?seed=52&play=1")
        pg.wait_for_function("() => window.__game && window.__inner", timeout=60000)
    # both sides need Tactics genuinely in hand: the host validates every play
    guest.evaluate("([n,c]) => __inner.useDeck(n,c)", ["schemers", {"tactics":30,"farmer":30}])
    host.evaluate("([n,c]) => __inner.useDeck(n,c)",  ["schemers", {"tactics":30,"farmer":30}])
    for pg,bt in ((host,'lob-host'),(guest,'lob-join')):
        pg.evaluate("() => __inner.showLobby(true)"); pg.fill("#lob-code","elm"); pg.click("#"+bt); pg.wait_for_timeout(350)
    tick(host,guest,14)
    host.evaluate("""() => { const G=__game(), I=window.__inner;
        G.phase='war'; G.you.castle=99999; G.ai.castle=99999;
        G.you.wheat=9999; G.ai.wheat=9999; G.knights.length=0;
        G.you.gems=99; G.ai.gems=99; G.you.gold=99; G.ai.gold=99;
        for (let i=0;i<3;i++) I.launchKnight('foe',0,false,false);   // the guest's army
        for (let i=0;i<2;i++) I.launchKnight('you',1,false,false); }""")
    tick(host,guest,6)
    guest.evaluate("() => { const G=__game(); G.you.gems=99; G.you.gold=99; }")
    print("  guest hand:", guest.evaluate("() => __game().you.hand"))
    print("  cast would be allowed on host:", host.evaluate("""() => { const G=__game(), I=window.__inner;
        return I.canPlay('you','tactics', G.slots.find(s=>s.side==='you'&&s.lane===0)) || 'allowed'; }"""))
    seen = guest.evaluate("() => __game().knights.map(k=>({side:k.side,lane:k.lane}))")
    print("  guest sees:", seen)

    print("\n-- the guest moves its own men, lane 0 -> lane 2 --")
    ids = guest.evaluate("() => __game().knights.filter(k=>k.side==='you'&&k.lane===0).map(k=>k.id)")
    check("guest has three of its own in lane 0", len(ids), 3)
    guest.evaluate("""() => { const G=__game(), I=window.__inner;
        const men = G.knights.filter(k=>k.side==='you'&&k.lane===0);
        I.queuePlay('you','tactics', G.slots.find(s=>s.side==='you'&&s.lane===2), null, {men}); }""")
    for _ in range(50): tick(host,guest,1)
    hostLanes = host.evaluate("""() => { const G=__game();
        return { foe:G.knights.filter(k=>k.side==='foe'&&!k.dead).map(k=>k.lane).sort(),
                 you:G.knights.filter(k=>k.side==='you'&&!k.dead).map(k=>k.lane).sort() }; }""")
    guestLanes = guest.evaluate("""() => { const G=__game();
        return { you:G.knights.filter(k=>k.side==='you'&&!k.dead).map(k=>k.lane).sort() }; }""")
    print("        host sees", hostLanes, " guest sees", guestLanes)
    check("host moved the guest's three to lane 2", hostLanes["foe"], [2,2,2])
    check("  and left its own alone", hostLanes["you"], [1,1])
    check("guest sees its own three in lane 2", guestLanes["you"], [2,2,2])

    print("\n-- a guest cannot move the HOST's men --")
    theirs = guest.evaluate("() => __game().knights.filter(k=>k.side==='foe').map(k=>k.id)")
    before = host.evaluate("() => __game().knights.filter(k=>k.side==='you'&&!k.dead).map(k=>k.lane).sort()")
    guest.evaluate("""(ids) => { const G=__game(), I=window.__inner;
        const men = G.knights.filter(k=>ids.includes(k.id));
        I.queuePlay('you','tactics', G.slots.find(s=>s.side==='you'&&s.lane===1), null, {men}); }""", theirs)
    for _ in range(40): tick(host,guest,1)
    after = host.evaluate("() => __game().knights.filter(k=>k.side==='you'&&!k.dead).map(k=>k.lane).sort()")
    check("the host's own men did not budge", after, before)

    print("\n-- the host casts, and the guest watches it happen --")
    # The host needs Tactics in hand, and drawing it was left to the shuffle.
    # That held until a deck stopped being fifty cards and started being
    # sixty: the same seed dealt the host five farmers and the cast never
    # happened, so the test failed for the deal rather than for anything it
    # is about. Put the card in its hand and measure the thing itself.
    host.evaluate("() => { __game().you.hand[0] = 'tactics'; }")
    print("  host hand:", host.evaluate("() => __game().you.hand"))
    host.evaluate("""() => { const G=__game(), I=window.__inner;
        const men = G.knights.filter(k=>k.side==='you'&&!k.dead);
        I.queuePlay('you','tactics', G.slots.find(s=>s.side==='you'&&s.lane===0), null, {men}); }""")
    for _ in range(50): tick(host,guest,1)
    h2 = host.evaluate("() => __game().knights.filter(k=>k.side==='you'&&!k.dead).map(k=>k.lane).sort()")
    g2 = guest.evaluate("() => __game().knights.filter(k=>k.side==='foe'&&!k.dead).map(k=>k.lane).sort()")
    check("host's men moved to lane 0", h2, [0,0])
    check("guest sees them in lane 0", g2, [0,0])
    print("\n  page errors:", errs[:3] if errs else "none")
    br.close()
srv.shutdown()
print(f"\n  {ok} passed, {fail} failed")
