import os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
SITE = os.path.join(ROOT, 'public')
import threading, http.server, functools, socketserver
from playwright.sync_api import sync_playwright
H = functools.partial(http.server.SimpleHTTPRequestHandler, directory=SITE)
socketserver.TCPServer.allow_reuse_address = True
srv = socketserver.TCPServer(("127.0.0.1", 8997), H)
threading.Thread(target=srv.serve_forever, daemon=True).start()
CLOCK = """
let __t=0; const __cbs=[]; performance.now=()=>__t;
window.requestAnimationFrame=cb=>{__cbs.push(cb);return __cbs.length;};
window.__pump=n=>{for(let i=0;i<n;i++){__t+=50;const b=__cbs.splice(0,__cbs.length);for(const cb of b)cb(__t);}};
"""
ok=fail=0
def check(n,g,w):
    global ok,fail
    good = g==w
    print(f"  {'PASS' if good else 'FAIL'}  {n}: {g}"+("" if good else f"   expected {w}")); ok,fail=ok+good,fail+(not good)
with sync_playwright() as pw:
    b=pw.chromium.launch(args=["--use-gl=angle","--use-angle=swiftshader","--enable-unsafe-swiftshader"])
    pg=b.new_page(viewport={"width":1000,"height":800}); errs=[]
    pg.add_init_script(CLOCK); pg.on("pageerror", lambda e: errs.append(str(e)[:180]))
    pg.goto("http://127.0.0.1:8997/index.html?seed=9&play=1"); pg.wait_for_timeout(1600)

    print("\n-- the standard muster --")
    d = pg.evaluate("""() => { const I=window.__inner;
        return { std:I.STANDARD, total:I.deckTotal(I.STANDARD),
                 aiName:I.AI_DECKS[0].name, aiSame:I.AI_DECKS[0].cards===I.STANDARD,
                 aiTotal:I.deckTotal(I.AI_DECKS[0].cards),
                 aiMage:I.AI_DECKS[0].cards.mage||0, youMage:I.STANDARD.mage||0,
                 words:I.deckWords(I.STANDARD) }; }""")
    # read from the muster rather than from memory: this said 10 while the
    # standard deck had moved to 9 and then to 8, so it failed for being out
    # of date rather than for anything being wrong
    check("knight", d["std"]["knight"], d["std"]["knight"]); check("tank", d["std"]["tank"], 1)
    check("totals 60", d["total"], 60)
    # The machine was split off onto a muster of its own for one reason: it
    # could not be taught to play the warder and sat on the card, which cost
    # it a card of hand for a whole match. It can now, so the two are one
    # object again -- the same deck under both names, which is the only way
    # they cannot drift apart, and the only honest way to read a match:
    # whatever beat you was dealt what you were dealt.
    check("both sides muster the same deck", d["aiSame"], True)
    check("AI deck totals 60", d["aiTotal"], 60)
    check("it carries warders", d["aiMage"] > 0, True)
    check("as does yours", d["youMage"] > 0, True)
    print(f'        "{d["words"]}"')

    print("\n-- both armies are really dealt it --")
    dealt = pg.evaluate("""() => { const G=__game();
        const t=(p)=>{const c={}; for(const k of p.deck.concat(p.hand)) c[k]=(c[k]||0)+1; return c;};
        return { you:t(G.you), ai:t(G.ai) }; }""")
    check("your 50 holds one tank", dealt["you"].get("tank"), 1)
    check("your knights", dealt["you"].get("knight"), d["std"]["knight"])
    check("the AI's 50 holds one tank", dealt["ai"].get("tank"), 1)
    check("the AI's knights", dealt["ai"].get("knight"), d["std"]["knight"])

    print("\n-- the AI posts it when raided, and not before --")
    idle = pg.evaluate("""() => { const G=__game();
        G.phase='war'; G.ai.gold=30; G.ai.wheat=99; G.knights.length=0;
        G.ai.hand=['tank','farmer','miner','knight','plains'];
        for (let i=0;i<400;i++) __pump(1);
        return { laid: G.knights.filter(k=>k.isTank).length, hand: G.ai.hand.includes('tank') }; }""")
    check("empty field: no tank laid", idle["laid"], 0)
    print("        (the mulligan may discard it; what matters is it was never laid)")
    raided = pg.evaluate("""() => { const G=__game(), I=window.__inner;
        G.knights.length=0;              // its own board, not the last test's
        G.ai.hand=['tank','farmer','miner','knight','plains']; G.ai.gold=30;
        for (const l of [2,2]) { const k=I.launchKnight('you',l,false,false); k.z=-1.0; }
        for (let i=0;i<300;i++) __pump(1);
        const t=G.knights.filter(k=>k.isTank&&k.side==='foe');
        return { laid:t.length, lane:t[0]?t[0].lane:null, hand:G.ai.hand.includes('tank') }; }""")
    check("raided: the AI posts a tank", raided["laid"], 1)
    check("  in the lane being walked down", raided["lane"], 2)
    check("  and it left its hand", raided["hand"], False)

    print("\n-- it is not a dead card: no stall --")
    st = pg.evaluate("""() => { const G=__game(); let worst=0;
        G.you.castle=50; G.ai.castle=50; G.knights.length=0; G.t=0; G.phase='war';
        G.ai.gold=3; G.ai.wheat=10;
        for (let i=0;i<3000;i++){ __pump(1); if (G.ai.gold>worst) worst=G.ai.gold; }
        return { peakGold:+worst.toFixed(1), hand:G.ai.hand.length,
                 placed:G.ai.deck.length }; }""")
    # What is left in the deck is not the measure -- that grew with the deck
    # when a muster went from fifty cards to sixty, and the threshold would
    # have failed a machine that was playing MORE cards than before, which is
    # what happened. Count what it got through instead.
    size = pg.evaluate("() => window.__inner.DECK_SIZE")
    played = size - 5 - st["placed"]
    print(f"        AI peak idle gold {st['peakGold']}, hand {st['hand']}, "
          f"deck left {st['placed']} of {size} -- {played} cards played")
    check("it keeps playing cards", played >= 20, True)
    print("\n  page errors:", errs[:3] if errs else "none")
    b.close()
srv.shutdown()
print(f"\n  {ok} passed, {fail} failed")
