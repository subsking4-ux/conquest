import os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
SITE = os.path.join(ROOT, 'public')
import threading, http.server, functools, socketserver
from playwright.sync_api import sync_playwright
H = functools.partial(http.server.SimpleHTTPRequestHandler, directory=SITE)
socketserver.TCPServer.allow_reuse_address = True
srv = socketserver.TCPServer(("127.0.0.1", 9024), H)
threading.Thread(target=srv.serve_forever, daemon=True).start()
CLOCK = """
let __t=0; const __cbs=[]; performance.now=()=>__t;
window.requestAnimationFrame=cb=>{__cbs.push(cb);return __cbs.length;};
window.__pump=n=>{for(let i=0;i<n;i++){__t+=50;const b=__cbs.splice(0,__cbs.length);for(const cb of b)cb(__t);}};
"""
ok=fail=0
def check(n,g,w):
    global ok,fail
    good=g==w
    print(f"  {'PASS' if good else 'FAIL'}  {n}: {g}"+("" if good else f"   expected {w}")); ok,fail=ok+good,fail+(not good)
with sync_playwright() as pw:
    b=pw.chromium.launch(args=["--use-gl=angle","--use-angle=swiftshader","--enable-unsafe-swiftshader"])
    pg=b.new_page(viewport={"width":1000,"height":700}); errs=[]
    pg.add_init_script(CLOCK); pg.on("pageerror", lambda e: errs.append(str(e)[:160]))
    pg.goto("http://127.0.0.1:9024/index.html?seed=3&play=1"); pg.wait_for_timeout(1700)
    RESET = """() => { const G=__game();
        G.phase='war'; G.t=0; G.you.wheat=99999; G.ai.wheat=99999;
        G.you.gold=999; G.you.gems=999; G.ai.gold=0; G.ai.gems=0;
        G.ai.hand.length=0; G.ai.deck.length=0;
        G.you.castle=99999; G.ai.castle=99999;
        G.knights.length=0; G.boars.length=0;
        for (const s of G.slots) s.units.length=0; __pump(2); }"""

    print("\n-- a besieger at my gate, and a Tank sent to deal with him --")
    pg.evaluate(RESET)
    r = pg.evaluate("""() => { const G=__game(), I=window.__inner;
        const foe = I.launchKnight('foe',1,false,false); foe.z = 8.8;
        for (let i=0;i<30;i++) __pump(1);
        const battering = { facing: foe.facing, state: foe.state };
        G.you.hand.push('tank');
        I.queuePlay('you','tank', G.slots.find(s=>s.side==='you'&&s.lane===1));
        for (let i=0;i<400;i++){ __pump(1);
          const t=G.knights.find(k=>k.isTank);
          if (t && t.foes && t.foes.length) break; }
        const t = G.knights.find(k=>k.isTank);
        const locked = { foeFacing: foe.facing, foeZ:+foe.z.toFixed(1),
                         tankFacing: t.facing, tankZ:+t.z.toFixed(1) };
        return { battering, locked }; }""")
    print(f"        {r['battering']}  ->  {r['locked']}")
    check("besieger faced my keep while battering", r["battering"]["facing"], "f")
    check("he turns about when the Tank arrives", r["locked"]["foeFacing"], "b")
    check("the Tank faces him (front to camera)", r["locked"]["tankFacing"], "f")

    print("\n-- the besieger wins: he turns back to the keep --")
    won = pg.evaluate("""() => { const G=__game();
        const t = G.knights.find(k=>k.isTank); if (t) { t.hp = 1; }
        const foe = G.knights.find(k=>k.side==='foe');
        for (let i=0;i<600;i++){ __pump(1);
          if (!G.knights.some(k=>k.isTank && !k.dead && !k.gone)) break; }
        for (let i=0;i<60;i++) __pump(1);
        return { facing: foe.facing, state: foe.state, z:+foe.z.toFixed(1) }; }""")
    print(f"        {won}")
    check("back to facing my keep", won["facing"], "f")
    check("  and hitting it again", won["state"], "fight")

    print("\n-- my knight wins: he marches on, eyes front --")
    pg.evaluate(RESET)
    w2 = pg.evaluate("""() => { const G=__game(), I=window.__inner;
        const mine = I.launchKnight('you',1,true,false);     // a general, to win
        const foe  = I.launchKnight('foe',1,false,false); foe.z = 4.0; foe.hp = 1;
        let duringFacing=null;
        for (let i=0;i<400;i++){ __pump(1);
          if (mine.foes && mine.foes.length && !duringFacing) duringFacing = mine.facing;
          if (!G.knights.some(k=>k.side==='foe'&&!k.dead&&!k.gone)) break; }
        for (let i=0;i<40;i++) __pump(1);
        return { during: duringFacing, after: mine.facing, state: mine.state }; }""")
    print(f"        {w2}")
    check("faced the enemy ahead of him", w2["during"], "b")
    check("eyes front again after", w2["after"], "b")
    check("  and marching", w2["state"], "march")
    print("\n  page errors:", errs[:3] if errs else "none")
    b.close()
srv.shutdown()
print(f"\n  {ok} passed, {fail} failed")
