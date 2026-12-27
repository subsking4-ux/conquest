import os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
SITE = os.path.join(ROOT, 'public')
import threading, http.server, functools, socketserver, math, itertools
from playwright.sync_api import sync_playwright
H = functools.partial(http.server.SimpleHTTPRequestHandler, directory=SITE)
socketserver.TCPServer.allow_reuse_address = True
srv = socketserver.TCPServer(("127.0.0.1", 8999), H)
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
def worst(units):
    """closest pair, in world units"""
    w=99; pair=None
    for a,b in itertools.combinations(units,2):
        d=math.hypot(a["x"]-b["x"], a["z"]-b["z"])
        if d<w: w, pair = d, (a,b)
    return round(w,3), pair

with sync_playwright() as pw:
    b=pw.chromium.launch(args=["--use-gl=angle","--use-angle=swiftshader","--enable-unsafe-swiftshader"])
    pg=b.new_page(viewport={"width":1100,"height":860}); errs=[]
    pg.add_init_script(CLOCK); pg.on("pageerror", lambda e: errs.append(str(e)[:180]))
    pg.goto("http://127.0.0.1:8999/index.html?seed=4&play=1"); pg.wait_for_timeout(1600)

    LAY = """(n) => { const G=__game(), I=window.__inner;
        G.phase='war'; G.t=0; G.you.gold=400; G.you.wheat=99999; G.ai.wheat=99999;
        G.ai.gold=0; G.ai.gems=0; G.ai.hand.length=0; G.ai.deck.length=0;
        G.knights.length=0; for (const s of G.slots) s.units.length=0;
        for (let i=0;i<n;i++) I.launchKnight('you',1,false,false,true);
        for (let i=0;i<600;i++) __pump(1);
        return G.knights.filter(k=>k.isTank)
                 .map(k=>({id:k.id,st:k.station,col:k.col,x:+k.x.toFixed(2),z:+k.z.toFixed(2)})); }"""
    print("\n-- Tanks in ONE lane, all at rest (three is the cap) --")
    for n in (1, 2, 3):
        us = pg.evaluate(LAY, n)
        d, pr = worst(us)
        stations = len(set(u["st"] for u in us))
        zs = sorted(set(u["z"] for u in us))
        print(f"  {n:2} tanks  ->  {stations:2} distinct stations, closest pair {d:5}  "
              f"z lines {zs}")
        if True:
            check(f"  {n} tanks, no two on the same spot", d > 0.9, True)

    print("\n-- the square still contains them --")
    us = pg.evaluate(LAY, 3)
    zs = [u["z"] for u in us]
    check("front edge respected (>= 2.3)", min(zs) >= 2.25, True)
    check("gate line respected (<= 9.4)", max(zs) <= 9.45, True)

    print("\n-- a fallen man's ground is reused, not abandoned --")
    re_use = pg.evaluate("""() => { const G=__game(), I=window.__inner;
        G.knights.length=0;
        for (let i=0;i<6;i++) I.launchKnight('you',1,false,false,true);
        const before = G.knights.map(k=>k.station);
        G.knights[0].dead = true; G.knights[3].dead = true;
        const a = I.launchKnight('you',1,false,false,true);
        const b2 = I.launchKnight('you',1,false,false,true);
        return { before, freed:[a.station,b2.station].sort((x,y)=>x-y) }; }""")
    check("the two freed stations go to the next two men", re_use["freed"], [0, 3])

    print("\n-- after a fight they go home to their OWN station --")
    back = pg.evaluate("""() => { const G=__game(), I=window.__inner;
        G.knights.length=0; G.t=0;
        for (let i=0;i<3;i++) I.launchKnight('you',1,false,false,true);
        for (let i=0;i<200;i++) __pump(1);
        const home = G.knights.filter(k=>k.isTank).map(k=>+k.z.toFixed(2));
        for (const z of [9.4, 8.6]) { const k=I.launchKnight('foe',1,false,false); k.z=z; }
        for (let i=0;i<1800;i++){ __pump(1); if(!G.knights.some(k=>k.side==='foe')) break; }
        for (let i=0;i<700;i++) __pump(1);
        const after = G.knights.filter(k=>k.isTank).map(k=>+k.z.toFixed(2));
        const us = G.knights.filter(k=>k.isTank).map(k=>({x:k.x,z:k.z}));
        return { home, after, n:us.length, us }; }""")
    d2, _ = worst(back["us"])
    print(f"        before the fight {sorted(set(back['home']))}")
    print(f"        after  the fight {sorted(set(back['after']))}")
    check("every survivor is back on a rank line", sorted(set(back["after"])) == sorted(set(back["home"])), True)
    check("and still nobody is stacked", d2 > 0.9, True)

    print("\n-- tactics into a lane with room finds free ground (three is the cap) --")
    tac = pg.evaluate("""() => { const G=__game(), I=window.__inner;
        G.knights.length=0;
        for (let i=0;i<2;i++) I.launchKnight('you',1,false,false,true);
        const mover = I.launchKnight('you',0,false,false,true);
        I.orderTactic([mover], G.slots.find(s=>s.side==='you'&&s.lane===1));
        for (let i=0;i<400;i++) __pump(1);
        const lane1 = G.knights.filter(k=>k.isTank&&k.lane===1);
        return { n:lane1.length, stations:lane1.map(k=>k.station).sort((a,b)=>a-b),
                 us:lane1.map(k=>({x:k.x,z:k.z})) }; }""")
    d3, _ = worst(tac["us"])
    check("three tanks in the lane, three stations", tac["stations"], [0,1,2])
    check("  none overlapping", d3 > 0.9, True)
    print("\n  page errors:", errs[:3] if errs else "none")
    b.close()
srv.shutdown()
print(f"\n  {ok} passed, {fail} failed")
