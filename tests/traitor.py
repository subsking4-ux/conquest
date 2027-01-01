"""The traitor: two cards out of their hand, two back off their deck.

It is the only card that opens both purses, so about half of this suite is
really about the price: that both are charged, that neither alone is enough
to cast it, and that every readout quotes both. The rest is the effect --
taken at random and destroyed -- the only cards in this game that leave it
for good -- replaced only so far as the deck can still pay for it.
"""
import os
import re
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
srv = socketserver.TCPServer(('127.0.0.1', 9031), H)
threading.Thread(target=srv.serve_forever, daemon=True).start()

CLOCK = """
let __t=0; const __cbs=[]; performance.now=()=>__t;
window.requestAnimationFrame=cb=>{__cbs.push(cb);return __cbs.length;};
window.__pump=n=>{for(let i=0;i<n;i++){__t+=50;const b=__cbs.splice(0,__cbs.length);
  for(const cb of b)cb(__t);}};
"""

# A board with nothing happening on it, so only the traitor moves anything.
SETUP = """(cfg) => { const G=__game();
  G.phase='war'; G.t=0; G.you.castle=99999; G.ai.castle=99999;
  G.you.wheat=99999; G.ai.wheat=99999;
  G.knights.length=0; G.boars.length=0;
  for (const s of G.slots) s.units.length=0;
  G.you.gold=cfg.gold===undefined?9:cfg.gold;
  G.you.gems=cfg.gems===undefined?9:cfg.gems;
  G.ai.gold=cfg.aigold===undefined?0:cfg.aigold;
  G.ai.gems=cfg.aigems===undefined?0:cfg.aigems;
  G.you.hand = (cfg.hand||['traitor','knight','farmer','mine','heal']).slice();
  G.ai.hand  = (cfg.foehand||['knight','tank','fireball','plains','heal']).slice();
  G.you.deck = (cfg.deck||['miner','miner','miner']).slice();
  G.ai.deck  = (cfg.foedeck||['arrows','arrows','arrows']).slice();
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
        page.goto('http://127.0.0.1:9031/index.html?seed=3&play=1')
        page.wait_for_timeout(1800)

        R = page.evaluate("() => ({ takes: __inner.R.traitorTakes,"
                          " gold: __inner.R.spell.traitor.gold,"
                          " gem: __inner.R.spell.traitor.gem })")

        # ---- the price ---------------------------------------------------
        print('\n  the price')
        price = page.evaluate("() => __inner.priceOf(__inner.CARD.traitor)")
        check('opens both purses', price, {'gold': R['gold'], 'gems': R['gem']})
        # The mage opens both purses too, so the claim worth holding is
        # narrower: among spells, the traitor is the one that does.
        check('and is the only spell that does', page.evaluate(
            "() => __inner.DECK_ORDER.filter(k => { const c = __inner.CARD[k],"
            " q = __inner.priceOf(c); return c.kind === 'spell' && q.gold && q.gems; })"),
            ['traitor'])
        check('a free field still reads free', page.evaluate(
            "() => JSON.stringify(__inner.priceOf(__inner.CARD.plains))"), '{"gold":0,"gems":0}')
        check('a gem spell is unchanged', page.evaluate(
            "() => __inner.priceOf(__inner.CARD.fireball).gems"), 4)

        # neither purse alone is enough
        page.evaluate(SETUP, {'gold': 0, 'gems': 9})
        check('no gold, no cast', page.evaluate(
            "() => __inner.canPlay('you','traitor',null)"), 'not enough gold')
        page.evaluate(SETUP, {'gold': 9, 'gems': 0})
        check('no gems, no cast', page.evaluate(
            "() => __inner.canPlay('you','traitor',null)"), 'not enough gems')
        page.evaluate(SETUP, {'gold': 0, 'gems': 0})
        check('neither, and it says so', page.evaluate(
            "() => __inner.canPlay('you','traitor',null)"), 'not enough gold or gems')
        page.evaluate(SETUP, {'gold': R['gold'], 'gems': R['gem']})
        check('exactly the price is enough', page.evaluate(
            "() => __inner.canPlay('you','traitor',null)"), None)

        # both are actually taken
        page.evaluate(SETUP, {'gold': 5, 'gems': 5})
        page.evaluate("() => __inner.playCard('you','traitor',null,null,null)")
        check('gold charged', page.evaluate("() => __game().you.gold"), 5 - R['gold'])
        check('gems charged', page.evaluate("() => __game().you.gems"), 5 - R['gem'])

        # ---- the effect ---------------------------------------------------
        print('\n  the effect')
        page.evaluate(SETUP, {})
        before = page.evaluate("() => __game().ai.hand.slice()")
        page.evaluate("() => __inner.playCard('you','traitor',null,null,null)")
        after = page.evaluate("() => __game().ai.hand.slice()")
        deck = page.evaluate("() => __game().ai.deck.slice()")
        check('their hand is the same size again', len(after), len(before))
        gone = [c for c in before if before.count(c) > after.count(c)]
        check('two of their cards left', len(gone), R['takes'])
        check('and neither is anywhere in their deck',
              [g for g in gone if g in deck], [])
        check('they really left the game', len(after) + len(deck),
              len(before) + 3 - R['takes'])
        check('their deck is shorter by what was burned', len(deck), 3 - R['takes'])
        check('they drew off the top', after[-R['takes']:], ['arrows', 'arrows'])

        # it is their hand that suffers, not yours
        page.evaluate(SETUP, {})
        mine = page.evaluate("() => __game().you.hand.slice()")
        page.evaluate("() => __inner.playCard('you','traitor',null,null,null)")
        check('your own hand only loses the traitor', page.evaluate(
            "() => __game().you.hand.filter(c => c === 'traitor').length"), 0)
        check('and is refilled to five', page.evaluate(
            "() => __game().you.hand.length"), len(mine))

        # an empty deck cannot pay them back
        page.evaluate(SETUP, {'foedeck': []})
        page.evaluate("() => __inner.playCard('you','traitor',null,null,null)")
        check('no deck, no replacements', page.evaluate("() => __game().ai.hand.length"), 3)
        check('and nothing comes back to it either', page.evaluate(
            "() => __game().ai.deck.length"), 0)

        # a deck with one card pays back one
        page.evaluate(SETUP, {'foedeck': ['tank']})
        page.evaluate("() => __inner.playCard('you','traitor',null,null,null)")
        check('one card in deck pays back one', page.evaluate(
            "() => __game().ai.hand.length"), 4)
        check('and it is the one that was there', page.evaluate(
            "() => __game().ai.hand.includes('tank')"), True)

        # a hand of one still works, and takes only what is there
        page.evaluate(SETUP, {'foehand': ['knight']})
        page.evaluate("() => __inner.playCard('you','traitor',null,null,null)")
        check('a single card can still be taken', page.evaluate(
            "() => __game().ai.hand.length"), 1)
        check('and it is not the one that left', page.evaluate(
            "() => __game().ai.hand[0]"), 'arrows')

        # an empty hand refuses the cast rather than wasting the price
        page.evaluate(SETUP, {'foehand': []})
        check('an empty hand refuses it', page.evaluate(
            "() => __inner.canPlay('you','traitor',null)"), 'their hand is empty')

        # ---- what it picks -------------------------------------------------
        print('\n  what it picks')
        FIVE = ['knight', 'tank', 'fireball', 'plains', 'heal']
        spread = page.evaluate("""(five) => {
            const G = __game(), seen = {};
            for (let i = 0; i < 60; i++) {
              G.you.gold = 9; G.you.gems = 9;
              G.you.hand = ['traitor','knight','farmer','mine','heal'];
              G.ai.hand  = five.slice();
              G.ai.deck  = ['arrows','arrows','arrows','arrows','arrows'];
              G.you.deck = ['miner','miner'];
              __inner.playCard('you','traitor',null,null,null);
              for (const c of five)
                if (!G.ai.hand.includes(c)) seen[c] = (seen[c] || 0) + 1;
            }
            return seen; }""", FIVE)
        check('every card in the hand can be taken', sorted(spread.keys()), sorted(FIVE))
        check('and none is taken more than half the time',
              max(spread.values()) <= 40, True)

        # The pick must come from the match's own randomness, not Math.random,
        # or a replay and the far end of a match would disagree about who
        # deserted. Pinning Math.random proves which one it reaches for.
        pinned = page.evaluate("""(five) => {
            const real = Math.random;
            Math.random = () => 0;
            try {
              const G = __game(), picks = new Set();
              for (let i = 0; i < 24; i++) {
                G.you.gold = 9; G.you.gems = 9;
                G.you.hand = ['traitor','knight','farmer','mine','heal'];
                G.ai.hand  = five.slice();
                G.ai.deck  = ['arrows','arrows','arrows','arrows','arrows'];
                G.you.deck = ['miner','miner'];
                __inner.playCard('you','traitor',null,null,null);
                picks.add(five.filter(c => !G.ai.hand.includes(c)).join(','));
              }
              return picks.size;
            } finally { Math.random = real; } }""", FIVE)
        check('the pick survives Math.random being pinned', pinned > 1, True)

        # ---- the decks -----------------------------------------------------
        print('\n  the decks')
        decks = page.evaluate(
            "() => [{name:'standard', c:__inner.STANDARD}]"
            ".concat(__inner.AI_DECKS.map(d => ({name:d.name, c:d.cards})))"
            ".map(d => ({ name: d.name, total: __inner.deckTotal(d.c),"
            " lands: __inner.landTotal(d.c), traitor: d.c.traitor || 0 }))")
        for d in decks:
            check(d['name'] + ' is still sixty', d['total'], 60)
            check(d['name'] + ' is inside the land cap', d['lands'] <= 12, True)
        check('the machine can draw one', all(d['traitor'] > 0 for d in decks), True)
        check('a deck with it is legal', page.evaluate(
            "() => __inner.deckLegal(__inner.STANDARD)"), True)

        # ---- the machine ---------------------------------------------------
        print('\n  the machine')
        played = page.evaluate("""() => {
            const G = __game(), I = window.__inner;
            G.phase='war'; G.you.castle=99999; G.ai.castle=99999;
            G.ai.wheat=99999; G.you.wheat=99999;
            G.knights.length=0; for (const s of G.slots) s.units.length=0;
            G.ai.hand=['traitor']; G.ai.deck=['knight','knight'];
            G.ai.gold=9; G.ai.gems=9;
            G.you.hand=['knight','tank','heal','mine','plains'];
            G.you.deck=['farmer','farmer','farmer'];
            const did = I.aiPlay();
            return { did, mine: G.you.hand.length, gold: G.ai.gold, gems: G.ai.gems }; }""")
        check('it plays the traitor when it can', played['did'], True)
        check('and my hand is refilled, not shortened', played['mine'], 5)
        check('it paid gold for it', played['gold'], 9 - R['gold'])
        check('it paid gems for it', played['gems'], 9 - R['gem'])

        poor = page.evaluate("""() => {
            const G = __game(), I = window.__inner;
            G.ai.hand=['traitor']; G.ai.deck=['knight'];
            G.ai.gold=1; G.ai.gems=1;
            G.you.hand=['knight','tank','heal','mine','plains'];
            return I.aiPlay(); }""")
        check('but not down to its last coin', poor, False)

        thin = page.evaluate("""() => {
            const G = __game(), I = window.__inner;
            G.ai.hand=['traitor']; G.ai.deck=['knight'];
            G.ai.gold=9; G.ai.gems=9; G.you.hand=['knight'];
            return I.aiPlay(); }""")
        check('nor against a hand barely worth thinning', thin, False)

        # ---- what it says ---------------------------------------------------
        print('\n  what it says')
        said = page.evaluate("() => __inner.plainly('traitor').join(' | ')")
        check('the panel quotes both purses',
              'Costs 1 gold and 1 gem.' in said, True)
        check('and says they are taken at random', 'at random' in said, True)
        check('and that they are lost unspent', 'unspent' in said, True)
        check('and that the deck ends shorter', 'shorter' in said, True)
        check('the blurb exists', len(page.evaluate(
            "() => __inner.CARD_SAY.traitor || ''")) > 40, True)
        check('it has a face of its own', page.evaluate(
            "() => __inner.CARD_FACE.traitor !== __inner.CARD_FACE.chest"), True)

        # ---- what it looks like from under it ------------------------------
        # The marks have to strike the cards that are leaving. Rendering the
        # new hand straight away put the ✕ over the replacements instead,
        # which reads as the cards you just drew being destroyed.
        print('\n  the beat before the new cards')
        page.evaluate("() => __pump(20)")
        held = page.evaluate("""() => {
            const G = __game();
            G.you.hand = ['knight','tank','fireball','plains','heal'];
            G.you.deck = ['miner','miner','miner'];
            G.you.gold = 9; G.you.gems = 9;
            __inner.renderHand(); __pump(2);
            const before = [...document.querySelectorAll('#hand .card')]
                             .map(n => n.dataset.code);
            G.ai.gold = 9; G.ai.gems = 9; G.ai.hand = ['traitor']; G.ai.deck = ['knight'];
            __inner.playCard('foe','traitor',null,null,null);
            __pump(2);                                  // inside the held beat
            const hand = document.getElementById('hand');
            const shown = [...hand.children].map(n => n.dataset.code);
            const marks = [...document.querySelectorAll('.xmark')].length;
            const gone = before.filter(c => !G.you.hand.includes(c));
            // where each mark sits, against where those cards were
            // centres, not left edges: the mark animates from scale(.6), so
            // its edges move while its middle stays over the card.
            const mid = n => { const r = n.getBoundingClientRect();
                               return Math.round(r.x + r.width / 2); };
            const at = [...document.querySelectorAll('.xmark')].map(mid);
            const want = gone.map(c => mid(hand.children[before.indexOf(c)]));
            __pump(Math.ceil(__inner.BETRAY_MS / 50) + 4);   // past it, however long it is
            return { shown, before, marks, gone,
                     onTheRightCards: JSON.stringify(at.sort()) === JSON.stringify(want.sort()),
                     sealedDuring: true,
                     after: [...hand.children].map(n => n.dataset.code),
                     sealedAfter: hand.classList.contains('sealed') }; }""")
        check('the hand is held as it was', held['shown'], held['before'])
        check('a mark for each card taken', held['marks'], len(held['gone']))
        check('and each sits on the card that is leaving',
              held['onTheRightCards'], True)
        check('the new cards arrive after the beat',
              held['after'] != held['before'], True)
        check('and the hand is let go again', held['sealedAfter'], False)
        check('the taken cards really are gone from it',
              [c for c in held['gone'] if c in held['after']], [])

        # ---- across the wire ------------------------------------------------
        # Only the host works a betrayal out. A guest whose hand is the one
        # robbed learns of it no other way: the snapshot would hand them a
        # different five with no account of why. So it travels as an event,
        # and the event has to turn end for end like every other one that
        # names a side -- otherwise the marks appear over the wrong hand.
        print('\n  across the wire')
        page.evaluate("""() => { const G = __game();
            G.you.gold = 9; G.you.gems = 9;
            G.you.hand = ['traitor','knight','farmer','mine','heal'];
            G.ai.hand = ['knight','tank','fireball','plains','heal'];
            G.ai.deck = ['arrows','arrows']; G.you.deck = ['miner'];
            G.ev = [];
            __inner.playCard('you','traitor',null,null,null); }""")
        ev = page.evaluate("() => (__game().ev || []).filter(e => e[0] === 'betr')")
        check('a betrayal is noted for the far end', len(ev), 1)
        check('and names the side that lost the cards', ev[0][1], 'foe')
        check('with a place for each card', len(ev[0][2].split(',')), R['takes'])
        check('and the names of what went', len(ev[0][3].split(',')), R['takes'])

        turned = page.evaluate("""(e) => {
            const snap = { n:0, t:0, ph:'war', seed:1, rf:0, arf:0, pz:0, hd:0, cd:0,
                           win:null, st:[0,0], you:{}, foe:{}, sl:[], kn:[], bo:[],
                           ev:[e] };
            return __inner.mirrorSnap(snap).ev[0]; }""", ev[0])
        check('the far end reads it as their own hand', turned[1], 'you')
        check('and the places survive the crossing', turned[2], ev[0][2])
        check('and so do the names', turned[3], ev[0][3])

        # ---- the mark never outlives the hand it is drawn on -----------------
        # These were two numbers, 620ms of mark against 330ms of hold, so for
        # the last three hundred the hand had re-rendered underneath and the ✕
        # sat over whatever had moved into those places: a card that was never
        # taken, and a gap where one was still dealing in. They are one number
        # now, and this walks the whole beat to see that they never disagree.
        print('\n  the mark and the hand end together')
        page.evaluate("""() => { const G = __game();
            G.phase = 'war'; G.you.castle = 99999; G.ai.castle = 99999;
            G.you.wheat = 999;
            G.you.hand = ['knight','tank','fireball','plains','heal'];
            G.you.deck = ['miner','arrows','farmer'];
            __inner.renderHand(); __pump(2);
            G.ai.gold = 9; G.ai.gems = 9; G.ai.hand = ['traitor'];
            G.ai.deck = ['knight'];
            __inner.playCard('foe','traitor',null,null,null); }""")
        # walk a little past the beat, however long the beat is set to be --
        # a fixed count of steps stops covering it the moment the number moves
        walk = page.evaluate("""() => {
            const seen = [];
            const steps = Math.ceil(__inner.BETRAY_MS / 50) + 6;
            for (let i = 0; i < steps; i++) {
              const hand = document.getElementById('hand');
              seen.push({ marks: document.querySelectorAll('.xmark').length,
                          shown: [...hand.children].map(n => n.dataset.code).join(','),
                          sealed: hand.classList.contains('sealed') });
              __pump(1);
            }
            return seen; }""")
        start = walk[0]['shown']
        check('it starts marked and held', walk[0]['marks'] > 0 and walk[0]['sealed'], True)
        check('no mark is ever over a changed hand',
              [w for w in walk if w['marks'] and w['shown'] != start], [])
        check('and once the hand turns over, no mark is left',
              [w for w in walk if w['shown'] != start and w['marks']], [])
        check('the hand does turn over within the beat',
              any(w['shown'] != start for w in walk), True)
        check('and is let go when it does',
              all(not w['sealed'] for w in walk if w['shown'] != start), True)
        held = sum(1 for w in walk if w['shown'] == start)
        print('        held for ' + str(held * 50) + 'ms, then the new cards')

        check('no errors', broke, [])
        b.close()

    srv.shutdown()
    print('\n  ' + str(passed) + ' passed, ' + str(failed) + ' failed')
    return 1 if failed else 0


if __name__ == '__main__':
    sys.exit(main())
