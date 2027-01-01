"""At most twelve pieces of ground in a deck of sixty.

Ground is the quiet way to win. Every field laid is production that
compounds for the rest of the match, so a deck that is half ground
out-earns one that fights, and the fight is the game. Twelve is the
ceiling -- it was ten against a deck of fifty and moved with the deck,
so the share of a muster that may be ground is where it always was.

The standard muster sits exactly on it and every machine deck is at or
under it, which is the point: the limit describes the game as it was
already played rather than outlawing something that worked.

It binds everywhere a deck can come from -- the maker, an account saved
before the limit existed, and the deck a guest sends across the wire.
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


def nudge(page, card, sign, times):
    for _ in range(times):
        page.evaluate(
            "([card, sign]) => { const row = [...document.querySelectorAll('#deck-rows > *')]"
            " .find(r => r.textContent.trim().startsWith(card));"
            " const bs = [...row.querySelectorAll('button')];"
            " (sign === '+' ? bs[bs.length - 1] : bs[0]).click(); }", [card, sign])
        page.wait_for_timeout(60)


def state(page):
    # Text alone is not enough, and that is the whole lesson of this file.
    # Both lines once carried a modifier class called "over", which is also
    # the end-of-match scroll -- display:none until a match ends. So the
    # moment a deck went past a limit, the line saying by how much was
    # styled as a hidden overlay and disappeared, with the right words in
    # it the whole time. Every assertion here passed. Read the box too.
    return page.evaluate(
        "() => { const box = e => { const r = e.getBoundingClientRect();"
        "   return r.width > 1 && r.height > 1"
        "     && getComputedStyle(e).display !== 'none'"
        "     && getComputedStyle(e).visibility !== 'hidden'; };"
        " const s = document.getElementById('deck-sum'),"
        "       l = document.getElementById('deck-land');"
        " return { sum: s.textContent, land: l.textContent,"
        "   over: l.classList.contains('toomany'),"
        "   sumSeen: box(s), landSeen: box(l),"
        "   why: document.getElementById('deck-why').textContent,"
        "   canSave: !document.getElementById('deck-save').disabled }; }")


def try_save(page):
    """Press Save and report what the screen says about it."""
    page.evaluate("() => document.getElementById('deck-save').click()")
    page.wait_for_timeout(250)
    return page.evaluate("() => document.getElementById('deck-why').textContent")


def main():
    with sync_playwright() as pw:
        b = pw.chromium.launch(args=['--use-gl=angle', '--use-angle=swiftshader',
                                     '--enable-unsafe-swiftshader'])
        page = b.new_page()
        broke = []
        page.on('pageerror', lambda e: broke.append(str(e)[:160]))
        page.goto(BASE + '/')
        page.wait_for_function('() => window.__inner', timeout=30000)
        page.wait_for_timeout(600)

        # Nothing but the end-of-match scroll may wear .over. It is
        # display:none until a match ends, so anything else given the
        # class for its own reasons goes invisible -- which is how the
        # builder lost both of its counters and the board lost the date
        # on a closed season, all three with the right words in them.
        borrowed = page.evaluate(
            "() => [...document.querySelectorAll('.over')]"
            ".filter(e => e.id !== 'over')"
            ".map(e => e.tagName + '#' + e.id + '.' + e.className)")
        check('only the end-of-match scroll wears .over', borrowed, [])

        # ---- the rule, and who already obeys it ----
        check('twelve is the ceiling', page.evaluate('() => __inner.LAND_CAP'), 12)
        check('the standard muster sits exactly on it',
              page.evaluate('() => __inner.landTotal(__inner.STANDARD)'), 12)
        check('and is legal', page.evaluate('() => __inner.deckLegal(__inner.STANDARD)'), True)
        check('every muster the machine brings is within it', page.evaluate(
            "() => __inner.AI_DECKS.every(d => __inner.landTotal(d.cards)"
            " <= __inner.LAND_CAP && __inner.deckLegal(d.cards))"), True)

        # only ground counts toward it
        check('only ground counts', page.evaluate(
            "() => { const d = {}; d.plains = 5; d.mine = 4; d.barracks = 3;"
            " d.knight = 40; return __inner.landTotal(d); }"), 12)

        # ---- a full sixty is not enough on its own ----
        heavy = page.evaluate(
            "() => { const d = Object.assign({}, __inner.STANDARD);"
            " d.plains += 3; d.knight -= 3;"
            " return { total: __inner.deckTotal(d), land: __inner.landTotal(d),"
            "          legal: __inner.deckLegal(d) }; }")
        check('a deck can be the full sixty and still illegal', heavy['total'], 60)
        check('because of the ground in it', heavy['land'], 15)
        check('and it is refused', heavy['legal'], False)

        # ---- the maker says so while you build ----
        page.evaluate("() => { __inner.go('home'); __inner.showDecks(); }")
        page.wait_for_timeout(400)
        page.evaluate("() => [...document.querySelectorAll('#deckwrap button')]"
                      ".find(x => /build one/i.test(x.textContent)).click()")
        page.wait_for_timeout(500)

        at_start = state(page)
        check('the ground is counted from the first moment',
              at_start['land'], '12 of 12 lands')
        check('and a legal deck can be saved', at_start['canSave'], True)

        nudge(page, 'plains', '+', 3)
        nudge(page, 'knight', '-', 3)
        broken = state(page)
        check('going over is said plainly',
              broken['land'], '15 of 12 lands — 3 too many')
        check('and marked', broken['over'], True)
        check('and the ground line is actually on the screen',
              broken['landSeen'], True)
        check('and so is the count beside it', broken['sumSeen'], True)
        # The button stays live on purpose: a dead one explains nothing, and
        # the question a builder has at that moment is why.
        check('pressing save says why it will not',
              try_save(page), '3 lands too many — at most 12 in a deck')
        check('and it is not saved', page.evaluate(
            "() => __inner.landTotal(__inner.myDecks[0] ? __inner.myDecks[0].cards"
            " : __inner.STANDARD) <= __inner.LAND_CAP"), True)
        # fifty cards with too much ground must not also claim to be ready
        check('the screen does not call it ready', 'ready' in broken['sum'], False)

        nudge(page, 'plains', '-', 3)
        nudge(page, 'knight', '+', 3)
        mended = state(page)
        check('coming back under clears the complaint', mended['why'], '')
        check('and the warning goes', mended['over'], False)

        check('no errors', broke, [])
        b.close()

    print('\n' + str(passed) + ' passed, ' + str(failed) + ' failed')
    return 1 if failed else 0


if __name__ == '__main__':
    sys.exit(main())
