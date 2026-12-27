import os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
SITE = os.path.join(ROOT, 'public')
import threading, http.server, functools, socketserver, re
from playwright.sync_api import sync_playwright
H = functools.partial(http.server.SimpleHTTPRequestHandler, directory=SITE)
socketserver.TCPServer.allow_reuse_address = True
srv = socketserver.TCPServer(("127.0.0.1", 9028), H)
threading.Thread(target=srv.serve_forever, daemon=True).start()
CLOCK = """
let __t=0; const __cbs=[]; performance.now=()=>__t;
window.requestAnimationFrame=cb=>{__cbs.push(cb);return __cbs.length;};
window.__pump=n=>{for(let i=0;i<n;i++){__t+=50;const b=__cbs.splice(0,__cbs.length);for(const cb of b)cb(__t);}};
"""
SETUP = open(os.path.join(HERE, r'starveacc.py')).read().split('SETUP = """')[1].split('"""')[0]
ok=fail=0
def row(name, kind, pred, truth):
    global ok, fail
    err = None if (pred is None or truth is None) else round(truth-pred,1)
    good = err is not None and abs(err) < 1.5
    ok+=good; fail+=(not good)
    p = f"{pred//60}:{pred%60:02d}" if pred is not None else "-"
    print(f"  {name:30} {kind:>12} {p:>7} {str(truth)+'s' if truth is not None else '-':>8} "
          f"{str(err)+'s' if err is not None else '-':>7}" + ("" if good else "   <-- WRONG"))
with sync_playwright() as pw:
    b=pw.chromium.launch(args=["--use-gl=angle","--use-angle=swiftshader","--enable-unsafe-swiftshader"])
    pg=b.new_page(viewport={"width":1100,"height":820}); errs=[]
    pg.add_init_script(CLOCK); pg.on("pageerror", lambda e: errs.append(str(e)[:180]))
    pg.goto("http://127.0.0.1:9028/index.html?seed=3&play=1"); pg.wait_for_timeout(1700)
    CASES = [
      ("3 kn h50, 3 wheat",            {"knights":3,"hunger":50,"wheat":3}),
      ("3 kn h55, 3 wheat",            {"knights":3,"hunger":55,"wheat":3}),
      ("2 tanks h25, 2 wheat",         {"tanks":2,"tankHunger":25,"wheat":2}),
      ("1 tank + 4 kn, 6 wheat",       {"tanks":1,"knights":4,"wheat":6}),
      ("3 knights, 5 wheat",           {"knights":3,"wheat":5}),
      ("2 tanks + 2 kn, 8 wheat",      {"tanks":2,"knights":2,"wheat":8}),
    ]
    print("  THE LARDER CLOCK: does the store really hit zero when it says?")
    print(f"  {'case':30} {'clock':>12} {'says':>7} {'truth':>8} {'error':>7}")
    print("  " + "-"*70)
    for name,cfg in CASES:
        pg.evaluate(SETUP, cfg)
        line = pg.evaluate("() => document.getElementById('r-wheatrate').textContent + document.getElementById('r-starve').textContent")
        m = re.search(r'empty\s+(\d+):(\d\d)', line)
        if not m: print(f"  {name:30}  (shows the death clock first)"); continue
        pred = int(m.group(1))*60+int(m.group(2))
        t0 = pg.evaluate("() => +__game().t.toFixed(2)")
        truth = pg.evaluate("""() => { const G=__game();
            for (let i=0;i<9000;i++){ __pump(1); if (G.you.wheat < 1) return +G.t.toFixed(2); }
            return null; }""")
        row(name, "empty", pred, None if truth is None else round(truth-t0,1))
    print("\n  THE DEATH CLOCK: once it shows, does the man fall when it says?")
    print(f"  {'case':30} {'clock':>12} {'says':>7} {'truth':>8} {'error':>7}")
    print("  " + "-"*70)
    WATCH = """() => { const G=__game();
        for (let i=0;i<14000;i++){ __pump(1);
          const s=document.getElementById('r-wheatrate').textContent + document.getElementById('r-starve').textContent;
          const m=/a man falls\\s+(\\d+):(\\d\\d)/.exec(s);
          if (m) return { at:+G.t.toFixed(2), pred:(+m[1])*60+(+m[2]) };
          if (G.starved.you>0) return null; }
        return null; }"""
    for name,cfg in CASES:
        pg.evaluate(SETUP, cfg)
        w = pg.evaluate(WATCH)
        if not w: print(f"  {name:30}  (never showed a death)"); continue
        truth = pg.evaluate("""(was) => { const G=__game();
            for (let i=0;i<14000;i++){ __pump(1); if (G.starved.you>was) return +G.t.toFixed(2); }
            return null; }""", pg.evaluate("() => __game().starved.you"))
        row(name, "a man falls", w["pred"], None if truth is None else round(truth-w["at"],1))
    print("\n  page errors:", errs[:3] if errs else "none")
    b.close()
srv.shutdown()
print(f"\n  {ok} accurate, {fail} wrong")
