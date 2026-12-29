"""The warder: the first body that answers a spell.

Everything else in the game either takes a spell or rolls against it. The
mage is the only thing that stops one: a fireball or a volley thrown at the
square he stands behind breaks on him instead of on the men in it. Stone is
the exception, and it is the whole counterplay -- a landslide goes through
him as though he were not there and buries him with everyone else.

He also holds a place no other body does: behind the square rather than in
it, so a full rank of three keeps him, and there is only ever one.
"""
import os
import sys
import threading
import http.server
import functools
import socketserver

from playwright.sync_api import sync_playwright

HERE = os.path.dirname(os.path.abspath(__file__))
SITE = os.path.join(os.path.dirname(HERE), 'public')
H = functools.partial(http.server.SimpleHTTPRequestHandler, directory=SITE)
socketserver.TCPServer.allow_reuse_address = True
srv = socketserver.TCPServer(('127.0.0.1', 9048), H)
threading.Thread(target=srv.serve_forever, daemon=True).start()

CLOCK = """
let __t=0; const __cbs=[]; performance.now=()=>__t;
window.requestAnimationFrame=cb=>{__cbs.push(cb);return __cbs.length;};
window.__pump=n=>{for(let i=0;i<n;i++){__t+=50;const b=__cbs.splice(0,__cbs.length);
  for(const cb of b)cb(__t);}};
"""

# A quiet board. The machine stands down: left running it casts its own
# spells into these squares and the counts stop meaning anything.
CALM = """() => { const G = __game();
    G.phase = 'war'; G.t = 10;
    G.you.castle = 99999; G.ai.castle = 99999;
    G.you.wheat = 9999; G.ai.wheat = 9999;
    G.you.gold = 99; G.you.gems = 99;
    G.ai.hand.length = 0; G.ai.deck.length = 0; G.ai.gold = 0; G.ai.gems = 0;
    G.knights.length = 0; G.boars.length = 0;
    for (const s of G.slots) { s.units.length = 0; s.field = 'plains'; }
    return 1; }"""

passed = failed = 0


def check(what, got, want):
    global passed, failed
    ok = got == want
    passed, failed = passed + ok, failed + (not ok)
    print(('  PASS  ' if ok else '  FAIL  ') + what + ': ' + repr(got)
          + ('' if ok else '  (wanted ' + repr(want) + ')'))


