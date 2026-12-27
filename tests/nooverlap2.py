import os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
SITE = os.path.join(ROOT, 'public')
import threading, http.server, functools, socketserver, math, itertools
from playwright.sync_api import sync_playwright
H = functools.partial(http.server.SimpleHTTPRequestHandler, directory=SITE)
socketserver.TCPServer.allow_reuse_address = True
srv = socketserver.TCPServer(("127.0.0.1", 9023), H)
threading.Thread(target=srv.serve_forever, daemon=True).start()
CLOCK = """
let __t=0; const __cbs=[]; performance.now=()=>__t;
window.requestAnimationFrame=cb=>{__cbs.push(cb);return __cbs.length;};
window.__pump=n=>{for(let i=0;i<n;i++){__t+=50;const b=__cbs.splice(0,__cbs.length);for(const cb of b)cb(__t);}};
"""
MIX = """(order) => { const G=__game(), I=window.__inner;
    G.phase='war'; G.t=0; G.you.gold=999; G.you.gems=999; G.you.wheat=99999;
    G.ai.gold=0; G.ai.gems=0; G.ai.hand.length=0; G.ai.deck.length=0; G.ai.wheat=99999;
    G.you.castle=99999; G.ai.castle=99999;
    G.knights.length=0; G.boars.length=0;
    for (const s of G.slots) s.units.length=0;
    const slot=G.slots.find(s=>s.side==='you'&&s.lane===1); slot.field='plains';
    for (const c of order) { G.you.hand.push(c);
      I.queuePlay('you', c, slot); __pump(4); }
    for (let i=0;i<300;i++) __pump(1);          // let everyone settle
    const out=[];
    for (const u of slot.units) out.push({who:u.type, x:+u.x.toFixed(2), z:+u.z.toFixed(2)});
    for (const k of G.knights) if (k.isTank && k.lane===1 && !k.dead)
      out.push({who:'tank', x:+k.x.toFixed(2), z:+k.z.toFixed(2)});
    return out; }"""
def closest(us):
    if len(us) < 2: return 99.0
    return round(min(math.hypot(a["x"]-b["x"], a["z"]-b["z"]) for a,b in itertools.combinations(us,2)),3)
ok=fail=0
with sync_playwright() as pw:
    b=pw.chromium.launch(args=["--use-gl=angle","--use-angle=swiftshader","--enable-unsafe-swiftshader"])
    pg=b.new_page(viewport={"width":1000,"height":700}); errs=[]
    pg.add_init_script(CLOCK); pg.on("pageerror", lambda e: errs.append(str(e)[:160]))
    pg.goto("http://127.0.0.1:9023/index.html?seed=3&play=1"); pg.wait_for_timeout(1700)
    ORDERS = [
      ["tank"], ["tank","farmer"], ["tank","farmer","miner"],
      ["farmer","tank"], ["farmer","miner","tank"], ["farmer","tank","miner"],
      ["tank","tank"], ["tank","tank","tank"], ["tank","tank","farmer"],
      ["farmer","farmer","tank"], ["miner","tank","farmer"],
    ]
    print(f"  {'placed in order':34} {'bodies':>7} {'closest pair':>13}")
    print("  " + "-"*62)
    for order in ORDERS:
        us = pg.evaluate(MIX, order)
        d = closest(us)
        good = d > 1.2 and len(us) == len(order)
        ok+=good; fail+=(not good)
        print(f"  {', '.join(order):34} {len(us):>7} {d:>13}" + ("" if good else "   <-- OVERLAP"))
        if not good: print(f"       {us}")
    print("\n  page errors:", errs[:3] if errs else "none")
    b.close()
srv.shutdown()
print(f"\n  {ok} clear, {fail} overlapping")
