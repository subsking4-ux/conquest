import os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
SITE = os.path.join(ROOT, 'public')
import threading, http.server, functools, socketserver, json
from playwright.sync_api import sync_playwright
H = functools.partial(http.server.SimpleHTTPRequestHandler, directory=SITE)
socketserver.TCPServer.allow_reuse_address = True
srv = socketserver.TCPServer(("127.0.0.1", 8970), H)
threading.Thread(target=srv.serve_forever, daemon=True).start()
BOOT = """
let __t=0; const __cbs=[]; performance.now=()=>__t;
window.requestAnimationFrame=cb=>{__cbs.push(cb);return __cbs.length;};
window.__pump=n=>{for(let i=0;i<n;i++){__t+=50;const b=__cbs.splice(0,__cbs.length);
  for(const cb of b)cb(__t);}};
// a stand-in for the platform's room: messages go into a tray the harness
// empties into the other page, so the whole stack is exercised for real
window.__out = []; window.__in = null;
const chan = {
  emit: (t, d) => window.__out.push(JSON.stringify({t:t, d:d})),
  on: (t, f) => { window.__in = raw => { const p = JSON.parse(raw); if (p.t === t) f(p.d); }; },
  presence: () => {}, leave: () => {}
};
window.__deliver = raw => { if (window.__in) window.__in(raw); };
window.claude = { use: n => Promise.resolve(n === 'room' ? Object.assign({join: () => chan}, chan) : null) };
"""
def flush(a, b):
    ms = a.evaluate("() => { const o = window.__out; window.__out = []; return o; }")
    if ms: b.evaluate("(ms) => ms.forEach(m => window.__deliver(m))", ms)
    return len(ms)

with sync_playwright() as pw:
    br = pw.chromium.launch(args=["--use-gl=angle","--use-angle=swiftshader","--enable-unsafe-swiftshader"])
    errs = []
    host = br.new_page(viewport={"width":880,"height":560}); host.add_init_script(BOOT)
    guest = br.new_page(viewport={"width":880,"height":560}); guest.add_init_script(BOOT)
    for pg, t in ((host,'host'), (guest,'guest')):
        pg.on("pageerror", lambda e, t=t: errs.append(f"{t}: {str(e)[:170]}"))
        pg.goto("http://127.0.0.1:8970/index.html?seed=31337&play=1")
        pg.wait_for_function("() => window.__game && window.__inner", timeout=60000)
    print("  flipZ is its own inverse:", host.evaluate(
      "() => [-13,-11.2,-5.6,0,5.6,11.8,14].every(z => Math.abs(window.__inner.flipZ(window.__inner.flipZ(z)) - z) < 1e-9)"))
    print("  gate lines meet:", host.evaluate(
      "() => [__inner.flipZ(-11.2).toFixed(2), __inner.flipZ(5.6).toFixed(2), __inner.flipZ(11.8).toFixed(2)]"))

    for pg, btn in ((host,'lob-host'), (guest,'lob-join')):
        pg.evaluate("() => __inner.showLobby(true)"); pg.fill("#lob-code", "oak"); pg.click("#" + btn)
        pg.wait_for_timeout(500)
    for _ in range(4):
        flush(host, guest); flush(guest, host); host.evaluate("() => __pump(2)"); guest.evaluate("() => __pump(2)")
    print("\n  roles:", host.evaluate("() => __inner.NET.role"), "/", guest.evaluate("() => __inner.NET.role"),
          "  partner known:", host.evaluate("() => !!__inner.NET.partner"), "/", guest.evaluate("() => !!__inner.NET.partner"))

    # play on for a while, host simulating, guest mirroring
    for i in range(60):
        if i in (6, 12, 20, 30):
            host.evaluate("""(l) => { const I = window.__inner; const g = __game();
              g.you.gold = 99; const s = I.slotOf('you', l);
              if (!g.you.hand.includes('plains')) g.you.hand.push('plains');
              I.queuePlay('you','plains', s, null, null); }""", i % 3)
        if i in (9, 16, 24, 34):
            host.evaluate("""() => { const g = __game(); g.ai.gold = 99;
              if (!g.ai.hand.includes('plains')) g.ai.hand.push('plains'); }""")
            guest.evaluate("""(l) => { const I = window.__inner;
              I.queuePlay('you','plains', I.slotOf('you', l), null, null); }""", i % 3)
        host.evaluate("() => __pump(6)")
        flush(host, guest); flush(guest, host)
        guest.evaluate("() => __pump(6)")
    sent = flush(guest, host)
    host.evaluate("() => __pump(4)"); flush(host, guest); guest.evaluate("() => __pump(4)")

    def board(pg, side):
        return pg.evaluate("""(s) => __game().slots.filter(x => x.side === s)
            .map(x => x.lane + ':' + (x.building ? x.building.type + '(building)' : x.field)
                        + ':' + x.units.length + ' men').join('   ')""", side)
    print("\n  the host's own ground :", board(host, 'you'))
    print("  the guest sees it as  :", board(guest, 'foe'))
    print("  the guest's own ground:", board(guest, 'you'))
    print("  the host sees it as   :", board(host, 'foe'))
    print("\n  AI stood down on the host:", host.evaluate("() => !!__inner.NET.partner"))
    print("  guest never simulates:    ", guest.evaluate("() => __game().mirror"))
    print("  gold  host.you/guest.foe: ",
          host.evaluate("() => Math.round(__game().you.gold*10)/10"), "/",
          guest.evaluate("() => Math.round(__game().ai.gold*10)/10"))
    # Walking out hands the other side the win. A drop holds a match open,
    # because a dropped player may be back in a moment; a quit is a thing
    # somebody chose, and until now it told the other side nothing at all.
    print("\n-- the guest walks out --")
    before = host.evaluate("() => __game().phase")
    guest.evaluate("() => { __game().phase = 'war'; __inner.quitMatch(); }")
    guest.wait_for_timeout(250)
    flush(guest, host)
    host.wait_for_timeout(600)
    print("  host phase before/after:", before, "/",
          host.evaluate("() => __game().phase"))
    print("  and the host is the winner:",
          host.evaluate("() => __game().winner"))

    print("\n  errors:", errs[:4] if errs else "none")
    br.close()
srv.shutdown()
