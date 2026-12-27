import os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
SITE = os.path.join(ROOT, 'public')
import threading, http.server, functools, socketserver
from playwright.sync_api import sync_playwright
H = functools.partial(http.server.SimpleHTTPRequestHandler, directory=SITE)
socketserver.TCPServer.allow_reuse_address = True
srv = socketserver.TCPServer(("127.0.0.1", 9025), H)
threading.Thread(target=srv.serve_forever, daemon=True).start()
CLOCK = """
let __t=0; const __cbs=[]; performance.now=()=>__t;
window.requestAnimationFrame=cb=>{__cbs.push(cb);return __cbs.length;};
window.__pump=n=>{for(let i=0;i<n;i++){__t+=50;const b=__cbs.splice(0,__cbs.length);for(const cb of b)cb(__t);}};
"""
# the exact sequence reported: no wheat, lay something that eats, then a farmer
RUN = """(cfg) => { const G=__game(), I=window.__inner;
    G.phase='war'; G.t=0; G.you.gold=999; G.you.gems=999; G.you.wheat=0;
    G.ai.gold=0; G.ai.gems=0; G.ai.hand.length=0; G.ai.deck.length=0; G.ai.wheat=99999;
    G.you.castle=99999; G.ai.castle=99999; G.knights.length=0; G.boars.length=0;
    for (const s of G.slots) s.units.length=0;
    const a=G.slots.find(s=>s.side==='you'&&s.lane===0);
    const f=G.slots.find(s=>s.side==='you'&&s.lane===1); f.field=cfg.field||'plains';
    for (const c of cfg.eaters) { G.you.hand.push(c); I.queuePlay('you',c,a); __pump(4); }
    for (let i=0;i<60;i++) __pump(1);
    for (let i=0;i<(cfg.farmers||1);i++){ G.you.hand.push('farmer'); I.queuePlay('you','farmer',f); __pump(4); }
    const kinds=[], seen=[];
    let last=null, flips=0, lastNum=null, jumps=0;
    for (let i=0;i<cfg.frames;i++){
      __pump(1);
      const s=document.getElementById('r-wheatrate').textContent + document.getElementById('r-starve').textContent;
      const m=/(a man falls|empty)\\s*(\\d+:\\d\\d)?/.exec(s);
      const kind = m ? m[1] : 'none';
      const num  = m && m[2] ? m[2] : null;
      if (kind !== last) { flips++; last = kind; if (seen.length<14) seen.push(i+' '+s.trim().slice(-26)); }
      if (kind==='a man falls' && num) {
        const sec = (+num.split(':')[0])*60 + (+num.split(':')[1]);
        if (lastNum !== null && Math.abs(sec-lastNum) > 3) jumps++;
        lastNum = sec;
      }
      if (!kinds.includes(kind)) kinds.push(kind);
    }
    return { flips, jumps, kinds, seen }; }"""
with sync_playwright() as pw:
    b=pw.chromium.launch(args=["--use-gl=angle","--use-angle=swiftshader","--enable-unsafe-swiftshader"])
    pg=b.new_page(viewport={"width":1000,"height":700}); errs=[]
    pg.add_init_script(CLOCK); pg.on("pageerror", lambda e: errs.append(str(e)[:160]))
    pg.goto("http://127.0.0.1:9025/index.html?seed=3&play=1"); pg.wait_for_timeout(1700)
    CASES = [
      ("1 knight then 1 farmer (plains)",  {"eaters":["knight"],"farmers":1,"frames":1600}),
      ("2 knights then 1 farmer (plains)", {"eaters":["knight","knight"],"farmers":1,"frames":1600}),
      ("3 knights then 1 farmer (plains)", {"eaters":["knight","knight","knight"],"farmers":1,"frames":1600}),
      ("1 tank then 1 farmer (plains)",    {"eaters":["tank"],"farmers":1,"frames":1600}),
      ("1 tank then 2 farmers (plains)",   {"eaters":["tank"],"farmers":2,"frames":1600}),
      ("2 knights then farmer (barren)",   {"eaters":["knight","knight"],"farmers":1,"frames":1600,"field":"barren"}),
    ]
    print(f"  {'scenario':36} {'branch flips':>13} {'number jumps':>13}")
    print("  " + "-"*66)
    worst=None
    for name,cfg in CASES:
        r = pg.evaluate(RUN, cfg)
        bad = r["flips"] > 3 or r["jumps"] > 3
        print(f"  {name:36} {r['flips']:>13} {r['jumps']:>13}" + ("   <-- FLICKERS" if bad else ""))
        if bad and worst is None: worst = (name, r)
    if worst:
        print(f"\n  first few changes in '{worst[0]}':")
        for l in worst[1]["seen"]: print("     frame", l)
    print("\n  page errors:", errs[:3] if errs else "none")
    b.close()
srv.shutdown()
