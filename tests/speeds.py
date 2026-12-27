import os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
SITE = os.path.join(ROOT, 'public')
import threading, http.server, functools, socketserver
from playwright.sync_api import sync_playwright
H = functools.partial(http.server.SimpleHTTPRequestHandler, directory=SITE)
socketserver.TCPServer.allow_reuse_address = True
srv = socketserver.TCPServer(("127.0.0.1", 9021), H)
threading.Thread(target=srv.serve_forever, daemon=True).start()
CLOCK = """
let __t=0; const __cbs=[]; performance.now=()=>__t;
window.requestAnimationFrame=cb=>{__cbs.push(cb);return __cbs.length;};
window.__pump=n=>{for(let i=0;i<n;i++){__t+=50;const b=__cbs.splice(0,__cbs.length);for(const cb of b)cb(__t);}};
"""
RESET = """() => { const G=__game();
    G.phase='war'; G.t=0; G.you.castle=99999; G.ai.castle=99999;
    G.you.wheat=99999; G.ai.wheat=99999; G.you.gold=999; G.you.gems=999;
    G.ai.gold=0; G.ai.gems=0; G.ai.hand.length=0; G.ai.deck.length=0;
    G.knights.length=0; G.boars.length=0;
    for (const s of G.slots) s.units.length=0; __pump(2); }"""
with sync_playwright() as pw:
    b=pw.chromium.launch(args=["--use-gl=angle","--use-angle=swiftshader","--enable-unsafe-swiftshader"])
    pg=b.new_page(viewport={"width":1000,"height":700}); errs=[]
    pg.add_init_script(CLOCK); pg.on("pageerror", lambda e: errs.append(str(e)[:150]))
    pg.goto("http://127.0.0.1:9021/index.html?seed=3&play=1"); pg.wait_for_timeout(1700)
    consts = pg.evaluate("""() => { const I=window.__inner;
        return { crossSec:I.R.crossSec, tacticsSpeed:I.R.tacticsSpeed,
                 base:+(Math.abs(I.YOU_Z-I.FOE_Z)/I.R.crossSec).toFixed(4),
                 slotGap:+Math.abs(I.YOU_Z-I.FOE_Z).toFixed(2),
                 march:+(I.YOU_Z-(I.FOE_HIT_Z+2.4)).toFixed(2) }; }""")
    print(f"  derived: speed = |{consts['slotGap']}| / {consts['crossSec']}s = {consts['base']} units/s\n")
    def march(kind):
        pg.evaluate(RESET)
        return pg.evaluate("""(kind) => { const G=__game(), I=window.__inner;
            const k = kind==='tank'    ? I.launchKnight('you',1,false,false,true)
                    : kind==='general' ? I.launchKnight('you',1,true,false)
                    : kind==='igris'   ? I.launchKnight('you',1,true,true)
                    :                    I.launchKnight('you',1,false,false);
            if (kind==='tank') { const f=I.launchKnight('foe',1,false,false); f.z=8.8; }
            __pump(4);
            const z0=k.z, t0=G.t;
            for (let i=0;i<40;i++) __pump(1);
            return +(Math.abs(k.z-z0)/(G.t-t0)).toFixed(3); }""", kind)
    rows=[("knight, marching", march('knight')), ("general, marching", march('general')),
          ("Igris, marching", march('igris')), ("Tank, inside his square", march('tank'))]
    pg.evaluate(RESET)
    rows.append(("any man, moved by Tactics", pg.evaluate("""() => { const G=__game(), I=window.__inner;
        const k=I.launchKnight('you',0,false,false); __pump(3);
        I.orderTactic([k], G.slots.find(s=>s.side==='you'&&s.lane===2));
        __pump(2);
        const x0=k.x, z0=k.z, t0=G.t;
        for (let i=0;i<10;i++) __pump(1);
        return +(Math.hypot(k.x-x0,k.z-z0)/(G.t-t0)).toFixed(3); }""")))
    pg.evaluate(RESET)
    rows.append(("boar, charging", pg.evaluate("""() => { const G=__game(), I=window.__inner;
        const s=G.slots.find(x=>x.side==='you'&&x.lane===1); s.field='barren';
        const b=I.addBoar('you', s); __pump(3);
        const prey=I.launchKnight('foe',1,false,false); prey.z=4.0; __pump(2);
        let best=0;
        for (let i=0;i<30;i++){ const x0=b.x,z0=b.z,t0=G.t; __pump(1);
          const v=Math.hypot(b.x-x0,b.z-z0)/(G.t-t0); if (b.charging && v>best) best=v; }
        return +best.toFixed(3); }""")))
    pg.evaluate(RESET)
    rows.append(("boar, rooting about", pg.evaluate("""() => { const G=__game(), I=window.__inner;
        const s=G.slots.find(x=>x.side==='you'&&x.lane===1); s.field='plains';
        const b=I.addBoar('you', s); __pump(3);
        let best=0;
        for (let i=0;i<120;i++){ const x0=b.x,t0=G.t; __pump(1);
          const v=Math.abs(b.x-x0)/(G.t-t0); if (v>best) best=v; }
        return +best.toFixed(3); }""")))
    print(f"  {'who':28} {'units/sec':>10} {'x a knight':>12}")
    print("  " + "-"*54)
    base = rows[0][1]
    for n,v in rows:
        print(f"  {n:28} {v:>10} {('%.2f' % (v/base))+'x':>12}")
    print(f"\n  a full march to the enemy gate is {consts['march']} units"
          f" = {consts['march']/base:.1f}s")
    print("  page errors:", errs[:2] if errs else "none")
    b.close()
srv.shutdown()
