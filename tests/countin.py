import os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
SITE = os.path.join(ROOT, 'public')
import threading, http.server, functools, socketserver
from playwright.sync_api import sync_playwright
H = functools.partial(http.server.SimpleHTTPRequestHandler, directory=SITE)
socketserver.TCPServer.allow_reuse_address = True
srv = socketserver.TCPServer(("127.0.0.1", 9030), H)
threading.Thread(target=srv.serve_forever, daemon=True).start()
BOOT = open(os.path.join(HERE, r'pvp.py')).read().split('BOOT = """')[1].split('"""')[0]
def flush(a,b):
    ms=a.evaluate("() => { const o=window.__out; window.__out=[]; return o; }")
    if ms: b.evaluate("(ms) => ms.forEach(m => window.__deliver(m))", ms)
def tick(h,g,n=1):
    for _ in range(n):
        h.evaluate("() => __pump(1)"); flush(h,g); flush(g,h); g.evaluate("() => __pump(1)")
def box(pg):
    return pg.evaluate("""() => { const b=document.getElementById('bigcount');
        return { shown: !b.hidden,
                 n: document.getElementById('bigcount-n').textContent,
                 say: document.getElementById('bigcount-say').textContent,
                 cd: +__game().cd.toFixed(2), hold: !!__game().hold }; }""")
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
        pg.goto("http://127.0.0.1:9030/index.html?seed=5&play=1")
        pg.wait_for_function("() => window.__game && window.__inner", timeout=60000)
    host.evaluate("() => __inner.showLobby(true)"); host.fill("#lob-code","oak"); host.click("#lob-host"); host.wait_for_timeout(300)
    for _ in range(6): host.evaluate("() => __pump(1)")
    h = box(host)
    print(f"        host alone: {h}")
    check("host waits, big box showing", h["shown"], True)
    check("  with an ellipsis", h["n"], "\u2026")
    check("  and a reason", h["say"], "waiting for the other player")

    guest.evaluate("() => __inner.showLobby(true)"); guest.fill("#lob-code","oak"); guest.click("#lob-join"); guest.wait_for_timeout(300)
    seenH, seenG = [], []
    for i in range(70):
        tick(host,guest,1)
        bh, bg = box(host), box(guest)
        if bh["shown"] and bh["n"] not in [x for x in seenH]: seenH.append(bh["n"])
        if bg["shown"] and bg["n"] not in [x for x in seenG]: seenG.append(bg["n"])
    print(f"        host counted  {seenH}")
    print(f"        guest counted {seenG}")
    check("host showed 3, 2, 1", [x for x in seenH if x.isdigit()], ["3","2","1"])
    check("guest showed 3, 2, 1", [x for x in seenG if x.isdigit()], ["3","2","1"])
    after = (box(host), box(guest))
    check("box gone on the host afterwards", after[0]["shown"], False)
    check("box gone on the guest afterwards", after[1]["shown"], False)
    moved = host.evaluate("() => +__game().t.toFixed(1)")
    check("and the match is running", moved > 0, True)
    print("\n  page errors:", errs[:3] if errs else "none")
    br.close()
srv.shutdown()
print(f"\n  {ok} passed, {fail} failed")
