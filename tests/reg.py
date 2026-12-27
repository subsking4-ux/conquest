import os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
SITE = os.path.join(ROOT, 'public')
import json, threading, http.server, functools, socketserver
from playwright.sync_api import sync_playwright
H = functools.partial(http.server.SimpleHTTPRequestHandler, directory=SITE)
socketserver.TCPServer.allow_reuse_address = True
srv = socketserver.TCPServer(("127.0.0.1", 8817), H)
threading.Thread(target=srv.serve_forever, daemon=True).start()
CLOCK = """
let __t=0; const __cbs=[]; performance.now=()=>__t;
window.requestAnimationFrame=cb=>{__cbs.push(cb);return __cbs.length;};
window.__pump=n=>{for(let i=0;i<n;i++){__t+=50;const b=__cbs.splice(0,__cbs.length);for(const cb of b)cb(__t);}};
"""
errs = []
with sync_playwright() as pw:
    b = pw.chromium.launch(args=["--use-gl=angle","--use-angle=swiftshader","--enable-unsafe-swiftshader"])
    pg = b.new_page(viewport={"width":1180,"height":760})
    pg.add_init_script(CLOCK)
    pg.on("pageerror", lambda e: errs.append("PAGEERROR " + str(e)[:300]))
    pg.on("console", lambda m: m.type == "error"
          and "ERR_TUNNEL" not in m.text and errs.append("CONSOLE " + m.text[:300]))
    pg.goto("http://127.0.0.1:8817/index.html?play=1"); pg.wait_for_timeout(1500)
    out = {}
    # 1. economy + build still works
    pg.evaluate("""() => { const g=__game(); g.you.gold=9999; g.you.gems=9999;
        __play('you','plains',0); __play('you','mine',1); __play('you','barracks',2); }""")
    for _ in range(9): pg.evaluate("() => __pump(50)"); pg.wait_for_timeout(60)
    out['fields built'] = pg.evaluate("() => __game().slots.filter(s=>s.side==='you').map(s=>s.field)")
    # 2. units, combat, deaths, spells
    pg.evaluate("""() => { const g=__game();
        __play('you','farmer',0); __play('you','miner',1);
        __play('you','knight',2); __play('you','knight',2); }""")
    for _ in range(6): pg.evaluate("() => __pump(50)"); pg.wait_for_timeout(60)
    out['spells cast'] = pg.evaluate("""() => { const r = [];
        for (const c of ['fireball','arrows','landslide','heal'])
          { try { __play('you', c, 1); r.push(c); } catch(e) { r.push(c+'!'+e.message); } }
        return r; }""")
    for _ in range(6): pg.evaluate("() => __pump(50)"); pg.wait_for_timeout(60)
    # 3. run the match out to a result
    pg.evaluate("() => { const g=__game(); g.aiClock=0; }")
    for _ in range(40): pg.evaluate("() => __pump(60)"); pg.wait_for_timeout(50)
    out['state'] = pg.evaluate("""() => { const g=__game();
        return { over: !!g.over, t: Math.round(g.t), youHP: g.you.hp, foeHP: g.ai.hp,
                 units: g.slots.reduce((n,s)=>n+s.units.length,0), knights: g.knights.length }; }""")
    # 4. the scene survived it all
    out['scene'] = pg.evaluate("""() => { const g=__game(); let r=g.slots[0].zoneMesh;
        while (r.parent) r = r.parent;
        let tri = 0; r.traverse(o => { if (o.isMesh && o.geometry && o.geometry.attributes.position)
          tri += o.geometry.attributes.position.count / 3; });
        return { children: r.children.length, triangles: Math.round(tri) }; }""")
    out['errors'] = errs
    print(json.dumps(out, indent=1))
    b.close()
srv.shutdown()
