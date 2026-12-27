import os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
SITE = os.path.join(ROOT, 'public')
import threading, http.server, functools, socketserver
from playwright.sync_api import sync_playwright
H = functools.partial(http.server.SimpleHTTPRequestHandler, directory=SITE)
socketserver.TCPServer.allow_reuse_address = True
srv = socketserver.TCPServer(("127.0.0.1", 8972), H)
threading.Thread(target=srv.serve_forever, daemon=True).start()
# a platform whose join() refuses, as the real one evidently does
BOOT = """
let __t=0; const __cbs=[]; performance.now=()=>__t;
window.requestAnimationFrame=cb=>{__cbs.push(cb);return __cbs.length;};
window.__pump=n=>{for(let i=0;i<n;i++){__t+=50;const b=__cbs.splice(0,__cbs.length);
  for(const cb of b)cb(__t);}};
window.__out = []; window.__in = null;
const chan = {
  emit: (t, d) => window.__out.push(JSON.stringify({t:t, d:d})),
  on: (t, f) => { window.__in = raw => { const p = JSON.parse(raw); if (p.t === t) f(p.d); }; },
  presence: () => {}, leave: () => {},
  join: () => { throw new Error('rooms may not be named here'); }
};
window.__deliver = raw => { if (window.__in) window.__in(raw); };
window.claude = { use: n => Promise.resolve(n === 'room' ? chan : null) };
"""
def drain(p):
    return p.evaluate("() => { const o = window.__out; window.__out = []; return o; }")
def give(p, ms):
    if ms: p.evaluate("(ms) => ms.forEach(m => window.__deliver(m))", ms)
with sync_playwright() as pw:
    br = pw.chromium.launch(args=["--use-gl=angle","--use-angle=swiftshader","--enable-unsafe-swiftshader"])
    errs = []
    pages = {}
    for name in ('host', 'guest', 'stranger'):
        pg = br.new_page(viewport={"width":860,"height":540}); pg.add_init_script(BOOT)
        pg.on("pageerror", lambda e, n=name: errs.append(f"{n}: {str(e)[:150]}"))
        pg.goto("http://127.0.0.1:8972/index.html?seed=77&play=1")
        pg.wait_for_function("() => window.__game && window.__inner", timeout=60000)
        pages[name] = pg
    host, guest, stranger = pages['host'], pages['guest'], pages['stranger']
    for pg, code, btn in ((host,'elm','lob-host'), (guest,'elm','lob-join'), (stranger,'ash','lob-host')):
        pg.evaluate("() => __inner.showLobby(true)"); pg.fill("#lob-code", code); pg.click("#" + btn); pg.wait_for_timeout(400)
    print("  host opened:", host.evaluate("() => __inner.NET.role"),
          " shared room:", host.evaluate("() => __inner.NET.shared"),
          " because:", repr(host.evaluate("() => __inner.NET.joinWhy")))
    print("  lobby note:", repr(host.evaluate("() => document.getElementById('lob-note').textContent")))
    # everything anybody says goes to everybody, as one shared room would
    for i in range(30):
        if i == 5:
            guest.evaluate("""() => { const I = window.__inner; const g = __game();
              if (!g.you.hand.includes('plains')) g.you.hand.push('plains');
              I.queuePlay('you','plains', I.slotOf('you',1), null, null); }""")
        if i == 9:
            stranger.evaluate("""() => { const I = window.__inner; const g = __game();
              g.you.gold = 99; if (!g.you.hand.includes('mine')) g.you.hand.push('mine');
              I.queuePlay('you','mine', I.slotOf('you',2), null, null); }""")
        host.evaluate("() => __pump(5)")
        bag = drain(host) + drain(guest) + drain(stranger)
        for pg in (host, guest, stranger): give(pg, bag)
        for pg in (guest, stranger): pg.evaluate("() => __pump(5)")
    def ground(pg, side):
        return pg.evaluate("""(s) => __game().slots.filter(x => x.side === s)
          .map(x => x.lane + ':' + (x.building ? x.building.type : x.field)).join('  ')""", side)
    print("\n  guest played plains in lane 1, stranger played mine in lane 2 of another match\n")
    print("  host's far army  :", ground(host, 'foe'), "  <- should show the guest's plains only")
    print("  stranger's match :", ground(stranger, 'you'), "  <- its own, untouched")
    print("  host partner is the guest:",
          host.evaluate("() => __inner.NET.partner") == guest.evaluate("() => __inner.MYTAG"))
    print("\n  errors:", errs[:3] if errs else "none")
    br.close()
srv.shutdown()
