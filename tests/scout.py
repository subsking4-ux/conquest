"""The scout digs: send one card back, draw two.

A hand of five against a deck of fifty means the cards you need are mostly
somewhere you cannot reach. The scout is the shovel: play it, name another
card in hand, and that card goes to the bottom of the deck while two come
off the top -- its own replacement and one for the card sent back.

Sent to the bottom, never out of the game: a fifty-card deck that thinned
every time you dug would punish digging, which is the opposite of the
point. It costs a gold rather than a gem, so looking for a spell is paid
for out of the army.
"""
import sys

from playwright.sync_api import sync_playwright

BASE = 'http://127.0.0.1:8787'
passed = failed = 0


def check(what, got, want):
    global passed, failed
    ok = got == want
    passed, failed = passed + ok, failed + (not ok)
    print(('  PASS  ' if ok else '  FAIL  ') + what + ': ' + repr(got)
          + ('' if ok else ' (wanted ' + repr(want) + ')'))


def main():
    with sync_playwright() as pw:
        b = pw.chromium.launch(args=['--use-gl=angle', '--use-angle=swiftshader',
                                     '--enable-unsafe-swiftshader'])
        page = b.new_page()
        broke = []
        page.on('pageerror', lambda e: broke.append(str(e)[:160]))
        page.goto(BASE + '/?play=1')
        page.wait_for_function('() => window.__inner && window.__inner.G', timeout=30000)
        page.wait_for_timeout(800)

        # ---- the deck still holds together ----
        check('the standard muster is still fifty cards',
              page.evaluate('() => __inner.deckTotal(__inner.STANDARD)'),
              page.evaluate('() => __inner.DECK_SIZE'))
        check('the scout is in it',
              page.evaluate('() => __inner.STANDARD.scout') > 0, True)
        check('and can be built into a deck',
              page.evaluate("() => __inner.DECK_ORDER.includes('scout')"), True)
        check('it has a face to show',
              page.evaluate("() => !!__inner.CARD_FACE[__inner.CARD_ICON.scout]"), True)

        # ---- the effect ----
        dug = page.evaluate(
            "() => { const G = __inner.G; G.you.gold = 20;"
            " G.you.hand = ['scout', 'fireball', 'knight', 'farmer', 'mine'];"
            " G.you.deck = ['tank', 'plains', 'heal', 'arrows'];"
            " const gold = G.you.gold;"
            " __inner.playCard('you', 'scout', null, null, { discard: 'fireball' });"
            " return { hand: G.you.hand, deck: G.you.deck,"
            "          spent: Math.round(gold - G.you.gold) }; }")
        check('the hand is still five', len(dug['hand']), 5)
        check('the card sent back is gone from it', 'fireball' in dug['hand'], False)
        check('and waiting at the bottom of the deck', dug['deck'][-1], 'fireball')
        check('two came off the top', dug['hand'][-2:], ['tank', 'plains'])
        check('for one gold', dug['spent'], 1)

        # ---- what it will not do ----
        check('a scout alone cannot be cast', page.evaluate(
            "() => { const G = __inner.G; G.you.gold = 20; G.you.hand = ['scout'];"
            " return __inner.canPlay('you', 'scout', null); }"),
            'no other card to send back')
        check('nor can it without the gold', page.evaluate(
            "() => { const G = __inner.G; G.you.gold = 0;"
            " G.you.hand = ['scout', 'knight'];"
            " return __inner.canPlay('you', 'scout', null); }"), 'not enough gold')
        check('an empty deck costs nothing and loses nothing', page.evaluate(
            "() => { const G = __inner.G; G.you.gold = 20;"
            " G.you.hand = ['scout', 'knight']; G.you.deck = [];"
            " __inner.playCard('you', 'scout', null, null, { discard: 'knight' });"
            " return G.you.deck.concat(G.you.hand).sort().join(','); }"), 'knight')

        # ---- the gesture ----
        page.evaluate(
            "() => { const G = __inner.G; G.you.gold = 20;"
            " G.you.hand = ['scout', 'fireball', 'knight', 'farmer', 'mine'];"
            " G.you.deck = ['tank', 'plains', 'heal', 'arrows']; __inner.renderHand(); }")
        page.wait_for_timeout(250)
        sc = page.locator('.hand .card').nth(0).bounding_box()
        page.mouse.move(sc['x'] + sc['width'] / 2, sc['y'] + sc['height'] / 2)
        page.mouse.down()
        page.mouse.move(sc['x'] + sc['width'] / 2 + 40, sc['y'] - 60, steps=6)
        page.mouse.up()
        page.wait_for_timeout(300)
        check('letting go asks which card to send back', page.evaluate(
            "() => document.getElementById('hand').classList.contains('scouting')"), True)
        check('and nothing is spent yet', page.evaluate(
            "() => Math.floor(__inner.G.you.gold)") >= 19, True)

        fb = page.locator('.hand .card').nth(1).bounding_box()
        page.mouse.move(fb['x'] + fb['width'] / 2, fb['y'] + fb['height'] / 2)
        page.mouse.down()
        page.mouse.up()
        page.wait_for_timeout(500)
        done = page.evaluate(
            "() => ({ hand: __inner.G.you.hand,"
            " tail: __inner.G.you.deck.slice(-1)[0],"
            " waiting: document.getElementById('hand').classList.contains('scouting') }); ")
        check('naming a card finishes it', done['waiting'], False)
        check('that card went to the bottom', done['tail'], 'fireball')
        check('and the hand is five again', len(done['hand']), 5)

        # escape drops it
        page.evaluate(
            "() => { const G = __inner.G; G.you.gold = 20;"
            " G.you.hand = ['scout', 'knight', 'farmer', 'mine', 'plains'];"
            " __inner.renderHand(); }")
        page.wait_for_timeout(200)
        sc = page.locator('.hand .card').nth(0).bounding_box()
        page.mouse.move(sc['x'] + sc['width'] / 2, sc['y'] + sc['height'] / 2)
        page.mouse.down()
        page.mouse.move(sc['x'] + sc['width'] / 2 + 40, sc['y'] - 60, steps=6)
        page.mouse.up()
        page.wait_for_timeout(250)
        page.keyboard.press('Escape')
        page.wait_for_timeout(250)
        check('escape drops the order', page.evaluate(
            "() => document.getElementById('hand').classList.contains('scouting')"), False)
        check('with the scout still in hand', page.evaluate(
            "() => __inner.G.you.hand.includes('scout')"), True)

        # ---- the machine ----
        # A card it cannot use makes its hand a hand of four, which is how
        # the old gold-stall looked. It has to know what to do with this one.
        dig = page.evaluate(
            "() => { const a = __inner.G.ai;"
            " a.gold = 6; a.gems = 0;"
            " a.hand = ['scout', 'fireball', 'knight', 'farmer', 'miner'];"
            " a.deck = ['tank', 'plains', 'heal', 'arrows', 'knight'];"
            " const did = __inner.aiPlay();"
            " return { did, hand: a.hand, tail: a.deck.slice(-1)[0] }; }")
        check('the machine digs when a card is dead to it', dig['did'], True)
        check('it sends back the spell it cannot afford', dig['tail'], 'fireball')
        check('and it does not keep the scout in hand',
              'scout' in dig['hand'], False)

        check('it holds the scout when the gold is needed elsewhere', page.evaluate(
            "() => { const a = __inner.G.ai;"
            " a.gold = 1; a.gems = 0;"
            " a.hand = ['scout', 'fireball', 'knight', 'farmer', 'miner'];"
            " a.deck = ['tank', 'plains'];"
            " __inner.aiPlay();"
            " return a.hand.includes('scout'); }"), True)

        # ---- the two new cards arrive rather than simply being there ----
        # Two at once in a hand of five is easy to miss. They are dealt in,
        # briefly and without anything waiting on it.
        page.evaluate(
            "() => { const G = __inner.G; G.you.gold = 20;"
            " G.you.hand = ['scout', 'fireball', 'knight', 'farmer', 'mine'];"
            " G.you.deck = ['tank', 'plains', 'heal', 'arrows'];"
            " __inner.renderHand(); }")
        page.wait_for_timeout(250)
        page.evaluate("() => __inner.playCard('you', 'scout', null, null,"
                      " { discard: 'fireball' })")
        page.wait_for_timeout(40)
        dealt = page.evaluate(
            "() => [...document.querySelectorAll('.hand .card')].map(c =>"
            " ({ code: c.dataset.code, fresh: c.classList.contains('fresh'),"
            "    delay: c.style.animationDelay }))")
        check('the two that arrived are dealt in',
              [c['code'] for c in dealt if c['fresh']], ['tank', 'plains'])
        check('the cards you kept are not', len([c for c in dealt if c['fresh']]), 2)
        check('one after the other', [c['delay'] for c in dealt if c['fresh']],
              ['90ms', '200ms'])
        page.wait_for_timeout(600)
        check('and all of them settle', page.evaluate(
            "() => [...document.querySelectorAll('.hand .card')]"
            ".every(c => +getComputedStyle(c).opacity === 1)"), True)

        check('no errors', broke, [])
        b.close()

    print('\n' + str(passed) + ' passed, ' + str(failed) + ' failed')
    return 1 if failed else 0


if __name__ == '__main__':
    sys.exit(main())
