import os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
SITE = os.path.join(ROOT, 'public')
import threading, http.server, functools, socketserver, re
from playwright.sync_api import sync_playwright
H = functools.partial(http.server.SimpleHTTPRequestHandler, directory=SITE)
socketserver.TCPServer.allow_reuse_address = True
srv = socketserver.TCPServer(("127.0.0.1", 9018), H)
threading.Thread(target=srv.serve_forever, daemon=True).start()
CLOCK = """
let __t=0; const __cbs=[]; performance.now=()=>__t;
window.requestAnimationFrame=cb=>{__cbs.push(cb);return __cbs.length;};
window.__pump=n=>{for(let i=0;i<n;i++){__t+=50;const b=__cbs.splice(0,__cbs.length);for(const cb of b)cb(__t);}};
"""
SETUP = """(cfg) => { const G=__game(), I=window.__inner;
    G.phase='war'; G.t=0; G.you.castle=99999; G.ai.castle=99999;
    G.ai.gold=0; G.ai.gems=0; G.ai.hand.length=0; G.ai.deck.length=0; G.ai.wheat=99999;
    G.knights.length=0; G.boars.length=0; G.starved.you=0; G.you.gold=999;
    for (const s of G.slots) { s.units.length=0; if (s.side==='you') s.field='barren'; }
    const fs=G.slots.find(s=>s.side==='you'&&s.lane===1);
    if (cfg.field) fs.field=cfg.field;
    for (let i=0;i<(cfg.farmers||0);i++){ G.you.hand.push('farmer'); I.queuePlay('you','farmer',fs); __pump(3); }
    for (let i=0;i<(cfg.knights||0);i++) I.launchKnight('you',0,false,false);
    for (let i=0;i<(cfg.tanks||0);i++)  I.launchKnight('you',2,false,false,true);
    __pump(3);
    G.you.wheat = cfg.wheat;
    for (const k of G.knights) k.hunger = k.isTank ? (cfg.tankHunger||0) : (cfg.hunger||0);
    for (const s of G.slots) for (const u of s.units) { u.hunger = cfg.hunger||0; u.prog = cfg.prog||0; }
    __pump(1);
    return 1; }"""
def parse(s):
    m = re.search(r'a man falls\s+(\d+):(\d\d)', s)
    return int(m.group(1))*60+int(m.group(2)) if m else None
ok=fail=0
with sync_playwright() as pw:
    b=pw.chromium.launch(args=["--use-gl=angle","--use-angle=swiftshader","--enable-unsafe-swiftshader"])
    pg=b.new_page(viewport={"width":1100,"height":820}); errs=[]
    pg.add_init_script(CLOCK); pg.on("pageerror", lambda e: errs.append(str(e)[:180]))
    pg.goto("http://127.0.0.1:9018/index.html?seed=3&play=1"); pg.wait_for_timeout(1700)
    CASES = [
      ("3 knights, fresh, no wheat",      {"knights":3,"wheat":0}),
      ("1 tank, fresh, no wheat",         {"tanks":1,"wheat":0}),
      ("3 kn h50, 3 wheat",               {"knights":3,"hunger":50,"wheat":3}),
      ("3 kn h50, 2 wheat",               {"knights":3,"hunger":50,"wheat":2}),
      ("2 tanks h25, 2 wheat",            {"tanks":2,"tankHunger":25,"wheat":2}),
      ("1 tank + 2 kn mixed, 3 wheat",    {"tanks":1,"knights":2,"tankHunger":25,"hunger":50,"wheat":3}),
      ("1 tank + 4 kn, 6 wheat",          {"tanks":1,"knights":4,"wheat":6}),
      ("1 farmer barren + 2 kn, 0 wheat", {"farmers":1,"knights":2,"wheat":0}),
      ("1 farmer plains + 1 tank, 0",     {"farmers":1,"tanks":1,"wheat":0,"field":"plains"}),
      ("2 farmers plains + 3 tanks, 1",   {"farmers":2,"tanks":3,"wheat":1,"field":"plains"}),
      ("1 farmer plains + 4 kn, 1 wheat", {"farmers":1,"knights":4,"wheat":1,"field":"plains"}),
      ("3 farmers plains + 1 tank, 0",    {"farmers":3,"tanks":1,"wheat":0,"field":"plains"}),
    ]
    print(f"  {'case':34} {'clock':>8} {'truth':>8} {'error':>7}")
    print("  " + "-"*62)
    for name,cfg in CASES:
        pg.evaluate(SETUP, cfg)
        line = pg.evaluate("() => document.getElementById('r-wheatrate').textContent + document.getElementById('r-starve').textContent")
        t0 = pg.evaluate("() => +__game().t.toFixed(2)")
        pred = parse(line)
        actual = pg.evaluate("""() => { const G=__game();
            for (let i=0;i<14000;i++){ __pump(1); if (G.starved.you>0) return +G.t.toFixed(2); }
            return null; }""")
        a = None if actual is None else round(actual-t0,1)
        if pred is None and a is None:
            good=True; shown="none"; at="never"; err="-"
        elif pred is None or a is None:
            good=False; shown=str(pred); at=str(a); err="-"
        else:
            err=round(a-pred,1); good=abs(err)<1.5
            shown=f"{pred//60}:{pred%60:02d}"; at=f"{a}s"; err=f"{err}s"
        ok+=good; fail+=(not good)
        print(f"  {name:34} {shown:>8} {at:>8} {err:>7}" + ("" if good else "   <-- WRONG"))
        if not good: print(f"       readout: {line.strip()}")
    print("\n  page errors:", errs[:3] if errs else "none")
    b.close()
srv.shutdown()
print(f"\n  {ok} accurate, {fail} wrong")
