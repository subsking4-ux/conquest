import os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
SITE = os.path.join(ROOT, 'public')
import threading, http.server, functools, socketserver
from playwright.sync_api import sync_playwright
H = functools.partial(http.server.SimpleHTTPRequestHandler, directory=SITE)
socketserver.TCPServer.allow_reuse_address = True
srv = socketserver.TCPServer(("127.0.0.1", 8992), H)
threading.Thread(target=srv.serve_forever, daemon=True).start()
BOOT = open(os.path.join(HERE, r'pvp.py')).read().split('BOOT = """')[1].split('"""')[0]
ok=fail=0
def check(n,g,w,tol=.4):
    global ok,fail
    good=(abs(g-w)<tol) if isinstance(w,(int,float)) and isinstance(g,(int,float)) and not isinstance(w,bool) else g==w
    print(f"  {'PASS' if good else 'FAIL'}  {n}: {g}"+("" if good else f"   expected {w}")); ok,fail=ok+good,fail+(not good)
def flush(a,b):
    ms=a.evaluate("() => { const o=window.__out; window.__out=[]; return o; }")
    if ms: b.evaluate("(ms) => ms.forEach(m => window.__deliver(m))", ms)
def tick(h,g,n=4):
    for _ in range(n):
        h.evaluate("() => __pump(4)"); flush(h,g); flush(g,h); g.evaluate("() => __pump(4)")

with sync_playwright() as pw:
    br=pw.chromium.launch(args=["--use-gl=angle","--use-angle=swiftshader","--enable-unsafe-swiftshader"])
    errs=[]
    host=br.new_page(viewport={"width":900,"height":600}); host.add_init_script(BOOT)
    guest=br.new_page(viewport={"width":900,"height":600}); guest.add_init_script(BOOT)
    for pg,t in ((host,'host'),(guest,'guest')):
        pg.on("pageerror", lambda e,t=t: errs.append(f"{t}: {str(e)[:150]}"))
        pg.goto("http://127.0.0.1:8992/index.html?seed=77&play=1")
        pg.wait_for_function("() => window.__game && window.__inner", timeout=60000)
    # the guest must genuinely HOLD tanks: the host validates every play against
    # the hand it dealt, so a card the far deck never had is refused on arrival
    # A deck has to be a real one: the host validates every play against the
    # hand it believes the guest holds, so a tally that is not a legal deck
    # has its cards refused and the test measures the refusal. Sixty now.
    guest.evaluate("([n,c]) => __inner.useDeck(n,c)", ["wall of men", {"tank":48,"farmer":12}])
    for pg,bt in ((host,'lob-host'),(guest,'lob-join')):
        pg.evaluate("() => __inner.showLobby(true)"); pg.fill("#lob-code","yew"); pg.click("#"+bt); pg.wait_for_timeout(350)
    tick(host,guest,12)
    host.evaluate("() => { const G=__game(); G.phase='war'; G.you.gold=60; G.you.wheat=999; G.ai.wheat=999; }")
    guest.evaluate("() => { const G=__game(); G.you.gold=60; }")
    host.evaluate("() => { const G=__game(); G.ai.gold=60; }")

    print("\n-- the host's tank, seen from both chairs --")
    host.evaluate("""() => { const G=__game(), I=window.__inner; G.you.hand.push('tank');
        I.queuePlay('you','tank', G.slots.find(s=>s.side==='you'&&s.lane===1)); }""")
    tick(host,guest,10)
    h = host.evaluate("() => { const k=__game().knights.find(k=>k.isTank); return k&&{side:k.side,lane:k.lane,z:+k.z.toFixed(1),hp:k.hp,art:k.art}; }")
    g = guest.evaluate("() => { const k=__game().knights.find(k=>k.isTank); return k&&{side:k.side,lane:k.lane,z:+k.z.toFixed(1),hp:k.hp,art:k.art}; }")
    print(f"        host sees {h}\n        guest sees {g}")
    check("host: his own", h["side"], "you");   check("host: at his post", h["z"], 5.6)
    check("guest: shown as the far army", g["side"], "foe")
    check("guest: mirrored to the far line", g["z"], -5.6)
    check("guest: 9 HP survived the wire", g["hp"], 9)
    check("guest: drawn with the tank sprite", g["art"], "tank")

    print("\n-- the guest's own tank, played across the wire --")
    print("        guest's hand:", guest.evaluate("() => __game().you.hand"))
    guest.evaluate("""() => { const G=__game(), I=window.__inner;
        I.queuePlay('you','tank', G.slots.find(s=>s.side==='you'&&s.lane===0)); }""")
    tick(host,guest,12)
    hn = host.evaluate("() => __game().knights.filter(k=>k.isTank).map(k=>({side:k.side,lane:k.lane,z:+k.z.toFixed(1)}))")
    gn = guest.evaluate("() => __game().knights.filter(k=>k.isTank).map(k=>({side:k.side,lane:k.lane,z:+k.z.toFixed(1)}))")
    print(f"        host sees {hn}\n        guest sees {gn}")
    check("host now holds two tanks", len(hn), 2)
    check("guest's tank is the far army on the host", sorted(x["side"] for x in hn), ["foe","you"])
    check("guest still sees two", len(gn), 2)

    print("\n-- the guest's tank defends the GUEST's gate --")
    host.evaluate("""() => { const G=__game(), I=window.__inner;
        // the host's own knights, already at the far keep's wall in the guest's lane
        for (const z of [-8.8, -7.4]) { const k=I.launchKnight('you',0,false,false); k.z=z; } }""")
    # both sides must keep ticking: a silent guest makes the host hold the match,
    # which is the drop-handling working, not the tank standing idle
    host.evaluate("() => { window.__lo=99; window.__hi=-99; }")
    for _ in range(140):
        tick(host,guest,1)
        host.evaluate("""() => { const k=__game().knights.find(k=>k.isTank&&k.side==='foe');
            if (k) { window.__lo=Math.min(window.__lo,k.z); window.__hi=Math.max(window.__hi,k.z); } }""")
    tr = host.evaluate("""() => { const G=__game();
        const k=G.knights.find(x=>x.isTank&&x.side==='foe');
        return {lo:+window.__lo.toFixed(2), hi:+window.__hi.toFixed(2), alive:!!k, hp:k?k.hp:0,
                raiders:G.knights.filter(x=>x.side==='you'&&!x.isTank).length,
                foeKeep:+G.ai.castle.toFixed(1)}; }""")
    print(f"        ranged z {tr['lo']}..{tr['hi']}, tank {tr['hp']}/9, raiders left {tr['raiders']}, far keep {tr['foeKeep']}/50")
    check("fell back toward its own gate", tr["lo"], -7.2, tol=.5)
    check("never crossed into your half", tr["hi"] <= -2.2, True)
    check("it cleared your raiders", tr["raiders"], 0)

    print("\n  page errors:", errs[:3] if errs else "none")
    br.close()
srv.shutdown()
print(f"\n  {ok} passed, {fail} failed")
