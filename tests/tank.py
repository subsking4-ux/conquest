import os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
SITE = os.path.join(ROOT, 'public')
import threading, http.server, functools, socketserver
from playwright.sync_api import sync_playwright
H = functools.partial(http.server.SimpleHTTPRequestHandler, directory=SITE)
socketserver.TCPServer.allow_reuse_address = True
srv = socketserver.TCPServer(("127.0.0.1", 8991), H)
threading.Thread(target=srv.serve_forever, daemon=True).start()
CLOCK = """
let __t=0; const __cbs=[]; performance.now=()=>__t;
window.requestAnimationFrame=cb=>{__cbs.push(cb);return __cbs.length;};
window.__pump=n=>{for(let i=0;i<n;i++){__t+=50;const b=__cbs.splice(0,__cbs.length);for(const cb of b)cb(__t);}};
"""
ok=fail=0
def check(name, got, want, tol=.35):
    global ok, fail
    good = (abs(got-want)<tol) if isinstance(want,(int,float)) and isinstance(got,(int,float)) and not isinstance(want,bool) else got==want
    print(f"  {'PASS' if good else 'FAIL'}  {name}: {got}" + ("" if good else f"   expected {want}"))
    ok, fail = ok+good, fail+(not good)

# a clean board: no AI, full larder, nothing on the field but what we put there
SETUP = """(cfg) => { const G=__game(), I=window.__inner;
  G.phase='war'; G.t=0; G.you.gold=60; G.you.gems=60; G.you.wheat=999;
  G.ai.gold=0; G.ai.gems=0; G.ai.hand.length=0; G.ai.deck.length=0; G.ai.wheat=999;
  G.knights.length=0;
  for (const s of G.slots) s.units.length=0;
  for (const f of cfg.foes) { const k=I.launchKnight('foe',1,!!f.gen,!!f.igris); k.z=f.z; }
  if (cfg.tank!==false) { G.you.hand.push('tank');
    I.queuePlay('you','tank', G.slots.find(s=>s.side==='you'&&s.lane===1)); }
  __pump(2); return 1; }"""

