"""The gallery spells a card out, and spells it out from the rules.

The terse line under each name was always built from R. The back of the
card is built from R too, in the same pass, so the two cannot drift apart
or drift from the game -- which is the whole reason the catalog is
generated rather than written down.

An entry is a flash card on every device now. It used to float its numbers
in a panel for anyone with a mouse and only turn over for a thumb, so this
suite checks the turn in both chairs.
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
        page = b.new_context(viewport={'width': 1440, 'height': 900}).new_page()
        broke = []
        page.on('pageerror', lambda e: broke.append(str(e)[:160]))
        page.goto(BASE + '/')
        page.wait_for_function('() => window.__inner', timeout=30000)
        page.wait_for_timeout(400)
        page.click('#home-info'); page.click('#info-gallery')
        page.wait_for_timeout(1300)

        check('every card has an entry',
              page.evaluate("() => document.querySelectorAll('.catalog .entry').length"),
              page.evaluate('() => __inner.DECK_ORDER.length'))
        check('and every entry has a panel',
              page.evaluate("() => document.querySelectorAll('.catalog .entry .tip').length"),
              page.evaluate('() => __inner.DECK_ORDER.length'))

        # ---- the card turns over, on a laptop too ----
        back = ("() => getComputedStyle("
                "document.querySelector('.catalog .entry .tip')).display")
        front = ("() => getComputedStyle("
                 "document.querySelector('.catalog .entry .say')).display")
        check('the numbers keep out of the way', page.evaluate(back), 'none')
        # a mouse resting on a card must not turn it: that was the old panel
        page.locator('.catalog .entry').first.hover()
        page.wait_for_timeout(400)
        check('and hovering alone does not turn it', page.evaluate(back), 'none')
        page.locator('.catalog .entry').first.click()
        page.wait_for_timeout(400)
        check('clicking turns it over', page.evaluate(back), 'block')
        check('and the description goes with it', page.evaluate(front), 'none')
        check('the numbers sit in the flow, not over the list',
              page.evaluate("() => getComputedStyle("
                            "document.querySelector('.catalog .entry .tip')).position"),
              'static')
        check('the hint reads the same on a laptop as on a phone',
              page.evaluate("() => document.querySelector('.catalog .entry .more')"
                            ".textContent"), 'turn it back')
        page.locator('.catalog .entry').first.click()
        page.wait_for_timeout(300)
        check('clicking again turns it back', page.evaluate(back), 'none')

        # numbers come from the rules, so changing a rule changes the words
        said = page.evaluate("() => __inner.plainly('knight').join(' ')")
        rules = page.evaluate("() => ({ hp: __inner.R.unit.knight.hp,"
                              " dmg: __inner.R.swingDmg, sec: __inner.R.swingSec,"
                              " cost: __inner.R.unit.knight.cost })")
        check('the knight states its health from the rules',
              str(rules['hp']) + ' health.' in said, True)
        check('its swing, with both numbers',
              'Swings for ' + str(rules['dmg']) + ' damage every '
              + str(rules['sec']) + ' seconds.' in said, True)
        check('and its cost', 'Costs ' + str(rules['cost']) + ' gold.' in said, True)

        # a tank's swing is its own, which is what the bar got wrong before
        check('a tank quotes its own interval, not the knight\'s',
              'every ' + str(page.evaluate('() => __inner.R.tankSwingSec')) + ' seconds.'
              in page.evaluate("() => __inner.plainly('tank').join(' ')"), True)

        # spell odds read as odds, reduced the way a person would say them
        fire = page.evaluate("() => __inner.plainly('fireball').join(' ')")
        check('fireball gives the knight his odds', '9 times in 10' in fire, True)
        check('and never says 90 times in 100', '90 times in 100' in fire, False)
        check('a worker simply dies to it', 'A worker dies.' in fire, True)
        land = page.evaluate("() => __inner.plainly('landslide').join(' ')")
        # Read from the rule rather than written down here: the point is that
        # stone is certain against armour, not what this week's figure is.
        # Hardcoding the number meant retuning the card broke the test for
        # saying exactly what it should have said.
        stone = page.evaluate("() => __inner.R.saves.landslide.knight")
        check('armour does not gamble with stone', stone['odds'], 0)
        check('and the panel quotes the rule',
              'A knight takes ' + str(stone['better']) + ' damage.' in land, True)

        # Both purses are drawn marks now, built from one base so they read
        # as a pair. The coin was a circle sized in em while the row it sat
        # in set a width in pixels, so beside the keep it came out an oval.
        check('costs in gold carry a coin',
              page.evaluate("() => document.querySelectorAll('.catalog .pr .coin').length") > 0,
              True)
        check('and costs in gems carry a lozenge',
              page.evaluate("() => document.querySelectorAll('.catalog .pr .gemmark').length") > 0,
              True)
        # Not the same size, on purpose: a diamond covers about half the box
        # a disc of equal width does, so at matching widths it reads as the
        # smaller mark. The gem's box is wider so the two come out level.
        pair = page.evaluate(
            "() => { const c = document.querySelector('.catalog .pr .coin')"
            ".getBoundingClientRect();"
            " const g = document.querySelector('.catalog .pr .gemmark')"
            ".getBoundingClientRect();"
            " return { coin: c.width, gem: g.width }; }")
        check('the gem is given the wider box of the two',
              pair['gem'] > pair['coin'], True)
        check('but not so much wider that it dwarfs the coin',
              pair['gem'] / pair['coin'] < 1.5, True)
        check('and no mark anywhere is squashed out of shape', page.evaluate(
            "() => [...document.querySelectorAll('.purse')].every(e => {"
            " const r = e.getBoundingClientRect();"
            " return r.width > 0 && Math.abs(r.width - r.height) < 0.5; })"), True)

        # Whatever scrolling the guide needs belongs to the window, not to a
        # box partway across it. Asserting that it scrolls at all was wrong:
        # moving the numbers behind the hover made the page short enough to
        # fit, and the test failed for the page getting better.
        # By the property, not by the geometry: a box with overflow visible
        # has a scrollHeight past its clientHeight and no scrollbar at all,
        # so comparing the two says nothing about who owns one.
        check('the inner box never takes the scrollbar',
              page.evaluate("() => getComputedStyle("
                            "document.querySelector('#view-gallery .guide')).overflowY"),
              'visible')
        check('the window is what scrolls when there is more than fits',
              page.evaluate("() => getComputedStyle("
                            "document.getElementById('view-gallery')).overflowY"), 'auto')

        # ---- a thumb has to be able to reach it ----
        # A div is not a control: iOS does not reliably fire click on one,
        # the panel floated below the fold for an entry near the foot of the
        # list, and the page gave no sign it could be tapped at all. All
        # three read, from the chair, as nothing happening.
        phone = page.context.browser.new_context(
            viewport={'width': 390, 'height': 844}, has_touch=True, is_mobile=True)
        tp = phone.new_page()
        tp.goto(BASE + '/')
        tp.wait_for_function('() => window.__inner', timeout=30000)
        tp.wait_for_timeout(400)
        tp.tap('#home-info'); tp.tap('#info-gallery')
        tp.wait_for_timeout(1200)

        check('the page says it can be turned over',
              tp.evaluate("() => document.querySelector('.catalog .entry .more').textContent"),
              'turn it over for the numbers')
        check('and the entry is a control, not a div',
              tp.evaluate("() => document.querySelector('.catalog .entry')"
                          ".getAttribute('role')"), 'button')

        # the last entry is the one that used to open below the fold
        tp.evaluate("() => { const e = document.querySelectorAll('.catalog .entry');"
                    " e[e.length - 1].scrollIntoView({ block: 'end' }); }")
        tp.wait_for_timeout(350)
        tp.tap('.catalog .entry:last-child')
        tp.wait_for_timeout(400)
        low = tp.evaluate(
            "() => { const e = document.querySelector('.catalog .entry:last-child');"
            " const t = e.querySelector('.tip'); const r = t.getBoundingClientRect();"
            " return { open: e.classList.contains('open'),"
            " inFlow: getComputedStyle(t).position === 'static',"
            " onScreen: r.top < innerHeight && r.bottom > 0 && r.height > 0 }; }")
        check('tapping the last entry opens it', low['open'], True)
        check('the numbers sit in the flow on a phone', low['inFlow'], True)
        check('so it cannot open below the fold', low['onScreen'], True)

        tp.tap('.catalog .entry:last-child')
        tp.wait_for_timeout(300)
        check('and tapping again closes it', tp.evaluate(
            "() => document.querySelectorAll('.catalog .entry.open').length"), 0)

        # a scroll that begins on an entry is a scroll, not a tap
        box = tp.locator('.catalog .entry').nth(1).bounding_box()
        tp.mouse.move(box['x'] + 40, box['y'] + 20)
        tp.mouse.down()
        tp.mouse.move(box['x'] + 40, box['y'] - 90, steps=6)
        tp.mouse.up()
        tp.wait_for_timeout(300)
        check('dragging the list does not open anything', tp.evaluate(
            "() => document.querySelectorAll('.catalog .entry.open').length"), 0)
        phone.close()

        check('no errors', broke, [])
        b.close()

    print('\n' + str(passed) + ' passed, ' + str(failed) + ' failed')
    return 1 if failed else 0


if __name__ == '__main__':
    sys.exit(main())
