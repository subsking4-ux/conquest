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


def live_men(page):
    """Where our men are right now. They are marching, so a position read a
    moment ago is a position they have already left -- which is how a tap
    meant for the second man landed on the first and took him back out."""
    return page.evaluate(
        "() => __inner.G.knights.filter(k => k.side === 'you' && !k.dead && !k.gone)"
        " .map(k => ({ id: k.id, x: k.x, z: k.z, lane: k.lane })).sort((a, b) => a.z - b.z)")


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

        # ---- the gesture: tap the card, tap the men, tap the square ----
        # Three taps and no drag. There is no circle any more either: what is
        # coming is shown by the men themselves lighting up, and an order
        # that cannot be carried out is thrown away with a popup rather than
        # left half-built for the player to unpick.
        men = three_men(page)
        page.wait_for_timeout(150)
        card = page.locator('.hand .card').first.bounding_box()
        cx, cy = card['x'] + card['width'] / 2, card['y'] + card['height'] / 2

        # a tap on the card, released over the hand, arms it
        page.mouse.move(cx, cy)
        page.mouse.down()
        page.mouse.up()
        page.wait_for_timeout(150)
        check('tapping the card arms it', page.evaluate("() => __inner.tacticArmed"), True)
        check('and nobody is picked yet', page.evaluate("() => __inner.tacticChosen.length"), 0)

        # tapping a man takes him into the order
        def tap_man(want=None):
            """Tap whichever of our men is furthest from the ones already
            picked, reading his place at the moment of the tap."""
            picked = page.evaluate("() => __inner.tacticChosen.slice()")
            here = live_men(page)
            if want == 'again':
                pool = [m for m in here if m['id'] in picked]
            else:
                pool = [m for m in here if m['id'] not in picked]
            if not pool:
                return None
            m = pool[0] if want == 'again' else pool[-1]
            gx, gy = ground(page, m['x'], m['z'])
            page.mouse.move(gx, gy)
            page.mouse.down()
            page.mouse.up()
            page.wait_for_timeout(150)
            return m['id']

        first = tap_man()
        check('tapping a man picks him', page.evaluate("() => __inner.tacticChosen.length"), 1)

        second = tap_man()
        check('and a second joins him', page.evaluate("() => __inner.tacticChosen.length"), 2)

        # tapping one again puts him back
        tap_man('again')
        check('tapping him again puts him back',
              page.evaluate("() => __inner.tacticChosen.length"), 1)
        tap_man()
        chosen = page.evaluate("() => __inner.tacticChosen.slice()")
        check('two are going', len(chosen), 2)

        # and a tap on the next lane sends exactly those. The card is no
        # longer dragged anywhere: every step of the order is a tap, and the
        # tap that lands on nothing of ours is the one that says where.
        gems = page.evaluate("() => __inner.G.you.gems")
        sx, sy = ground(page, page.evaluate("() => __inner.LANE_X[1]"), 4.5)
        page.mouse.move(sx, sy)
        page.mouse.down()
        page.mouse.up()
        page.wait_for_timeout(500)
        check('the men picked went one lane over', page.evaluate(
            "(ids) => { const G = __inner.G;"
            " return G.knights.filter(k => ids.indexOf(k.id) >= 0)"
            " .every(k => k.lane === 1); }", chosen), True)
        check('and the one left behind stayed', page.evaluate(
            "(ids) => { const G = __inner.G;"
            " return G.knights.filter(k => k.side === 'you' && !k.dead && !k.gone"
            " && ids.indexOf(k.id) < 0).every(k => k.lane === 0); }", chosen), True)
        check('it was paid for', page.evaluate("() => __inner.G.you.gems") < gems, True)
        check('and the arming is spent, not sticky',
              page.evaluate("() => __inner.tacticArmed"), False)
        check('with nobody left lit', page.evaluate("() => __inner.tacticChosen.length"), 0)

        # ---- dropping the order ----
        men = three_men(page)
        page.wait_for_timeout(150)
        page.mouse.move(cx, cy); page.mouse.down(); page.mouse.up()
        page.wait_for_timeout(120)
        m0 = live_men(page)[0]
        ax, ay = ground(page, m0['x'], m0['z'])
        page.mouse.move(ax, ay); page.mouse.down(); page.mouse.up()
        page.wait_for_timeout(120)
        check('armed with a man picked', page.evaluate(
            "() => __inner.tacticArmed && __inner.tacticChosen.length"), 1)
        page.keyboard.press('Escape')
        page.wait_for_timeout(200)
        check('escape drops the whole order', page.evaluate(
            "() => __inner.tacticArmed || __inner.tacticChosen.length"), 0)

        # a tap on the card while armed puts it away again
        page.mouse.move(cx, cy); page.mouse.down(); page.mouse.up()
        page.wait_for_timeout(120)
        check('armed again', page.evaluate("() => __inner.tacticArmed"), True)
        page.mouse.move(cx, cy); page.mouse.down(); page.mouse.up()
        page.wait_for_timeout(120)
        check('and tapping the card again disarms it',
              page.evaluate("() => __inner.tacticArmed"), False)

        # ---- the three ways to get it wrong ----
        # Each one ends the order outright: the card disarms, the men let go,
        # and the popup says so. Half-built orders are worse to correct than
        # to rebuild, and the player has to be told which it was.
        def popped():
            return page.evaluate(
                "() => { const e = document.getElementById('popup');"
                " return e && e.classList.contains('on') ? e.textContent : ''; }")

        def clear_popup():
            page.evaluate("() => document.getElementById('popup')"
                          ".classList.remove('on')")

        def arm():
            page.evaluate("() => __inner.armTactic(false)")
            clear_popup()
            page.wait_for_timeout(60)
            page.mouse.move(cx, cy); page.mouse.down(); page.mouse.up()
            page.wait_for_timeout(120)

        def tap_ground(wx, wz):
            gx, gy = ground(page, wx, wz)
            page.mouse.move(gx, gy); page.mouse.down(); page.mouse.up()
            page.wait_for_timeout(140)

        three_men(page)
        page.wait_for_timeout(150)
        lane1 = page.evaluate("() => __inner.LANE_X[1]")
        lane2 = page.evaluate("() => __inner.LANE_X[2]")
        lane0 = page.evaluate("() => __inner.LANE_X[0]")

        arm()
        tap_ground(lane1, 4.5)                      # a destination, nobody chosen
        check('no men at all is an invalid order', popped(), 'Invalid use of tactic')
        check('  and the order is thrown away',
              page.evaluate("() => __inner.tacticArmed"), False)

        arm()
        m0 = live_men(page)[0]
        tap_ground(m0['x'], m0['z'])
        tap_ground(lane2, 4.5)                      # two lanes over
        check('two lanes over is invalid', popped(), 'Invalid use of tactic')
        check('  and that order goes too',
              page.evaluate("() => __inner.tacticArmed"), False)

        arm()
        m0 = live_men(page)[0]
        tap_ground(m0['x'], m0['z'])
        tap_ground(lane0, 9.0)                      # nowhere, same lane
        check('the lane they are already in is invalid', popped(), 'Invalid use of tactic')

        # men from two lanes: put one of ours in the next lane and tap him
        page.evaluate("() => { const G = __inner.G; G.you.gems = 40;"
                      " const k = __inner.launchKnight('you', 1, false, false, false, false);"
                      " k.state = 'wait'; k.order = null; }")
        page.wait_for_timeout(150)
        arm()
        here = live_men(page)
        a = [m for m in here if m['lane'] == 0][0]
        b2 = [m for m in here if m['lane'] == 1][0]
        tap_ground(a['x'], a['z'])
        tap_ground(b2['x'], b2['z'])
        check('men from two lanes is invalid', popped(), 'Invalid use of tactic')
        check('  and nobody is left lit',
              page.evaluate("() => __inner.tacticChosen.length"), 0)

        # ---- three men at most ----
        page.evaluate("() => { const G = __inner.G; G.knights.length = 0;"
                      " G.you.gems = 40;"
                      " for (let i = 0; i < 4; i++) {"
                      "   const k = __inner.launchKnight('you', 0, false, false, false, false);"
                      "   k.state = 'wait'; k.order = null;"
                      "   k.x = __inner.LANE_X[0] + (i - 1.5) * 0.62; k.z = 4.2 + i * 1.5; } }")
        page.wait_for_timeout(200)
        arm()
        for m in live_men(page)[:4]:
            tap_ground(m['x'], m['z'])
        check('a fourth man is refused',
              page.evaluate("() => __inner.tacticChosen.length"), 3)
        check('  but the order survives it',
              page.evaluate("() => __inner.tacticArmed"), True)
        check('  with no popup, since nothing was wrong', popped(), '')

        # ---- the card is its own reset ----
        check('the card again clears the men', page.evaluate(
            "() => { const n = __inner.tacticChosen.length; return n; }") > 0, True)
        page.mouse.move(cx, cy); page.mouse.down(); page.mouse.up()
        page.wait_for_timeout(140)
        check('tapping it mid-order starts over',
              page.evaluate("() => __inner.tacticArmed || __inner.tacticChosen.length"), 0)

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

        # ---- a man crossing a square is in that square -----------------
        # Tactics sets a man's lane to the destination at once and then walks
        # the body across. For as long as that walk lasted, spells read the
        # lane rather than the body: he was listed in a square he had not
        # reached and missing from the one he was standing in, so a fireball
        # on the square he was crossing went straight through him. Ordering a
        # man sideways bought a few seconds nothing could touch, for free.
        print('\ncrossing a square')
        setup = """() => { const G = __game(), I = window.__inner;
            G.phase='war'; G.t=10; G.you.castle=99999; G.ai.castle=99999;
            G.you.wheat=9999; G.you.gold=99; G.you.gems=99;
            G.ai.hand.length=0; G.ai.deck.length=0; G.ai.gold=0; G.ai.gems=0;
            G.knights.length=0;
            for (const s of G.slots){ s.units.length=0; s.field='plains'; }
            I.launchKnight('you', 0, false, false, false, false, false);
            const k = G.knights[0];
            // send him across to the far lane, then stop him halfway: his
            // orders say lane 2, his body is over lane 1
            I.orderTactic([k], I.slotOf('you', 2));
            k.x = I.LANE_X[1];
            return {lane: k.lane, bodyOver: 1}; }"""
        page.evaluate(setup)
        check('his orders say the far lane', page.evaluate(
            "() => __game().knights[0].lane"), 2)
        check('his body is over the middle one', page.evaluate(
            "() => Math.round(__game().knights[0].x)"), 0)
        # the square he is standing in can see him
        check('the square he is crossing holds him', page.evaluate(
            "() => __inner.squareTargets(__inner.slotOf('you', 1))"
            "        .some(e => e.u === __game().knights[0])"), True)
        # and the one he has not reached cannot
        check('the square he has not reached does not', page.evaluate(
            "() => __inner.squareTargets(__inner.slotOf('you', 2))"
            "        .some(e => e.u === __game().knights[0])"), False)
        # and a spell thrown where he stands actually lands on him
        page.evaluate(setup)
        # hold on to the man himself: if the fireball kills him he is taken
        # out of the roster, and reading knights[0] afterwards finds whoever
        # is left, or nobody
        before = page.evaluate(
            """() => { const G = __game(), I = window.__inner;
                 const k = G.knights[0]; k.x = I.LANE_X[1];
                 window.__victim = k;
                 I.castSpell('you', 'fireball', I.slotOf('you', 1));
                 return k.hp; }""")
        page.wait_for_timeout(1200)
        after = page.evaluate(
            """() => { const k = window.__victim, G = __game();
                 return {hp: k.hp, dead: !!k.dead, gone: !!k.gone,
                         struck: !G.knights.includes(k)}; }""")
        check('a fireball on that square reaches him',
              after['dead'] or after['gone'] or after['struck']
              or after['hp'] < before, True)

        check('no errors', broke, [])
        b.close()

    print('\n' + str(passed) + ' passed, ' + str(failed) + ' failed')
    return 1 if failed else 0


if __name__ == '__main__':
    sys.exit(main())
