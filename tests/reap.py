"""What a worker makes comes up in the middle of his square, on both screens.

The economy runs only on the host, so the old puff was never seen by the guest
at all. Each delivery is an event now: one icon, on the right square, seen from
either chair, and the guest's own tubes fill as well.
"""
import os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
SITE = os.path.join(ROOT, 'public')
import threading, http.server, functools, socketserver
from playwright.sync_api import sync_playwright
H = functools.partial(http.server.SimpleHTTPRequestHandler, directory=SITE)
socketserver.TCPServer.allow_reuse_address = True
srv = socketserver.TCPServer(("127.0.0.1", 9011), H)
threading.Thread(target=srv.serve_forever, daemon=True).start()
BOOT = open(os.path.join(HERE, r'pvp.py')).read().split('BOOT = """')[1].split('"""')[0]
def flush(a,b):
    ms=a.evaluate("() => { const o=window.__out; window.__out=[]; return o; }")
    if ms: b.evaluate("(ms) => ms.forEach(m => window.__deliver(m))", ms)
def tick(h,g,n=4):
    for _ in range(n):
        h.evaluate("() => __pump(3)"); flush(h,g); flush(g,h); g.evaluate("() => __pump(3)")
ok=fail=0
with sync_playwright() as pw:
    br=pw.chromium.launch(args=["--use-gl=angle","--use-angle=swiftshader","--enable-unsafe-swiftshader"])
    errs=[]
    host=br.new_page(viewport={"width":900,"height":600}); host.add_init_script(BOOT)
    guest=br.new_page(viewport={"width":900,"height":600}); guest.add_init_script(BOOT)
    for pg,t in ((host,'host'),(guest,'guest')):
        pg.on("pageerror", lambda e,t=t: errs.append(f"{t}: {str(e)[:150]}"))
        pg.goto("http://127.0.0.1:9011/index.html?seed=31&play=1")
        pg.wait_for_function("() => window.__game && window.__inner", timeout=60000)
    for pg,bt in ((host,'lob-host'),(guest,'lob-join')):
        pg.evaluate("() => __inner.showLobby(true)"); pg.fill("#lob-code","oak"); pg.click("#"+bt); pg.wait_for_timeout(350)
    tick(host,guest,14)
    host.evaluate("() => { const G=__game(); G.phase='war'; G.you.castle=99999; G.ai.castle=99999; }")
    tick(host,guest,3)
    def check(what, got, want):
        global ok, fail
        good = got == want
        ok += good; fail += (not good)
        print(('  PASS  ' if good else '  FAIL  ') + what + ': ' + repr(got)
              + ('' if good else '   (wanted ' + repr(want) + ')'))
    WATCH = """() => { window.__seen = []; const a = __game().reaps, push = a.push.bind(a);
        a.push = r => { const n = push(r);
          const k = r.w === .74 ? 'wheat' : 'gem';
          __seen.push([r.slot.side, r.slot.lane, k,
            Math.abs(r.x0 - __inner.LANE_X[r.slot.lane]) < .01]); return n; }; }"""
    host.evaluate("""() => { const G=__game(), I=__inner;
        G.knights.length=0; G.boars.length=0; G.you.wheat=50; G.ai.wheat=50;
        for (const s of G.slots) s.units.length=0;
        const at=(side,lane)=>G.slots.find(s=>s.side===side&&s.lane===lane);
        I.addCreature('you', at('you',0), 'farmer').prog=.5;
        I.addCreature('foe', at('foe',2), 'miner').prog=.6;
        I.addCreature('foe', at('foe',1), 'farmer').prog=.6; }""")
    tick(host,guest,3)
    fill = guest.evaluate("() => ['gem','wheat'].map(k => parseFloat("
                          "document.getElementById('r-'+k+'tick').style.width))")
    check("the guest's own tubes fill", [55 < f < 85 for f in fill], [True, True])
    host.evaluate(WATCH); guest.evaluate(WATCH)
    host.evaluate("() => { for (const s of __game().slots) for (const u of s.units) u.prog=.999; }")
    tick(host,guest,6)
    h = sorted(host.evaluate("() => __seen")); g = sorted(guest.evaluate("() => __seen"))
    check("the host sees each once, centred", h,
          [['foe',1,'wheat',True],['foe',2,'gem',True],['you',0,'wheat',True]])
    check("the guest sees the same three, sides changed", g,
          [['foe',0,'wheat',True],['you',1,'wheat',True],['you',2,'gem',True]])
    tick(host,guest,10)
    check("and they clear away", [p.evaluate("() => __game().reaps.length") for p in (host,guest)], [0,0])
    # two at once must not land on one spot and pass for one
    xs = host.evaluate("""() => { const s=__game().slots.find(s=>s.side==='you'&&s.lane===0);
        __inner.FX.reap(s,'wheat'); __inner.FX.reap(s,'wheat'); __pump(3);
        return __game().reaps.map(r=>r.s.position.x); }""")
    check("two at once stand side by side", len(xs)==2 and abs(xs[0]-xs[1])>.74, True)
    bars = host.evaluate("() => __game().slots.flatMap(s=>s.units).some(u=>u.barFg && u.barFg.visible)")
    check("no bar hangs over a worker", bars, False)
    check("no page errors", errs, [])
    br.close()
srv.shutdown()
print(f"\n{ok} passed, {fail} failed")
sys.exit(1 if fail else 0)