with sync_playwright() as pw:
    b = pw.chromium.launch(args=["--use-gl=angle","--use-angle=swiftshader","--enable-unsafe-swiftshader"])
    pg = b.new_page(viewport={"width":1000,"height":860})
    errs=[]; pg.add_init_script(CLOCK)
    pg.on("pageerror", lambda e: errs.append(str(e)[:200]))
    pg.goto("http://127.0.0.1:8991/index.html?seed=5&play=1"); pg.wait_for_timeout(1500)

    print("\n-- 1. he arrives as a 9 HP armoured body --")
    pg.evaluate(SETUP, {"foes": []})
    t = pg.evaluate("() => { const k=__game().knights.find(k=>k.isTank), I=window.__inner; return {hp:k.hp,art:k.art,z:+k.z.toFixed(2),rank:I.rankOf(k),dmg:I.dmgOf(k),sw:I.swingSecOf(k),meal:I.mealSecOf(k),gen:k.isGeneral,ig:k.isIgris}; }")
    for n,v,w in [("hp",t["hp"],9),("sprite",t["art"],"tank"),("rank for spells",t["rank"],"tank"),
                  ("damage",t["dmg"],3),("swing seconds",t["sw"],4),("meal seconds",t["meal"],30),
                  ("starts at his post",t["z"],5.6),("not a general",t["gen"],False),("not igris",t["ig"],False)]:
        check(n,v,w)

    print("\n-- 2. with nobody to fight he never advances, however long --")
    pg.evaluate(SETUP, {"foes": []}); pg.evaluate("() => __pump(2400)")    # 2 minutes
    z = pg.evaluate("() => { const k=__game().knights.find(k=>k.isTank); return k?{z:+k.z.toFixed(2),st:k.state,hp:k.hp}:null; }")
    check("after 2 minutes, still at his post", z["z"] if z else None, 5.6)
    check("  and still alive (the larder held)", z["hp"] if z else 0, 9)

    print("\n-- 3. THE POINT: he falls back to his own gate and breaks the siege --")
    pg.evaluate(SETUP, {"foes": [{"z":9.4},{"z":8.0}]})
    tr = pg.evaluate("""() => { const G=__game(); let lo=99,hi=-99,t0=null;
        for (let i=0;i<2000;i++){ __pump(1);
          const k=G.knights.find(k=>k.isTank); if(!k) break;
          lo=Math.min(lo,k.z); hi=Math.max(hi,k.z);
          if (t0===null && !G.knights.some(o=>o.side==='foe')) t0=+G.t.toFixed(1); }
        const k=G.knights.find(k=>k.isTank);
        return {lo:+lo.toFixed(2),hi:+hi.toFixed(2),cleared:t0,
                left:G.knights.filter(k=>k.side==='foe').length,
                hp:k?k.hp:0, castle:+G.you.castle.toFixed(1)}; }""")
    check("fell back to touch the gate (9.4 less contact)", tr["hi"], 7.8)
    check("never left his square's forward edge", tr["lo"]>=2.2, True)
    check("siege cleared", tr["left"], 0)
    check("tank survived", tr["hp"]>0, True)
    print(f"        cleared both at t={tr['cleared']}s, tank on {tr['hp']}/9, keep {tr['castle']}/50")

    print("\n-- 4. matchups, fought to the finish --")
    MU = """(cfg) => { const G=__game(), I=window.__inner;
        G.phase='war'; G.t=0; G.you.wheat=999; G.ai.wheat=999;
        G.ai.gold=0; G.ai.gems=0; G.ai.hand.length=0; G.ai.deck.length=0;
        G.knights.length=0; for (const s of G.slots) s.units.length=0;
        G.you.gold=60; G.you.hand.push('tank');
        I.queuePlay('you','tank', G.slots.find(s=>s.side==='you'&&s.lane===1));
        __pump(2);
        for (const f of cfg.foes) { const k=I.launchKnight('foe',1,!!f.gen,!!f.igris); k.z=5.6; }
        const start=G.t;
        for (let i=0;i<4000;i++){ __pump(1);
          const mine=G.knights.find(k=>k.isTank), theirs=G.knights.filter(k=>k.side==='foe');
          if (!mine || !theirs.length) break; }
        const mine=G.knights.find(k=>k.isTank), theirs=G.knights.filter(k=>k.side==='foe');
        return { secs:+(G.t-start).toFixed(1), tankHp: mine?mine.hp:0,
                 enemiesLeft: theirs.length, enemyHp: theirs.map(k=>k.hp) }; }"""
    for label, foes in [("1 knight",[{}]), ("2 knights",[{},{}]), ("3 knights",[{},{},{}]),
                        ("1 general",[{"gen":1}]), ("2 generals",[{"gen":1},{"gen":1}]),
                        ("Igris",[{"gen":1,"igris":1}])]:
        r = pg.evaluate(MU, {"foes": foes})
        who = "tank wins" if r["enemiesLeft"]==0 and r["tankHp"]>0 else ("tank dies" if r["tankHp"]==0 else "stalemate")
        print(f"        tank vs {label:11} -> {who:10} in {r['secs']:5.1f}s   tank {r['tankHp']}/9, enemy left {r['enemiesLeft']} {r['enemyHp']}")

    print("\n-- 5. tactics shuffles him sideways, never across --")
    pg.evaluate(SETUP, {"foes": []})
    mv = pg.evaluate("""() => { const G=__game(), I=window.__inner;
        const k=G.knights.find(k=>k.isTank);
        I.orderTactic([k], G.slots.find(s=>s.side==='you'&&s.lane===2));
        for(let i=0;i<200;i++) __pump(1);
        const a={lane:k.lane, z:+k.z.toFixed(2)};
        I.orderTactic([k], G.slots.find(s=>s.side==='foe'&&s.lane===0));
        for(let i=0;i<300;i++) __pump(1);
        return {a, b:{lane:k.lane, z:+k.z.toFixed(2)}}; }""")
    check("moved to your lane 2", mv["a"]["lane"], 2)
    check("  stayed on your ground", mv["a"]["z"], 5.6)
    check("order across the field ignored", mv["b"]["lane"], 2)
    check("  did not budge", mv["b"]["z"], 5.6)

    print("\n-- 6. a 30s appetite, counted by every reader --")
    pg.evaluate(SETUP, {"foes": []})
    rr = pg.evaluate("() => ({ hook: __wheatRate('you'), rate: window.__inner.R.tankEatSec })")
    check("one tank eats per minute", rr["hook"]["eat"], 2.0)
    kn = pg.evaluate("""() => { const G=__game(), I=window.__inner; G.knights.length=0;
        I.launchKnight('you',0,false,false); __pump(2); return __wheatRate('you').eat; }""")
    check("one plain knight eats per minute", kn, 1.0)

    print("\n-- 7. buildable into a deck --")
    dk = pg.evaluate("""() => { const I=window.__inner;
        const d={knight:10,tank:6,farmer:10,miner:6,plains:5,mine:4,barracks:3,
                 arrows:6,landslide:6,tactics:4};
        return { total:I.deckTotal(d), dealt:I.spread(d).filter(c=>c==='tank').length,
                 words:I.deckWords(d), cost:I.CARD.tank.cost, name:I.CARD.tank.name }; }""")
    check("deck totals 60", dk["total"], 60); check("six tanks dealt", dk["dealt"], 6)
    check("costs", dk["cost"], 2)   # two gold since the muster was re-priced; check("named", dk["name"], "tank")
    print(f'        reads: "{dk["words"][:60]}..."')
    print("\n  page errors:", errs[:3] if errs else "none")
    b.close()
srv.shutdown()
print(f"\n  {ok} passed, {fail} failed")
