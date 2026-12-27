import os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
SITE = os.path.join(ROOT, 'public')
import threading, http.server, functools, socketserver
from playwright.sync_api import sync_playwright
H = functools.partial(http.server.SimpleHTTPRequestHandler, directory=SITE)
socketserver.TCPServer.allow_reuse_address = True
srv = socketserver.TCPServer(("127.0.0.1", 9002), H)
threading.Thread(target=srv.serve_forever, daemon=True).start()
CLOCK = """
let __t=0; const __cbs=[]; performance.now=()=>__t;
window.requestAnimationFrame=cb=>{__cbs.push(cb);return __cbs.length;};
window.__pump=n=>{for(let i=0;i<n;i++){__t+=50;const b=__cbs.splice(0,__cbs.length);for(const cb of b)cb(__t);}};
"""
ok=fail=0
def check(n,g,w):
    global ok,fail
    good=g==w
    print(f"  {'PASS' if good else 'FAIL'}  {n}: {g}"+("" if good else f"   expected {w}")); ok,fail=ok+good,fail+(not good)
with sync_playwright() as pw:
    b=pw.chromium.launch(args=["--use-gl=angle","--use-angle=swiftshader","--enable-unsafe-swiftshader"])
    pg=b.new_page(viewport={"width":1000,"height":820}); errs=[]
    pg.add_init_script(CLOCK); pg.on("pageerror", lambda e: errs.append(str(e)[:180]))
    pg.goto("http://127.0.0.1:9002/index.html?seed=6&play=1"); pg.wait_for_timeout(1600)
    RESET = """() => { const G=__game();
        G.phase='war'; G.t=0; G.you.gold=400; G.you.wheat=99999; G.ai.wheat=99999;
        G.ai.gold=0; G.ai.gems=0; G.ai.hand.length=0; G.ai.deck.length=0;
        G.knights.length=0; for (const s of G.slots) s.units.length=0; __pump(2); }"""

    print("\n-- the fourth Tank is refused --")
    pg.evaluate(RESET)
    r = pg.evaluate("""() => { const G=__game(), I=window.__inner;
        const slot=G.slots.find(s=>s.side==='you'&&s.lane===1), out=[];
        for (let i=0;i<5;i++) {
          const why = I.canPlay('you','tank',slot);
          out.push(why || 'allowed');
          if (!why) { G.you.hand.push('tank'); I.queuePlay('you','tank',slot); __pump(3); }
        }
        return { tries:out, placed:G.knights.filter(k=>k.isTank).length,
                 capLeft:I.capLeft(slot) }; }""")
    print("        attempts:", r["tries"])
    check("exactly three got in", r["placed"], 3)
    check("the fourth was refused", r["tries"][3], "that slot is full")
    check("the fifth too", r["tries"][4], "that slot is full")
    check("no room left", r["capLeft"], 0)

    print("-- workers and Tanks share the same three --")
    pg.evaluate(RESET)
    mix = pg.evaluate("""() => { const G=__game(), I=window.__inner;
        const slot=G.slots.find(s=>s.side==='you'&&s.lane===0);
        slot.field='plains';
        G.you.hand.push('farmer'); I.queuePlay('you','farmer',slot); __pump(3);
        G.you.hand.push('farmer'); I.queuePlay('you','farmer',slot); __pump(3);
        const afterTwoFarmers = I.canPlay('you','tank',slot);
        G.you.hand.push('tank'); I.queuePlay('you','tank',slot); __pump(3);
        return { twoFarmersThenTank: afterTwoFarmers || 'allowed',
                 nowFull: I.canPlay('you','tank',slot) || 'allowed',
                 farmerToo: I.canPlay('you','farmer',slot) || 'allowed',
                 units: slot.units.length, tanks:G.knights.filter(k=>k.isTank).length }; }""")
    check("2 farmers + a tank is allowed", mix["twoFarmersThenTank"], "allowed")
    check("  a fourth creature of any kind is not", mix["nowFull"], "that slot is full")
    check("  including a farmer", mix["farmerToo"], "that slot is full")
    check("slot holds 2 workers", mix["units"], 2)
    check("  and 1 tank", mix["tanks"], 1)

    print("-- a Tank that dies frees his place --")
    freed = pg.evaluate("""() => { const G=__game(), I=window.__inner;
        const slot=G.slots.find(s=>s.side==='you'&&s.lane===2);
        for (let i=0;i<3;i++){ G.you.hand.push('tank'); I.queuePlay('you','tank',slot); __pump(3); }
        const full = I.canPlay('you','tank',slot) || 'allowed';
        G.knights.find(k=>k.isTank&&k.lane===2).dead = true; __pump(3);
        return { full, afterDeath: I.canPlay('you','tank',slot) || 'allowed' }; }""")
    check("full at three", freed["full"], "that slot is full")
    check("  room again once one falls", freed["afterDeath"], "allowed")

    print("-- tactics cannot smuggle a fourth in --")
    pg.evaluate(RESET)
    tac = pg.evaluate("""() => { const G=__game(), I=window.__inner;
        const full=G.slots.find(s=>s.side==='you'&&s.lane===1);
        for (let i=0;i<3;i++){ G.you.hand.push('tank'); I.queuePlay('you','tank',full); __pump(3); }
        const mover=I.launchKnight('you',0,false,false,true);
        I.orderTactic([mover], full);
        for (let i=0;i<300;i++) __pump(1);
        return { moverLane:mover.lane,
                 inLane1:G.knights.filter(k=>k.isTank&&k.lane===1).length }; }""")
    check("he stayed in his own lane", tac["moverLane"], 0)
    check("  lane 1 still holds three", tac["inLane1"], 3)
    print("\n  page errors:", errs[:3] if errs else "none")
    b.close()
srv.shutdown()
print(f"\n  {ok} passed, {fail} failed")
