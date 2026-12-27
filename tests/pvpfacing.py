import os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
SITE = os.path.join(ROOT, 'public')
import threading, http.server, functools, socketserver
from playwright.sync_api import sync_playwright
H = functools.partial(http.server.SimpleHTTPRequestHandler, directory=SITE)
socketserver.TCPServer.allow_reuse_address = True
srv = socketserver.TCPServer(("127.0.0.1", 9029), H)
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
        pg.goto("http://127.0.0.1:9029/index.html?seed=88&play=1")
        pg.wait_for_function("() => window.__game && window.__inner", timeout=60000)
    for pg,bt in ((host,'lob-host'),(guest,'lob-join')):
        pg.evaluate("() => __inner.showLobby(true)"); pg.fill("#lob-code","yew"); pg.click("#"+bt); pg.wait_for_timeout(350)
    tick(host,guest,14)
    host.evaluate("""() => { const G=__game(), I=window.__inner;
        G.phase='war'; G.you.castle=99999; G.ai.castle=99999;
        G.you.wheat=9999; G.ai.wheat=9999; G.knights.length=0;
        // their man battering the host's gate, and a host defender sent back at him
        const foe = I.launchKnight('foe',1,false,false); foe.z = 8.8;
        const mine = I.launchKnight('you',1,true,false); mine.z = 7.0; }""")
    tick(host,guest,20)
    r = host.evaluate("""() => { const G=__game();
        const f=G.knights.find(k=>k.side==='foe'), m=G.knights.find(k=>k.side==='you');
        return { foe:{facing:f.facing,z:+f.z.toFixed(1)}, mine:{facing:m.facing,z:+m.z.toFixed(1)} }; }""")
    g = guest.evaluate("""() => { const G=__game();
        const f=G.knights.find(k=>k.side==='foe'), m=G.knights.find(k=>k.side==='you');
        return { shownAsFoe:{facing:f.facing,z:+f.z.toFixed(1)},
                 shownAsMine:{facing:m.facing,z:+m.z.toFixed(1)} }; }""")
    print(f"        host sees  {r}")
    print(f"        guest sees {g}")
    # on the host: the besieger (foe, higher z) turned back to face the defender below him
    check("host: besieger turned about", r["foe"]["facing"], "b")
    check("host: defender faces him", r["mine"]["facing"], "f")
    # the guest sees the same two men from the other end, so both letters invert
    check("guest: the same besieger, mirrored", g["shownAsMine"]["facing"], "f")
    check("guest: the same defender, mirrored", g["shownAsFoe"]["facing"], "b")
    print("\n  page errors:", errs[:3] if errs else "none")
    br.close()
srv.shutdown()
print(f"\n  {ok} passed, {fail} failed")
