"""Tactics takes one man, or the whole circle if you ask for it.

It used to take everyone standing in the circle, always. Moving one man is
the commoner order by far, and taking three when you wanted one cannot be
undone, so one man is the default now: the ring closes on whoever would be
taken, and you can see which before letting go. A second press on the card
arms it for the circle, and the cast spends that arming.

Also covers the tank, which answers an order to your own ground and
refuses one across the field -- true in the rules before this and worth a
test so it stays true.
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


def ground(page, x, z):
    """Where a point on the field lands on the screen."""
    return page.evaluate(
        "([x, z]) => { const v = document.getElementById('view');"
        " const r = v.getBoundingClientRect();"
        " const p = new THREE.Vector3(x, 0.5, z).project(__inner.camera);"
        " return [r.left + (p.x * 0.5 + 0.5) * r.width,"
        "         r.top + (-p.y * 0.5 + 0.5) * r.height]; }", [x, z])


def three_men(page):
    """Three of ours in the near lane, with a Tactics card to hand."""
    return page.evaluate(
        "() => { const G = __inner.G;"
        " G.phase = 'war'; G.you.gems = 40; G.you.wheat = 999;"
        " G.knights.length = 0;"
        " for (let i = 0; i < 3; i++) __inner.launchKnight('you', 0, false, false);"
        " const mine = G.knights.filter(k => k.side === 'you' && !k.dead);"
        " mine.forEach((k, i) => { k.x = __inner.LANE_X[0]; k.z = 4 + i * 0.7; });"
        " G.you.hand = ['tactics', 'tactics']; __inner.renderHand();"
        " return mine.map(k => ({ id: k.id, x: k.x, z: k.z })); }")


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

        # ---- the pick itself, away from any gesture ----
        men = three_men(page)
        at = (men[1]['x'], men[1]['z'])
        check('one man is taken where one man stands', page.evaluate(
            "([x, z]) => __inner.tacticPickOne('you', x, z).men.length", list(at)), 1)
        check('and the circle takes the lot', page.evaluate(
            "([x, z]) => __inner.tacticPick('you', x, z).men.length", list(at)) >= 3, True)
        check('nobody is taken from empty ground', page.evaluate(
            "([x, z]) => __inner.tacticPickOne('you', x, z).men.length",
            [men[1]['x'], men[1]['z'] - 9]), 0)
        check('and theirs are never ours to move', page.evaluate(
            "([x, z]) => __inner.tacticPickOne('foe', x, z).men.length", list(at)), 0)

        # ---- the gesture: a plain drag takes one ----
        men = three_men(page)
        page.wait_for_timeout(150)
        card = page.locator('.hand .card').first.bounding_box()
        cx, cy = card['x'] + card['width'] / 2, card['y'] + card['height'] / 2
        tx, ty = ground(page, men[1]['x'], men[1]['z'])
        page.mouse.move(cx, cy)
        page.mouse.down()
        page.mouse.move(tx, ty, steps=10)
        page.mouse.up()
        page.wait_for_timeout(300)
        check('dragging the card onto a man takes that man alone', page.evaluate(
            "() => __inner.tactic ? __inner.tactic.ids.length : 0"), 1)
        page.keyboard.press('Escape')
        page.wait_for_timeout(200)
        check('escape drops the order', page.evaluate("() => !!__inner.tactic"), False)

        # ---- a second press arms the circle ----
        men = three_men(page)
        page.wait_for_timeout(150)
        tx, ty = ground(page, men[1]['x'], men[1]['z'])
        page.mouse.move(cx, cy)
        page.mouse.down()
        page.mouse.up()
        page.wait_for_timeout(60)
        page.mouse.down()
        check('a second press arms it', page.evaluate("() => __inner.tacticArea"), True)
        page.mouse.move(tx, ty, steps=10)
        page.mouse.up()
        page.wait_for_timeout(300)
        # not an exact count: they are marching, so the spread moves
        check('an armed drag takes more than one', page.evaluate(
            "() => __inner.tactic ? __inner.tactic.ids.length : 0") > 1, True)

        # ---- and the order carries them a lane over ----
        taken = page.evaluate("() => __inner.tactic.ids.slice()")
        sx, sy = ground(page, page.evaluate("() => __inner.LANE_X[1]"), 4.5)
        page.mouse.move(sx, sy)
        page.mouse.down()
        page.mouse.up()
        page.wait_for_timeout(450)
        check('everyone taken went one lane over', page.evaluate(
            "(ids) => { const G = __inner.G;"
            " return G.knights.filter(k => ids.indexOf(k.id) >= 0)"
            " .every(k => k.lane === 1); }", taken), True)
        check('and the arming is spent, not sticky',
              page.evaluate("() => __inner.tacticArea"), False)

        # ---- the tank (item 13) ----
        check('a tank answers an order to your own ground', page.evaluate(
            "() => { const G = __inner.G;"
            " G.phase = 'war'; G.you.gems = 40; G.you.wheat = 999;"
            " G.knights.length = 0;"
            " __inner.launchKnight('you', 0, false, false, true);"
            " window.__tactic('you', 0, 'you', 1);"
            " const t = G.knights.find(k => k.isTank);"
            " return t ? t.lane : -1; }"), 1)
        check('and refuses one across the field', page.evaluate(
            "() => { const G = __inner.G; G.you.gems = 40;"
            " const t = G.knights.find(k => k.isTank); const was = t.lane;"
            " window.__tactic('you', t.lane, 'foe', was === 2 ? 1 : was + 1);"
            " return t.lane === was && t.side === 'you'; }"), True)

        # ---- a square with no room for him ----
        # The tank was refused inside the order, which is after it had been
        # paid for: two gems bought nothing and the board did not move.
        full = page.evaluate(
            "() => { const G = __inner.G;"
            " G.phase = 'war'; G.you.gems = 40; G.you.wheat = 999;"
            " G.knights.length = 0;"
            " for (let i = 0; i < __inner.R.capacity; i++)"
            "   __inner.launchKnight('you', 1, false, false, true);"
            " __inner.launchKnight('you', 0, false, false, true);"
            " const dest = __inner.slotOf('you', 1);"
            " const gems = G.you.gems;"
            " window.__tactic('you', 0, 'you', 1);"
            " const stray = G.knights.find(k => k.isTank && k.lane === 0);"
            " return { room: __inner.capLeft(dest), stayed: !!stray,"
            "          spent: gems - G.you.gems,"
            "          inLane1: G.knights.filter(k => k.isTank && k.lane === 1).length }; }")
        check('the square really was full', full['room'], 0)
        check('the tank stays where he is', full['stayed'], True)
        check('he does not squeeze in', full['inLane1'], 3)
        check('and the order costs nothing, having moved nobody', full['spent'], 0)

        # one of two tanks can still go if there is room for one
        pair = page.evaluate(
            "() => { const G = __inner.G;"
            " G.phase = 'war'; G.you.gems = 40; G.you.wheat = 999;"
            " G.knights.length = 0;"
            " for (let i = 0; i < __inner.R.capacity - 1; i++)"
            "   __inner.launchKnight('you', 1, false, false, true);"
            " __inner.launchKnight('you', 0, false, false, true);"
            " __inner.launchKnight('you', 0, false, false, true);"
            " const gems = G.you.gems;"
            " window.__tactic('you', 0, 'you', 1);"
            " return { moved: G.knights.filter(k => k.isTank && k.lane === 1).length,"
            "          left: G.knights.filter(k => k.isTank && k.lane === 0).length,"
            "          spent: gems - G.you.gems }; }")
        check('one goes where there is room for one', pair['moved'],
              page.evaluate('() => __inner.R.capacity'))
        check('the other stays behind', pair['left'], 1)
        check('and that order is paid for, having moved someone',
              pair['spent'] > 0, True)

        # the predicate the hand is shown is the one the order obeys
        check('what you are told is what happens', page.evaluate(
            "() => { const G = __inner.G;"
            " const t = G.knights.find(k => k.isTank && k.lane === 0);"
            " return __inner.tacticTakes(t, __inner.slotOf('you', 1)) === false"
            "     && __inner.tacticTakes(t, __inner.slotOf('foe', 1)) === false; }"), True)

        check('no errors', broke, [])
        b.close()

    print('\n' + str(passed) + ' passed, ' + str(failed) + ' failed')
    return 1 if failed else 0


if __name__ == '__main__':
    sys.exit(main())
