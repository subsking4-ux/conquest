import os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
SITE = os.path.join(ROOT, 'public')
import threading, http.server, functools, socketserver
from playwright.sync_api import sync_playwright
H = functools.partial(http.server.SimpleHTTPRequestHandler, directory=SITE)
socketserver.TCPServer.allow_reuse_address = True
srv = socketserver.TCPServer(("127.0.0.1", 9006), H)
threading.Thread(target=srv.serve_forever, daemon=True).start()
BOOT = open(os.path.join(HERE, r'pvp.py')).read().split('BOOT = """')[1].split('"""')[0]
def flush(a,b):
    ms=a.evaluate("() => { const o=window.__out; window.__out=[]; return o; }")
    if ms: b.evaluate("(ms) => ms.forEach(m => window.__deliver(m))", ms)
def tick(h,g,n=4):
    for _ in range(n):
        h.evaluate("() => __pump(3)"); flush(h,g); flush(g,h); g.evaluate("() => __pump(3)")
ok=fail=0
with sync_playwright() as pw:
    br=pw.chromium.launch(args=["--use-gl=angle","--use-angle=swiftshader","--enable-unsafe-swiftshader"])
    errs=[]
    host=br.new_page(viewport={"width":900,"height":600}); host.add_init_script(BOOT)
    guest=br.new_page(viewport={"width":900,"height":600}); guest.add_init_script(BOOT)
    for pg,t in ((host,'host'),(guest,'guest')):
        pg.on("pageerror", lambda e,t=t: errs.append(f"{t}: {str(e)[:150]}"))
        pg.goto("http://127.0.0.1:9006/index.html?seed=31&play=1")
        pg.wait_for_function("() => window.__game && window.__inner", timeout=60000)
    for pg,bt in ((host,'lob-host'),(guest,'lob-join')):
        pg.evaluate("() => __inner.showLobby(true)"); pg.fill("#lob-code","oak"); pg.click("#"+bt); pg.wait_for_timeout(350)
    tick(host,guest,14)
    host.evaluate("() => { const G=__game(); G.phase='war'; G.you.castle=99999; G.ai.castle=99999; }")
    tick(host,guest,3)
    SET = """(kind) => { const G=__game(), I=window.__inner;
        G.knights.length=0; G.boars.length=0; G.deaths.length=0;
        for (const s of G.slots) { s.units.length=0; if (s.side==='you') s.field='barren'; }
        G.you.gold=400; G.you.wheat=0;
        const slot=G.slots.find(s=>s.side==='you'&&s.lane===1);
        let v=null;
        if (kind==='farmer'||kind==='miner'){ G.you.hand.push(kind); I.queuePlay('you',kind,slot); }
        else if (kind==='knight')  v=I.launchKnight('you',1,false,false);
        else if (kind==='general') v=I.launchKnight('you',1,true,false);
        else if (kind==='igris')   v=I.launchKnight('you',1,true,true);
        else if (kind==='tank')    v=I.launchKnight('you',1,false,false,true);
        else if (kind==='boar')    v=I.addBoar('you', G.slots.find(x=>x.side==='you'&&x.lane===0));
        return 1; }"""
    RIPE = """() => { const G=__game(), I=window.__inner;   // bring every meal due at once
        G.you.wheat=0;
        const u = G.boars[0] || G.knights[0] ||
                  G.slots.find(s=>s.side==='you'&&s.lane===1).units[0];
        if (u) { u.hunger = I.mealSecOf(u) - 0.2; if (u.isBoar) u.graceUntil = -1; }
        return !!u; }"""
    print(f"  {'character':10} {'host fold':>10} {'guest fold':>11} {'named':>18}")
    print("  " + "-"*53)
    for kind in ('farmer','miner','knight','general','igris','tank','boar'):
        host.evaluate(SET, kind); tick(host,guest,3)
        host.evaluate("() => { __game().deaths.length=0; }")
        guest.evaluate("() => { __game().deaths.length=0; window.__sawFold=0; window.__foldName=''; }")
        host.evaluate(RIPE)
        hf=gf=0; name=''
        for _ in range(40):
            tick(host,guest,1)
            hf += host.evaluate("() => { const n=__game().deaths.length; __game().deaths.length=0; return n; }")
            r = guest.evaluate("""() => { const G=__game(); const n=G.deaths.length; G.deaths.length=0;
                 const ev=(G.ev||[]).filter(e=>e[0]==='fold').map(e=>e[1]); return [n, ev[0]||'']; }""")
            gf += r[0]
            if r[1]: name = r[1]
            if hf and gf: break
        good = hf>0 and gf>0
        ok += good; fail += (not good)
        print(f"  {kind:10} {hf:>10} {gf:>11} {name[:18]:>18}" + ("" if good else "   <-- lost")) 
    print("\n  page errors:", errs[:3] if errs else "none")
    br.close()
srv.shutdown()
print(f"\n  {ok}/7 reach the watching player")
