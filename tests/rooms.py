import os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
SITE = os.path.join(ROOT, 'public')
import threading, http.server, functools, socketserver
from playwright.sync_api import sync_playwright
H = functools.partial(http.server.SimpleHTTPRequestHandler, directory=SITE)
socketserver.TCPServer.allow_reuse_address = True
srv = socketserver.TCPServer(("127.0.0.1", 9031), H)
threading.Thread(target=srv.serve_forever, daemon=True).start()
BOOT = open(os.path.join(HERE, r'pvp.py')).read().split('BOOT = """')[1].split('"""')[0]
ok=fail=0
def check(n,g,w):
    global ok,fail
    good=g==w
    print(f"  {'PASS' if good else 'FAIL'}  {n}: {g}"+("" if good else f"   expected {w}")); ok,fail=ok+good,fail+(not good)
def flush(a,b):
    ms=a.evaluate("() => { const o=window.__out; window.__out=[]; return o; }")
    if ms: b.evaluate("(ms) => ms.forEach(m => window.__deliver(m))", ms)
def tick(h,g,n=1):
    for _ in range(n):
        h.evaluate("() => __pump(1)"); flush(h,g); flush(g,h); g.evaluate("() => __pump(1)")
def join(pg, code, host):
    pg.evaluate("() => __inner.showLobby(true)"); pg.fill("#lob-code", code)
    pg.click("#lob-host" if host else "#lob-join"); pg.wait_for_timeout(300)
def leave(pg):
    pg.evaluate("() => __inner.showLobby(true)"); pg.wait_for_timeout(150); pg.click("#lob-close"); pg.wait_for_timeout(250)
def state(pg):
    return pg.evaluate("""() => { const I=window.__inner, G=__game();
        return { role: I.NET.role, code: I.NET.code, partner: !!I.NET.partner,
                 handlers: Object.keys(I.NET.handlers).length,
                 theirDeck: !!I.NET.theirDeck, mirror: !!G.mirror,
                 versus: __inner.NET.role,
                 t: +G.t.toFixed(1) }; }""")
with sync_playwright() as pw:
    br=pw.chromium.launch(args=["--use-gl=angle","--use-angle=swiftshader","--enable-unsafe-swiftshader"])
    errs=[]
    host=br.new_page(viewport={"width":900,"height":600}); host.add_init_script(BOOT)
    guest=br.new_page(viewport={"width":900,"height":600}); guest.add_init_script(BOOT)
    for pg,t in ((host,'host'),(guest,'guest')):
        pg.on("pageerror", lambda e,t=t: errs.append(f"{t}: {str(e)[:150]}"))
        pg.goto("http://127.0.0.1:9031/index.html?seed=12&play=1")
        pg.wait_for_function("() => window.__game && window.__inner", timeout=60000)
    base = state(host)["handlers"]
    print(f"\n-- an empty room, abandoned --")
    join(host, "elm", True)
    for _ in range(8): host.evaluate("() => __pump(1)")
    s1 = state(host); print(f"        hosting alone: {s1}")
    check("hosting", s1["role"], "host")
    check("nobody there", s1["partner"], False)
    leave(host)
    s2 = state(host); print(f"        after leaving: {s2}")
    check("back to solo", s2["role"], "solo")
    check("the room word is let go", s2["code"], "")
    check("the opponent's deck is let go", s2["theirDeck"], False)
    check("the message wiring survives", s2["handlers"], base)
    check("the chair is given up", s2["versus"], "solo")
    for _ in range(20): host.evaluate("() => __pump(1)")
    check("and the AI game runs again", state(host)["t"] > 0, True)

    print("\n-- hosting a SECOND time, after that abandoned room --")
    join(host, "ash", True); join(guest, "ash", False)
    for _ in range(80): tick(host,guest,1)
    h, g = state(host), state(guest)
    print(f"        host  {h}\n        guest {g}")
    check("host has a partner", h["partner"], True)
    check("guest has a partner", g["partner"], True)
    check("guest is watching", g["mirror"], True)
    check("the match is running", h["t"] > 0, True)
    sync = guest.evaluate("() => +__game().t.toFixed(1)")
    check("and the guest's clock is moving too", sync > 0, True)

    print("\n-- a card played in that second match actually lands --")
    host.evaluate("""() => { const G=__game(), I=window.__inner;
        G.phase='war'; G.you.gold=99; G.knights.length=0;
        G.you.hand.push('knight');
        I.queuePlay('you','knight', G.slots.find(s=>s.side==='you'&&s.lane===1)); }""")
    for _ in range(14): tick(host,guest,1)
    check("host laid a man", host.evaluate("() => __game().knights.length"), 1)
    check("the watcher sees him", guest.evaluate("() => __game().knights.length"), 1)

    print("\n-- an empty code is refused --")
    leave(host); leave(guest)
    host.evaluate("() => __inner.showLobby(true)"); host.fill("#lob-code",""); host.click("#lob-host"); host.wait_for_timeout(250)
    check("still solo", state(host)["role"], "solo")
    check("and told why", "type the word" in host.evaluate("() => document.getElementById('lob-note').textContent"), True)
    print("\n  page errors:", errs[:3] if errs else "none")
    br.close()
srv.shutdown()
print(f"\n  {ok} passed, {fail} failed")
