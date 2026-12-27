import os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
SITE = os.path.join(ROOT, 'public')
import threading, http.server, functools, socketserver
from playwright.sync_api import sync_playwright
H = functools.partial(http.server.SimpleHTTPRequestHandler, directory=SITE)
socketserver.TCPServer.allow_reuse_address = True
srv = socketserver.TCPServer(("127.0.0.1", 9005), H)
threading.Thread(target=srv.serve_forever, daemon=True).start()
CLOCK = """
let __t=0; const __cbs=[]; performance.now=()=>__t;
window.requestAnimationFrame=cb=>{__cbs.push(cb);return __cbs.length;};
window.__pump=n=>{for(let i=0;i<n;i++){__t+=50;const b=__cbs.splice(0,__cbs.length);for(const cb of b)cb(__t);}};
"""
# the victim is always the OLDEST mouth, so it is laid first; a hungry knight is
# added after it to drain the larder, and is never the one who falls
MAKE = """(kind) => { const G=__game(), I=window.__inner;
    G.phase='war'; G.t=0; G.you.gold=400; G.you.wheat=0;
    G.ai.gold=0; G.ai.gems=0; G.ai.hand.length=0; G.ai.deck.length=0; G.ai.wheat=99999;
    G.knights.length=0; G.boars.length=0; G.deaths.length=0; G.starved.you=0;
    for (const s of G.slots) { s.units.length=0; if (s.side==='you') s.field='barren'; }
    const slot=G.slots.find(s=>s.side==='you'&&s.lane===1);
    let victim=null;
    if (kind==='farmer'||kind==='miner') { G.you.hand.push(kind); I.queuePlay('you',kind,slot); __pump(3); victim=slot.units[0]; }
    else if (kind==='knight')  victim=I.launchKnight('you',1,false,false);
    else if (kind==='general') victim=I.launchKnight('you',1,true,false);
    else if (kind==='igris')   victim=I.launchKnight('you',1,true,true);
    else if (kind==='tank')    victim=I.launchKnight('you',1,false,false,true);
    else if (kind==='boar')    { I.addBoar('you', G.slots.find(x=>x.side==='you'&&x.lane===0)); __pump(3); victim=G.boars[0]; }
    __pump(3);
    // mouths that neither fight nor farm, so nothing can end the match early
    G.ai.castle=99999; G.you.castle=99999;
    for (const lane of [0,2]) {
      const s2=G.slots.find(x=>x.side==='you'&&x.lane===lane);
      for (let i=0;i<3;i++){ G.you.hand.push('miner'); I.queuePlay('you','miner',s2); __pump(2); }
    }
    const tex = !!(victim && victim.sprite && victim.sprite.material && victim.sprite.material.map);
    const texName = victim && victim.sprite ? (victim.art || victim.type || 'boar') : null;
    G.deaths.length=0; G.you.wheat=0;
    let folds=0, fellAt=null;
    for (let i=0;i<6000;i++){ __pump(1);
      folds += G.deaths.length; G.deaths.length=0;          // drain, do not race
      if (fellAt===null && victim && (victim.gone || victim.dead)) fellAt=+G.t.toFixed(0);
      if (fellAt!==null && i > 60) break; }
    return { tex, texName, folds, fellAt, starved:G.starved.you,
             hungry: kind==='boar' ? !!(victim&&victim.hungry) : null }; }"""
ok=fail=0
with sync_playwright() as pw:
    b=pw.chromium.launch(args=["--use-gl=angle","--use-angle=swiftshader","--enable-unsafe-swiftshader"])
    pg=b.new_page(viewport={"width":900,"height":700}); errs=[]
    pg.add_init_script(CLOCK); pg.on("pageerror", lambda e: errs.append(str(e)[:180]))
    pg.goto("http://127.0.0.1:9005/index.html?seed=7&play=1"); pg.wait_for_timeout(1700)
    print(f"  {'character':10} {'sprite':>7}  {'texture':12} {'fell at':>8} {'folds seen':>11}")
    print("  " + "-"*54)
    for kind in ('farmer','miner','knight','general','igris','tank','boar'):
        r = pg.evaluate(MAKE, kind)
        good = r["fellAt"] is not None and r["folds"] > 0
        ok += good; fail += (not good)
        print(f"  {kind:10} {str(r['tex']):>7}  {str(r['texName'])[:12]:12} "
              f"{str(r['fellAt'])+'s':>8} {r['folds']:>11}" + ("" if good else "   <-- no animation"))
    print("\n  page errors:", errs[:3] if errs else "none")
    b.close()
srv.shutdown()
print(f"\n  {ok}/7 play the starve animation")
