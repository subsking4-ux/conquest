import os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
SITE = os.path.join(ROOT, 'public')
import threading, http.server, functools, socketserver, hashlib, json
from playwright.sync_api import sync_playwright
H = functools.partial(http.server.SimpleHTTPRequestHandler, directory=SITE)
socketserver.TCPServer.allow_reuse_address = True
srv = socketserver.TCPServer(("127.0.0.1", 8963), H)
threading.Thread(target=srv.serve_forever, daemon=True).start()
def clock(ms):      # each pumped frame advances the wall clock by ms
    return """
let __t=0; const __cbs=[]; performance.now=()=>__t;
window.requestAnimationFrame=cb=>{__cbs.push(cb);return __cbs.length;};
window.__pump=n=>{for(let i=0;i<n;i++){__t+=%d;const b=__cbs.splice(0,__cbs.length);
  for(const cb of b)cb(__t);}};""" % ms
# a fingerprint of everything the match decides
HASH = """() => { const g = __game();
  const u = x => [x.id,x.type,x.isGeneral?1:0,x.isIgris?1:0,x.hp.toFixed(3),
                  (x.x??0).toFixed(4),(x.z??0).toFixed(4),(x.prog??0).toFixed(4),
                  (x.hunger??0).toFixed(4),(x.swingT??0).toFixed(4)].join(',');
  return JSON.stringify({ t:g.t.toFixed(4), step:g.step, ph:g.phase,
    you:[g.you.gold.toFixed(4),g.you.gems.toFixed(4),g.you.wheat.toFixed(4),
         g.you.castle,g.you.hand.join('|'),g.you.deck.join('|')],
    ai:[g.ai.gold.toFixed(4),g.ai.gems.toFixed(4),g.ai.wheat.toFixed(4),
        g.ai.castle,g.ai.hand.join('|'),g.ai.deck.join('|')],
    sl:g.slots.map(s=>[s.side,s.lane,s.field,s.building?s.building.type:0,
        s.units.map(u).join(';')]),
    kn:g.knights.filter(k=>!k.dead).map(k=>[k.id,k.side,k.lane,k.isIgris?1:0,
        k.hp.toFixed(3),k.z.toFixed(4),k.state].join(',')),
    bo:g.boars.map(b=>[b.side,b.lane,b.x.toFixed(4),b.z.toFixed(4),b.dir,
        b.charging?1:0].join(',')),
    starved:[g.starved.you,g.starved.foe] }); }"""
SEED = 20261224
def run(ms, frames_per_sample, samples, plays):
    with sync_playwright() as pw:
        b = pw.chromium.launch(args=["--use-gl=angle","--use-angle=swiftshader","--enable-unsafe-swiftshader"])
        pg = b.new_page(viewport={"width":900,"height":560})
        pg.add_init_script(clock(ms))
        errs = []; pg.on("pageerror", lambda e: errs.append(str(e)[:200]))
        pg.goto(f"http://127.0.0.1:8963/index.html?seed={SEED}&play=1")
        pg.wait_for_function("() => window.__game", timeout=60000)
        out = []
        for i in range(samples):
            for at, side, code, lane in plays:
                if at == i:
                    pg.evaluate("([s,c,l]) => __play(s,c,l)", [side, code, lane])
            pg.evaluate("(n) => __pump(n)", frames_per_sample)
            out.append(hashlib.sha256(pg.evaluate(HASH).encode()).hexdigest()[:16])
        tail = pg.evaluate(HASH); match = pg.evaluate("() => __match()")
        b.close()
    return out, tail, match, errs

PLAYS = [(1,'you','plains',0), (2,'you','farmer',0), (4,'you','mine',1),
         (5,'you','miner',1), (7,'you','farmer',0), (9,'you','barracks',2),
         (14,'you','knight',2), (18,'you','miner',1), (24,'you','knight',2)]
# same wall-clock span both times: 60 frames of 50ms == 150 frames of 20ms
a, ta, ma, ea = run(50, 60, 30, PLAYS)
b_, tb, mb, eb = run(20, 150, 30, PLAYS)
same = sum(1 for x, y in zip(a, b_) if x == y)
print(f"  seed {SEED}, 30 samples of 3 simulated seconds each")
print(f"  run A: 50ms frames (20 fps)   run B: 20ms frames (50 fps)")
print(f"\n  {'sample':>7}  {'20 fps':<18}{'50 fps':<18}")
for i in (0, 5, 10, 15, 20, 25, 29):
    mark = 'same' if a[i] == b_[i] else 'DIFFER'
    print(f"  {i:>7}  {a[i]:<18}{b_[i]:<18}{mark}")
print(f"\n  identical states: {same}/{len(a)}")
print(f"  final state identical: {ta == tb}")
print(f"  match record: seed {ma['seed']}, {len(ma['log'])} cards, {ma['step']} steps")
print(f"  record size: {len(json.dumps(ma))} bytes")
if ea or eb: print("  errors:", (ea+eb)[:2])
srv.shutdown()
