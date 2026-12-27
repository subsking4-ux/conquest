import os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
SITE = os.path.join(ROOT, 'public')
import threading, http.server, functools, socketserver
from playwright.sync_api import sync_playwright
H = functools.partial(http.server.SimpleHTTPRequestHandler, directory=SITE)
socketserver.TCPServer.allow_reuse_address = True
srv = socketserver.TCPServer(("127.0.0.1", 8995), H)
threading.Thread(target=srv.serve_forever, daemon=True).start()
CLOCK = """
let __t=0; const __cbs=[]; performance.now=()=>__t;
window.requestAnimationFrame=cb=>{__cbs.push(cb);return __cbs.length;};
window.__pump=n=>{for(let i=0;i<n;i++){__t+=50;const b=__cbs.splice(0,__cbs.length);for(const cb of b)cb(__t);}};
"""
ok=fail=0
def check(n,g,w,tol=.35):
    global ok,fail
    good=(abs(g-w)<tol) if isinstance(w,(int,float)) and isinstance(g,(int,float)) and not isinstance(w,bool) else g==w
    print(f"  {'PASS' if good else 'FAIL'}  {n}: {g}"+("" if good else f"   expected {w}")); ok,fail=ok+good,fail+(not good)
with sync_playwright() as pw:
    b=pw.chromium.launch(args=["--use-gl=angle","--use-angle=swiftshader","--enable-unsafe-swiftshader"])
    pg=b.new_page(viewport={"width":1000,"height":860}); errs=[]
    pg.add_init_script(CLOCK); pg.on("pageerror", lambda e: errs.append(str(e)[:180]))
    pg.goto("http://127.0.0.1:8995/index.html?seed=5&play=1"); pg.wait_for_timeout(1500)

    print("\n-- a lone Tank stands in the middle of his slot --")
    one = pg.evaluate("""() => { const G=__game(), I=window.__inner;
        G.phase='war'; G.t=0; G.you.gold=60; G.you.wheat=999; G.ai.wheat=999;
        G.ai.gold=0; G.ai.gems=0; G.ai.hand.length=0; G.ai.deck.length=0;
        G.knights.length=0;
        G.you.hand.push('tank');
        I.queuePlay('you','tank', G.slots.find(s=>s.side==='you'&&s.lane===1));
        __pump(4);
        const k=G.knights.find(k=>k.isTank);
        return {xoff:k.xoff, col:k.col, x:+k.x.toFixed(2), laneX:I.R?0:0, z:+k.z.toFixed(2)}; }""")
    check("takes the square's first place, as a lone worker would", one["xoff"], -1.6)
    check("x matches that place", one["x"], -1.6)
    check("z is the slot line", one["z"], 5.5)
    three = pg.evaluate("""() => { const G=__game(), I=window.__inner;
        for (let i=0;i<2;i++){ G.you.hand.push('tank');
          I.queuePlay('you','tank', G.slots.find(s=>s.side==='you'&&s.lane===1)); }
        __pump(4);
        return G.knights.filter(k=>k.isTank).map(k=>k.xoff).sort((a,b)=>a-b); }""")
    check("three tanks fill the square's three places", three, [-1.6, 0, 1.6])

    print("\n-- out to the gate, fight, and home again --")
    tr = pg.evaluate("""() => { const G=__game(), I=window.__inner;
        G.knights.length=0; G.t=0;
        G.you.hand.push('tank');
        I.queuePlay('you','tank', G.slots.find(s=>s.side==='you'&&s.lane===1));
        __pump(4);
        for (const z of [9.4, 8.2]) { const k=I.launchKnight('foe',1,false,false); k.z=z; }
        const path=[]; let cleared=null;
        for (let i=0;i<1400;i++){ __pump(1);
          const k=G.knights.find(k=>k.isTank); if(!k) break;
          if (i%40===0) path.push(+k.z.toFixed(1));
          if (cleared===null && !G.knights.some(o=>o.side==='foe')) cleared=i; }
        const k=G.knights.find(k=>k.isTank);
        return { path, clearedAt:cleared,
                 endZ:+k.z.toFixed(2), endX:+k.x.toFixed(2), endXoff:k.xoff,
                 facing:k.facing, state:k.state, hp:k.hp }; }""")
    print("        z over time:", tr["path"])
    check("walked out past his post", max(tr["path"]) > 7.0, True)
    check("came home to the slot line", tr["endZ"], 5.5)
    check("back on his own place", tr["endXoff"], -1.6)
    check("x back on it", tr["endX"], -1.6)
    check("facing the enemy again", tr["facing"], "b")
    check("standing down", tr["state"], "wait")
    print(f"        cleared the siege at frame {tr['clearedAt']}, home on {tr['hp']}/9")

    print("\n-- and again after a second wave, from the other direction --")
    tr2 = pg.evaluate("""() => { const G=__game(), I=window.__inner;
        const k0=I.launchKnight('foe',1,false,false); k0.z=3.0;   // one coming in from the front
        for (let i=0;i<1400;i++){ __pump(1);
          const k=G.knights.find(k=>k.isTank); if(!k) break;
          if (!G.knights.some(o=>o.side==='foe')) break; }
        for (let i=0;i<400;i++) __pump(1);
        const k=G.knights.find(k=>k.isTank);
        return {z:+k.z.toFixed(2), xoff:k.xoff, facing:k.facing, state:k.state, hp:k.hp}; }""")
    check("home again after the second fight", tr2["z"], 5.5)
    check("still on his place", tr2["xoff"], -1.6)
    check("still facing out", tr2["facing"], "b")
    print("\n  page errors:", errs[:3] if errs else "none")
    b.close()
srv.shutdown()
print(f"\n  {ok} passed, {fail} failed")
