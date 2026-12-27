import os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
SITE = os.path.join(ROOT, 'public')
import threading, http.server, functools, socketserver, hashlib, json
from playwright.sync_api import sync_playwright
H = functools.partial(http.server.SimpleHTTPRequestHandler, directory=SITE)
socketserver.TCPServer.allow_reuse_address = True
srv = socketserver.TCPServer(("127.0.0.1", 8964), H)
threading.Thread(target=srv.serve_forever, daemon=True).start()
def clock(ms):
    return """
let __t=0; const __cbs=[]; performance.now=()=>__t;
window.requestAnimationFrame=cb=>{__cbs.push(cb);return __cbs.length;};
window.__pump=n=>{for(let i=0;i<n;i++){__t+=%d;const b=__cbs.splice(0,__cbs.length);
  for(const cb of b)cb(__t);}};""" % ms
HASH = open(os.path.join(HERE, r'replay.py')).read().split('HASH = """')[1].split('"""')[0]
# play a card the way a hand does: through the queue, so it is written down
# play a card actually held, so the replay can hold it too
DROP = """([side, ignored, lane]) => { const I = window.__inner;
  const p = __game()[side === 'you' ? 'you' : 'ai'];
  const slot = lane === null ? null : I.slotOf(side, lane);
  for (const code of p.hand.slice()) {
    if (I.canPlay(side, code, slot)) continue;
    I.queuePlay(side, code, slot, null, null);
    return code;
  }
  return false; }"""
SEED = 7731
SCRIPT = [(3,'plains',0),(6,'farmer',0),(11,'mine',1),(14,'miner',1),
          (19,'farmer',0),(23,'barracks',2),(31,'knight',2),(38,'miner',1),
          (46,'knight',2),(55,'farmer',0),(63,'knight',2)]
def go(ms, per, samples, live):
    with sync_playwright() as pw:
        b = pw.chromium.launch(args=["--use-gl=angle","--use-angle=swiftshader","--enable-unsafe-swiftshader"])
        pg = b.new_page(viewport={"width":900,"height":560}); pg.add_init_script(clock(ms))
        errs = []; pg.on("pageerror", lambda e: errs.append(str(e)[:200]))
        pg.goto(f"http://127.0.0.1:8964/index.html?seed={SEED}&play=1")
        pg.wait_for_function("() => window.__game && window.__inner", timeout=60000)
        if not live:                       # feed yesterday's match back in
            n = pg.evaluate("(m) => __loadMatch(m)", live_match)
            assert n == len(live_match['log']), (n, len(live_match['log']))
        hashes = []
        for i in range(samples):
            if live:
                for at, code, lane in SCRIPT:
                    if at == i: pg.evaluate(DROP, ['you', code, lane])
            pg.evaluate("(n) => __pump(n)", per)
            hashes.append(hashlib.sha256(pg.evaluate(HASH).encode()).hexdigest()[:16])
        m = pg.evaluate("() => __match()")
        b.close()
    return hashes, m, errs

live_match = None
a, live_match, ea = go(50, 12, 70, True)       # played by "hand", 20 fps
b_, mb, eb = go(20, 30, 70, False)             # replayed from the record, 50 fps
same = sum(1 for x, y in zip(a, b_) if x == y)
print(f"  seed {SEED}")
print(f"  run A: cards dropped by hand at 20 fps")
print(f"  run B: the same match replayed from its record at 50 fps\n")
print(f"  {'sample':>7}  {'played':<18}{'replayed':<18}")
for i in (0, 10, 25, 40, 55, 69):
    print(f"  {i:>7}  {a[i]:<18}{b_[i]:<18}{'same' if a[i]==b_[i] else 'DIFFER'}")
print(f"\n  identical states: {same}/{len(a)}")
print(f"  cards recorded: {len(live_match['log'])}   steps: {live_match['step']}")
rec = json.dumps(live_match, separators=(',',':'))
print(f"  the whole match, as a record: {len(rec)} bytes")
print(f"  {rec[:150]}...")
if ea or eb: print("  errors:", (ea+eb)[:3])
srv.shutdown()
