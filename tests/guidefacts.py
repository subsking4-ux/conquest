"""The written guide has to agree with the rules.

The card panels generate themselves out of R, so they cannot drift. The
prose above them is hand-written, and it did drift: it said all three
fields were free when barracks cost a gold, it described Tactics as
picking up every man when it takes one, and it had nothing at all about
the five-minute limit, the draw, the ten-land cap or the scout.

So the figures in the prose are checked against the rules here. The prose
spells its numbers out, which is right for prose, so the check spells the
rules' numbers out too and looks for those words. Change DECK_SIZE and
this fails until the sentence that says "fifty" is seen to.
"""
import sys

from playwright.sync_api import sync_playwright

BASE = 'http://127.0.0.1:8787'
passed = failed = 0

WORDS = {1: 'one', 2: 'two', 3: 'three', 4: 'four', 5: 'five', 6: 'six',
         7: 'seven', 8: 'eight', 9: 'nine', 10: 'ten', 11: 'eleven',
         12: 'twelve', 20: 'twenty', 30: 'thirty', 40: 'forty', 50: 'fifty',
         60: 'sixty'}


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
        page.goto(BASE + '/')
        page.wait_for_function('() => window.__inner', timeout=30000)
        page.wait_for_timeout(500)
        page.click('#home-guide')
        page.wait_for_timeout(1300)

        # the prose only, with the generated card panels taken out
        prose = page.evaluate(
            # the catalogue lives in the card gallery now; the strip stays
            # so this reads the same whichever side of that move it runs on
            "() => { const g = document.querySelector('.guide').cloneNode(true);"
            " for (const e of g.querySelectorAll('.catalog')) e.remove();"
            " return g.innerText.replace(/\\s+/g, ' '); }").lower()
        rules = page.evaluate(
            "() => ({ castleHP: __inner.R.castleHP, wallMin: __inner.R.wallSec / 60,"
            " matchMin: __inner.R.matchSec / 60, capacity: __inner.R.capacity,"
            " deck: __inner.DECK_SIZE, landCap: __inner.LAND_CAP,"
            " gold: Math.round(__inner.R.goldPerSec * 60),"
            " gems: __inner.R.castleGemsPerMin, eat: __inner.R.eatPerMin,"
            " knight: __inner.R.swingDmg, general: __inner.R.generalDmg,"
            " tank: __inner.R.tankDmg, swing: __inner.R.swingSec,"
            " tankSwing: __inner.R.tankSwingSec,"
            " barracks: __inner.CARD.barracks.cost,"
            " plains: __inner.CARD.plains.cost, mine: __inner.CARD.mine.cost,"
            " warpMult: __inner.R.warpMult, warpSec: __inner.R.warpSec,"
            " slideWorker: __inner.R.saves.landslide.worker.odds,"
            " slideArmour: __inner.R.saves.landslide.knight.better,"
            " energize: __inner.CARD.timewarp.name,"
            " takes: __inner.R.traitorTakes })")

        def says(what, text):
            check(what, text in prose, True)

        # how long a match is, and how it can end
        says('the keep\'s health', str(rules['castleHP']))
        says('how long the wall holds', WORDS[int(rules['wallMin'])] + ' minutes')
        says('how long a match lasts', WORDS[int(rules['matchMin'])] + ' minutes')
        says('that level keeps draw', 'draw')

        # the deck, and what may be in it
        says('the size of a deck', WORDS[rules['deck']])
        says('the cap on lands', WORDS[rules['landCap']])
        says('that lands are what is capped', 'lands')
        says('the scout', 'scout')

        # the purses
        says('what gold comes in at', str(rules['gold']) + ' a minute')
        says('what gems come in at', str(rules['gems']) + ' a minute')

        # the board
        says('how many stand in a slot', WORDS[rules['capacity']])

        # fighting
        says('what a knight deals', str(rules['knight']) + ' every '
             + str(rules['swing']) + ' seconds')
        says('what a general deals', 'a general ' + str(rules['general']))
        says('what a tank deals', 'tank ' + str(rules['tank']) + ' every '
             + str(rules['tankSwing']))

        # fields: the one that costs, and the two that do not
        check('barracks is the field you pay for', rules['barracks'] > 0, True)
        says('that barracks cost something', 'barracks cost a gold')
        check('plains and a mine are free',
              rules['plains'] == 0 and rules['mine'] == 0, True)
        says('and the prose says so', 'cost nothing')
        # the old sentence said all three were free, which was simply untrue
        check('no sweeping claim that fields are free',
              'barracks are free' in prose, False)

        # tactics is three taps now: the card, the men, the square
        says('that tactics is tapped, not dropped', 'tap the card to arm it')
        says('and that the men are tapped too', 'tap up to three men')
        says('and the square after them', 'tap the square they are going to')
        check('it no longer tells you to drag the card',
              'drag the card to the lane' in prose, False)
        says('that three is the cap', 'up to three men')
        says('that one lane is the rule', 'the same lane')
        says('that a bad order is thrown away', 'the order is thrown away')
        says('and that the card restarts it', 'starts it over')
        says('and that they come from one lane', 'same lane')

        # the two spells that need a field under them, named by what they do
        says('landslide by name', 'landslide')
        says('energize by name', rules['energize'])
        says('that both want ground', 'need ground under them')
        check('landslide buries half the workers it catches',
              rules['slideWorker'], 0.5)
        says('and the prose says half', 'buries half the workers')
        check('armour takes two rather than being buried',
              rules['slideArmour'], 2)
        says('and the prose says two', 'armoured takes two')
        check('energize doubles', rules['warpMult'], 2)
        says('and the prose says twice', 'twice')
        check('energize runs a minute', rules['warpSec'], 60)
        says('and the prose says a minute', 'for a minute')

        # the traitor, and the dual price no other card has
        says('the traitor', 'traitor')
        # The mage opens both purses too, so the claim is narrower now: among
        # spells it is the traitor, among creatures it is the mage.
        check('it is the only spell paid from both purses', page.evaluate(
            "() => __inner.DECK_ORDER.filter(k => { const c = __inner.CARD[k],"
            " q = __inner.priceOf(c); return c.kind === 'spell' && q.gold && q.gems; })"),
            ['traitor'])
        says('the mage', 'a mage is the one answer')
        says('that he stands behind the square', 'behind a square')
        says('that a spell breaks on him', 'breaks on')
        says('and that stone is the way through', 'stone is the way through')
        says('and the prose says both purses', 'both purses')
        check('it takes two', rules['takes'], 2)
        says('and the prose says two desert', 'two of their cards desert')
        says('that the pick is random', 'at random')
        says('that the cards are burned', 'burned')
        # the distinction worth teaching: every played card is spent and gone
        # too, so what sets these apart is being lost before they could be used
        says('and that the loss is of unspent cards', 'unspent')

        check('no errors', broke, [])
        b.close()

    print('\n' + str(passed) + ' passed, ' + str(failed) + ' failed')
    return 1 if failed else 0


if __name__ == '__main__':
    sys.exit(main())
