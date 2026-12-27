import os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
SITE = os.path.join(ROOT, 'public')
import json
from playwright.sync_api import sync_playwright
CLOCK = """
let __t=0; const __cbs=[]; performance.now=()=>__t;
window.requestAnimationFrame=cb=>{__cbs.push(cb);return __cbs.length;};
window.__pump=n=>{for(let i=0;i<n;i++){__t+=50;const b=__cbs.splice(0,__cbs.length);for(const cb of b)cb(__t);}};
window.__live=()=>{window.requestAnimationFrame=cb=>setTimeout(()=>cb(__t+=16),16);
  const b=__cbs.splice(0,__cbs.length); for(const cb of b) window.requestAnimationFrame(cb);};
"""
errs, blocked = [], []
with sync_playwright() as pw:
    b = pw.chromium.launch(args=["--use-gl=angle","--use-angle=swiftshader","--enable-unsafe-swiftshader"])
    pg = b.new_page(viewport={"width":1180,"height":760})
    # hard isolation: nothing but the file itself may load
    def guard(route):
        u = route.request.url
        if u.startswith('file://') or u.startswith('data:'):
            route.continue_()
        else:
            blocked.append(u[:90]); route.abort()
    pg.route("**/*", guard)
    pg.add_init_script(CLOCK)
    pg.on("pageerror", lambda e: errs.append("PAGEERROR " + str(e)[:250]))
    pg.on("console", lambda m: m.type == "error" and errs.append("CONSOLE " + m.text[:250]))
    pg.goto("file://" + os.path.join(ROOT, "dist", "Conquest.html")); pg.wait_for_timeout(2500)
    out = {}
    out['three loaded'] = pg.evaluate("() => typeof THREE !== 'undefined' && THREE.REVISION")
    out['sprites decoded'] = pg.evaluate(
        "() => Object.values(__sprites.UNIT_IMG).filter(i => i.complete && i.naturalWidth).length")
    out['fonts'] = pg.evaluate("() => document.fonts ? document.fonts.size : -1")
    pg.evaluate("""() => { const g=__game(); g.you.gold=9999; g.you.gems=9999;
        __play('you','plains',0); __play('you','mine',1); __play('you','barracks',2); }""")
    for _ in range(9): pg.evaluate("() => __pump(50)"); pg.wait_for_timeout(50)
    out['fields'] = pg.evaluate("() => __game().slots.filter(s=>s.side==='you').map(s=>s.field)")
    pg.evaluate("""() => { __play('you','farmer',0); __play('you','miner',1);
        __play('you','knight',1); __play('you','knight',2); }""")
    for _ in range(4): pg.evaluate("() => __pump(50)"); pg.wait_for_timeout(50)
    out['spells'] = pg.evaluate("""() => ['fireball','arrows','landslide','heal']
        .map(c => __play('you', c, 1) || c)""")
    pg.evaluate("() => { __game().aiClock = 0; }")
    for _ in range(36): pg.evaluate("() => __pump(60)"); pg.wait_for_timeout(40)
    out['match'] = pg.evaluate("""() => { const g=__game();
        return { t: Math.round(g.t), knights: g.knights.length,
                 units: g.slots.reduce((n,s)=>n+s.units.length,0) }; }""")
    pg.evaluate("() => __live()"); pg.wait_for_timeout(500)
    pg.screenshot(path="/tmp/shots/offline.png")
    out['blocked requests'] = blocked
    out['errors'] = errs
    print(json.dumps(out, indent=1))
    b.close()
