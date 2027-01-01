import os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
SITE = os.path.join(ROOT, 'public')
import threading, http.server, functools, socketserver, math, itertools
from playwright.sync_api import sync_playwright
H = functools.partial(http.server.SimpleHTTPRequestHandler, directory=SITE)
socketserver.TCPServer.allow_reuse_address = True
srv = socketserver.TCPServer(("127.0.0.1", 9013), H)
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
def closest(us):
    if len(us) < 2: return 99.0
    return round(min(math.hypot(a["x"]-b["x"], a["z"]-b["z"]) for a,b in itertools.combinations(us,2)),3)
with sync_playwright() as pw:
    br=pw.chromium.launch(args=["--use-gl=angle","--use-angle=swiftshader","--enable-unsafe-swiftshader"])
    errs=[]
    host=br.new_page(viewport={"width":900,"height":600}); host.add_init_script(BOOT)
    guest=br.new_page(viewport={"width":900,"height":600}); guest.add_init_script(BOOT)
    for pg,t in ((host,'host'),(guest,'guest')):
        pg.on("pageerror", lambda e,t=t: errs.append(f"{t}: {str(e)[:150]}"))
        pg.goto("http://127.0.0.1:9013/index.html?seed=64&play=1")
        pg.wait_for_function("() => window.__game && window.__inner", timeout=60000)
    guest.evaluate("([n,c]) => __inner.useDeck(n,c)", ["wall", {"tank":55,"farmer":5}])
    for pg,bt in ((host,'lob-host'),(guest,'lob-join')):
        pg.evaluate("() => __inner.showLobby(true)"); pg.fill("#lob-code","ash"); pg.click("#"+bt); pg.wait_for_timeout(350)
    tick(host,guest,14)
    host.evaluate("""() => { const G=__game(); G.phase='war';
        G.you.castle=99999; G.ai.castle=99999; G.you.wheat=9999; G.ai.wheat=9999;
        G.ai.gold=400; G.you.gold=400; G.knights.length=0; }""")
    guest.evaluate("() => { __game().you.gold=400; }")
    tick(host,guest,4)

    print("\n-- the three-per-square cap holds against a GUEST, not just locally --")
    print("        guest hand:", guest.evaluate("() => __game().you.hand"))
    for i in range(10):
        played = guest.evaluate("""() => { const G=__game(), I=window.__inner;
            if (!G.you.hand.includes('tank')) return false;
            I.queuePlay('you','tank', G.slots.find(s=>s.side==='you'&&s.lane===1));
            return true; }""")
        tick(host,guest,12)          # let the host answer and the hand refill
        n = host.evaluate("() => __game().knights.filter(k=>k.isTank).length")
        print(f"        round {i+1}: guest tried={played}  host now holds {n} tank(s)"
              f"  guest hand={guest.evaluate('() => __game().you.hand')}")
    r = host.evaluate("""() => { const G=__game();
        return { tanks:G.knights.filter(k=>k.isTank).length,
                 lane1:G.knights.filter(k=>k.isTank&&k.lane===1).length }; }""")
    check("host let exactly three through", r["lane1"], 3)
    check("  and no more exist anywhere", r["tanks"], 3)

    print("\n-- the watcher stands them in three separate places --")
    pos = guest.evaluate("""() => __game().knights.filter(k=>k.isTank)
        .map(k=>({x:+k.x.toFixed(2), z:+k.z.toFixed(2), st:k.station}))""")
    print("        guest sees:", pos)
    check("watcher sees three tanks", len(pos), 3)
    check("  three distinct stations", len(set(p["st"] for p in pos)), 3)
    check("  none stacked", closest(pos) > 0.9, True)

    print("\n-- the mirror is now exact, not approximate --")
    flip = host.evaluate("""() => { const I=window.__inner; const out=[];
        for (let z=-14; z<=14; z+=0.5) {
          const r = I.flipZ(I.flipZ(z));
          out.push(Math.abs(r - z));
        }
        return { worstRoundTrip:+Math.max(...out).toFixed(4),
                 youToFoe:+Math.abs(I.flipZ(I.YOU_Z) - I.FOE_Z).toFixed(4),
                 gateToGate:+Math.abs(I.flipZ(I.YOU_HIT_Z) - I.FOE_HIT_Z).toFixed(4) }; }""")
    check("flip of a flip returns the same spot", flip["worstRoundTrip"] < 0.0001, True)
    check("your slot line maps onto theirs", flip["youToFoe"], 0)
    check("your gate maps onto theirs", flip["gateToGate"], 0)
    print("\n  page errors:", errs[:3] if errs else "none")
    br.close()
srv.shutdown()
print(f"\n  {ok} passed, {fail} failed")