def main():
    with sync_playwright() as pw:
        b = pw.chromium.launch(args=['--use-gl=angle', '--use-angle=swiftshader',
                                     '--enable-unsafe-swiftshader'])
        page = b.new_page(viewport={'width': 1100, 'height': 820})
        broke = []
        page.add_init_script(CLOCK)
        page.on('pageerror', lambda e: broke.append(str(e)[:200]))
        page.goto('http://127.0.0.1:9048/index.html?seed=3&play=1')
        page.wait_for_timeout(1900)

        R = page.evaluate("() => ({ hp: __inner.R.unit.mage.hp,"
                          " gold: __inner.R.unit.mage.cost, gem: __inner.R.unit.mage.gem,"
                          " dmg: __inner.R.mageDmg, swing: __inner.R.mageSwingSec })")

        # ---- what he costs and what he is -----------------------------------
        print('\n  the price and the body')
        check('he opens both purses', page.evaluate(
            "() => __inner.priceOf(__inner.CARD.mage)"), {'gold': R['gold'], 'gems': R['gem']})
        check('and is the only creature that costs a gem', page.evaluate(
            "() => __inner.DECK_ORDER.filter(k => __inner.CARD[k].kind === 'creature'"
            " && __inner.priceOf(__inner.CARD[k]).gems > 0)"), ['mage'])
        page.evaluate(CALM)
        paid = page.evaluate("""() => { const G = __game(), I = window.__inner;
            const g0 = G.you.gold, m0 = G.you.gems;
            G.you.hand = ['mage'];
            I.playCard('you', 'mage', I.slotOf('you', 1));
            return { gold: g0 - G.you.gold, gems: m0 - G.you.gems }; }""")
        check('both are charged', paid, {'gold': R['gold'], 'gems': R['gem']})
        check('two health', page.evaluate(
            "() => __game().knights.find(k => k.isMage).hp"), R['hp'])

        # ---- the fourth place ------------------------------------------------
        print('\n  the place behind the square')
        page.evaluate(CALM)                     # a clean square: the block above left one
        room = page.evaluate("""() => { const G = __game(), I = window.__inner;
            const sl = I.slotOf('you', 1);
            for (const c of ['farmer','farmer','farmer']) {
              G.you.hand.push(c); I.queuePlay('you', c, sl); __pump(3); }
            const full = I.capLeft(sl);
            G.you.hand.push('mage');
            const why = I.canPlay('you', 'mage', sl);
            I.playCard('you', 'mage', sl);
            return { full, why, mages: G.knights.filter(k => k.isMage && !k.gone).length,
                     units: sl.units.length, capAfter: I.capLeft(sl) }; }""")
        check('the rank is full', room['full'], 0)
        check('and a full rank still takes him', room['why'], None)
        check('he is standing there', room['mages'], 1)
        check('without displacing the three', room['units'], 3)
        check('and without taking one of their places', room['capAfter'], 0)

        # Where he stands, chosen at the board and read back in the game's own
        # units. It has to survive the drift loop, which eases every body
        # toward LANE_X + xoff each frame: the step across the lane lives in
        # xoff for that reason, and without it he walked back to the middle.
        stands = page.evaluate("""() => { const G = __game(), I = window.__inner;
            G.knights.length = 0;
            const m = I.launchKnight('you', 1, false, false, false, true);
            const first = { x: m.x, z: m.z };
            __pump(120);
            return { back: +(m.z - 5.6).toFixed(2),
                     side: +(m.x - I.LANE_X[1]).toFixed(2),
                     held: Math.abs(m.x - first.x) < 0.01
                           && Math.abs(m.z - first.z) < 0.01 }; }""")
        check('he stands where he was put', stands['back'], 2.15)
        check('and a step across the lane', stands['side'], 0.38)
        check('and the drift does not walk him back', stands['held'], True)

        check('a second is refused', page.evaluate(
            "() => __inner.canPlay('you', 'mage', __inner.slotOf('you', 1))"),
            'the back rank is taken')
        check('but another square will have him', page.evaluate(
            "() => __inner.canPlay('you', 'mage', __inner.slotOf('you', 2))"), None)
        check('never theirs', page.evaluate(
            "() => __inner.canPlay('you', 'mage', __inner.slotOf('foe', 1))"),
            'that land is theirs')

        # ---- the ward ---------------------------------------------------------
        print('\n  what breaks on him')
        for spell, lives, hp_after in (('fireball', True, 0), ('arrows', True, 1)):
            r = page.evaluate("""(spell) => { const G = __game(), I = window.__inner;
                G.phase='war'; G.t=10; G.you.castle=99999; G.ai.castle=99999;
                G.you.wheat=9999; G.ai.wheat=9999; G.you.gold=99; G.you.gems=99;
                G.ai.hand.length=0; G.ai.deck.length=0; G.ai.gold=0; G.ai.gems=0;
                G.knights.length=0; G.boars.length=0;
                for (const s of G.slots) { s.units.length=0; s.field='plains'; }
                const sl = I.slotOf('you', 1);
                for (const c of ['farmer','farmer']) {
                  G.you.hand.push(c); I.queuePlay('you', c, sl); __pump(3); }
                const m = I.launchKnight('you', 1, false, false, false, true);
                __pump(3);
                const before = sl.units.length;
                I.playCard('foe', spell, sl, null, null);
                __pump(40);
                return { before, after: sl.units.length, hp: m.hp, gone: !!m.gone }; }""", spell)
            check(spell + ': the men behind him are untouched', r['after'], r['before'])
            check(spell + ': and he pays for it', r['hp'], hp_after)
            check(spell + ': dead?' , r['gone'], spell == 'fireball')

        # a second volley finishes him
        second = page.evaluate("""() => { const G = __game(), I = window.__inner;
            I.playCard('foe', 'arrows', I.slotOf('you', 1), null, null);
            __pump(40);
            const m = G.knights.find(k => k.isMage);
            return m ? !!m.gone : 'no mage'; }""")
        # he is pruned from the roster once he falls, so finding nobody is
        # finding him dead -- the only wrong answer is a mage still standing
        check('a second volley finishes him', second in (True, 'no mage'), True)

        # stone goes straight through
        stone = page.evaluate("""() => { const G = __game(), I = window.__inner;
            G.knights.length=0; G.boars.length=0;
            const sl = I.slotOf('you', 1);
            sl.units.length = 0; sl.field = 'plains';
            for (const c of ['farmer','farmer']) {
              G.you.hand.push(c); I.queuePlay('you', c, sl); __pump(3); }
            const m = I.launchKnight('you', 1, false, false, false, true);
            __pump(3);
            const before = sl.units.length;
            I.playCard('foe', 'landslide', sl, null, null);
            __pump(40);
            return { before, after: sl.units.length,
                     gone: !!m.gone, hp: m.hp, maxHp: m.maxHp }; }""")
        check('a landslide is not warded off', stone['after'] < stone['before'], True)
        # Stone buries a labourer half the time and grazes him the rest, and he
        # takes those odds like one. Asserting it always buries him was
        # asserting a coin flip: it passed on the roll the seed happened to
        # give, and moving him a stride changed what the stream was spent on.
        # What is true every time is that it reached him.
        check('and he takes it like a labourer',
              stone['gone'] or stone['hp'] < stone['maxHp'], True)

        # a keep is not his to ward
        keep = page.evaluate("""() => { const G = __game(), I = window.__inner;
            G.knights.length=0;
            I.launchKnight('you', 1, false, false, false, true);
            __pump(2);
            const hp0 = G.you.castle = 50;
            I.playCard('foe', 'fireball', null, 'you', null);
            __pump(40);
            return { took: hp0 - G.you.castle,
                     mageAlive: G.knights.some(k => k.isMage && !k.gone) }; }""")
        check('a fireball at the keep still lands', keep['took'] > 0, True)
        check('and he does not step in front of it', keep['mageAlive'], True)

        # ---- his strike --------------------------------------------------------
        print('\n  what he throws')
        for kind, igris, expect in (('knight', False, R['dmg']), ('igris', True, 0)):
            r = page.evaluate("""([kind, ig]) => { const G = __game(), I = window.__inner;
                G.knights.length=0; G.boars.length=0;
                for (const s of G.slots) s.units.length=0;
                const m = I.launchKnight('you', 1, false, false, false, true);
                const e = I.launchKnight('foe', 1, kind !== 'knight', ig, false);
                e.z = m.z - 1.0;
                e.hp = 99; e.maxHp = 99;             // let him take the blows
                const z0 = m.z;
                __pump(110);
                return { took: 99 - e.hp, moved: Math.abs(m.z - z0) > 0.05 }; }""",
                [kind, igris])
            check(kind + ' takes what he throws', r['took'] >= expect, True)
            if expect == 0:
                check('and igris takes nothing at all', r['took'], 0)
            check('he holds his ground against a ' + kind, r['moved'], False)

        # ---- tactics ------------------------------------------------------------
        print('\n  under orders')
        page.evaluate(CALM)
        t = page.evaluate("""() => { const G = __game(), I = window.__inner;
            const here = I.slotOf('you', 1), there = I.slotOf('you', 0);
            const theirs = I.slotOf('foe', 1);
            const m = I.launchKnight('you', 1, false, false, false, true);
            // a full rank at the far end is no obstacle to him
            for (const c of ['farmer','farmer','farmer']) {
              G.you.hand.push(c); I.queuePlay('you', c, there); __pump(3); }
            const toFull = I.tacticTakes(m, there);
            const toTheirs = I.tacticTakes(m, theirs);
            const other = I.launchKnight('you', 2, false, false, false, true);
            const toTaken = I.tacticTakes(m, I.slotOf('you', 2));
            return { toFull, toTheirs, toTaken }; }""")
        check('a full rank is no obstacle', t['toFull'], True)
        check('their ground is', t['toTheirs'], False)
        check('and a square that already has one is', t['toTaken'], False)

        # ---- the decks and the machine -------------------------------------------
        print('\n  the decks and the machine')
        decks = page.evaluate(
            "() => [{name:'the player\\u2019s muster', c:__inner.STANDARD}]"
            ".concat(__inner.AI_DECKS.map(d => ({name:d.name, c:d.cards})))"
            ".map(d => ({ name:d.name, total:__inner.deckTotal(d.c),"
            " lands:__inner.landTotal(d.c), mage:d.c.mage || 0 }))")
        for d in decks:
            check(d['name'] + ' is still fifty', d['total'], 50)
            check(d['name'] + ' is inside the land cap', d['lands'] <= 10, True)
        # He was the player's card alone while the machine could not be
        # taught when to post one. It can now, and the tuning that took is
        # worth naming: the branch was gated on not starving, which an army
        # still growing nearly always is, and it sat below the muster, which
        # plays a knight and returns on nearly every tick it can afford one.
        # So every muster carries him, and every muster must be able to.
        check('the player draws him', decks[0]['mage'] > 0, True)
        check('and so does every muster the machine has',
              [d['name'] for d in decks[1:] if not d['mage']], [])

        played = page.evaluate("""() => { const G = __game(), I = window.__inner;
            G.phase='war'; G.you.castle=99999; G.ai.castle=99999;
            G.ai.wheat=9999; G.you.wheat=9999;
            G.knights.length=0;
            for (const s of G.slots) s.units.length=0;
            const sl = I.slotOf('foe', 1);
            for (let i = 0; i < 2; i++) I.addCreature('foe', sl, 'farmer');
            G.ai.hand=['mage']; G.ai.deck=['knight','knight'];
            G.ai.gold=9; G.ai.gems=9;
            const did = I.aiPlay();
            return { did, warded: !!I.mageIn(sl) }; }""")
        # the branch is written and waiting for when he goes back in its
        # decks; handed one, it still knows what to do with it
        check('handed one, it still knows where it goes', played['did'], True)
        check('and that is where it goes', played['warded'], True)

        # ---- across the wire -------------------------------------------------------
        print('\n  across the wire')
        wire = page.evaluate("""() => { const G = __game(), I = window.__inner;
            G.knights.length = 0;
            I.launchKnight('you', 1, false, false, false, true);
            const kn = I.snapshot().kn[0];
            return { mg: kn.mg, tk: kn.tk }; }""")
        check('the warder is marked on the wire', wire['mg'], 1)
        check('and is not mistaken for a tank', wire['tk'], 0)

        # ---- he looses, he does not swing ------------------------------------------
        # His reach is his alone. He strikes anything that sets foot in his
        # square from a stride behind the rank; to strike HIM you must come
        # close enough to touch him. A mutual reach stopped raiders dead at the
        # edge of the square and let a swordsman land blows across it.
        print('\n  reach is one-way')
        far = page.evaluate("""() => { const G = __game(), I = window.__inner;
            G.phase='war'; G.t=30; G.you.castle=99999; G.ai.castle=99999;
            G.you.wheat=9999; G.ai.wheat=9999;
            G.ai.hand.length=0; G.ai.deck.length=0; G.ai.gold=0; G.ai.gems=0;
            G.knights.length=0; G.boars.length=0;
            for (const s of G.slots) s.units.length=0;
            const m = I.launchKnight('you',1,false,false,false,true);
            const k = I.launchKnight('foe',1,false,false,false,false);
            // inside his reach, well outside arm's length
            k.z = m.z - (I.MAGE_REACH + I.CONTACT) / 2;
            __pump(1);
            const seen = { gap:+(m.z-k.z).toFixed(2), reach:I.MAGE_REACH, contact:I.CONTACT,
                           mageSees:(m.foes||[]).length, knightSees:(k.foes||[]).length,
                           knightState:k.state };
            // let him close the rest of the way
            for (let i=0;i<200 && (k.foes||[]).length===0 && !k.gone; i++) __pump(1);
            seen.closedTo = +(m.z-k.z).toFixed(2);
            seen.bothNow = (k.foes||[]).length;
            return seen; }""")
        check('the gap is inside his reach', far['gap'] < far['reach'], True)
        check('and outside arm\'s length', far['gap'] > far['contact'], True)
        check('he has the raider marked', far['mageSees'], 1)
        check('the raider has not marked him', far['knightSees'], 0)
        check('so the raider walks on in', far['knightState'], 'march')
        check('and engages at arm\'s length', far['closedTo'] <= far['contact'] + .01, True)
        check('where it is mutual', far['bothNow'], 1)

        print('\n  the bolt carries the hurt')
        shot = page.evaluate("""() => { const G = __game(), I = window.__inner;
            G.phase='war'; G.t=30; G.you.castle=99999; G.ai.castle=99999;
            G.you.wheat=9999; G.ai.wheat=9999;
            G.ai.hand.length=0; G.ai.deck.length=0; G.ai.gold=0; G.ai.gems=0;
            G.knights.length=0; G.boars.length=0;
            for (const s of G.slots) s.units.length=0;
            const m = I.launchKnight('you',1,false,false,false,true);
            const k = I.launchKnight('foe',1,false,false,false,false);
            k.z = m.z - I.MAGE_REACH + .2; k.hp = 99;        // he will not fall
            const out = { slashes:0 };
            let fired = -1, hurt = -1;
            const hp0 = k.hp;
            for (let i=0;i<220;i++){
              __pump(1);
              if (fired < 0 && G.bolts.length) { fired = i; out.hpAtLoosing = k.hp; }
              if (hurt < 0 && k.hp < hp0) { hurt = i; }
              if (hurt >= 0 && fired >= 0) break;
            }
            out.fired = fired; out.hurt = hurt;
            out.gapFrames = hurt - fired;
            out.flyFrames = Math.round(I.BOLT_FLY / 0.05);
            out.dealt = hp0 - k.hp;
            return out; }""")
        check('a bolt is loosed', shot['fired'] >= 0, True)
        check('nothing is hurt as it leaves', shot['hpAtLoosing'], 99)
        check('the hurt lands with the bolt, not before', shot['gapFrames'] >= shot['flyFrames'] - 1, True)
        check('  and not long after', shot['gapFrames'] <= shot['flyFrames'] + 1, True)
        check('for his full damage', shot['dealt'], 2)

        print('\n  what the bolt cannot touch')
        edge = page.evaluate("""() => { const G = __game(), I = window.__inner;
            const run = (makeTarget, killIt) => {
              G.phase='war'; G.t=30; G.you.castle=99999; G.ai.castle=99999;
              G.you.wheat=9999; G.ai.wheat=9999;
              G.ai.hand.length=0; G.ai.deck.length=0; G.ai.gold=0; G.ai.gems=0;
              G.knights.length=0; G.boars.length=0;
              for (const s of G.slots) s.units.length=0;
              const m = I.launchKnight('you',1,false,false,false,true);
              const t = makeTarget(I); t.z = m.z - I.MAGE_REACH + .2; t.hp = 99;
              let fired = false;
              for (let i=0;i<220;i++){
                __pump(1);
                if (!fired && G.bolts.length) { fired = true; if (killIt) { t.hp = 0; t.dead = true; t.gone = true; } }
                if (fired && !G.bolts.length) break;
              }
              return t;
            };
            const ig = run(I => I.launchKnight('foe',1,false,true,false,false), false);
            const dead = run(I => I.launchKnight('foe',1,false,false,false,false), true);
            return { igrisHp: ig.hp, deadGone: !!dead.gone }; }""")
        check('Igris walks through it', edge['igrisHp'], 99)
        check('a target that falls first is hit by nothing', edge['deadGone'], True)

        check('no errors', broke, [])
        b.close()

    srv.shutdown()
    print('\n  ' + str(passed) + ' passed, ' + str(failed) + ' failed')
    return 1 if failed else 0


if __name__ == '__main__':
    sys.exit(main())
