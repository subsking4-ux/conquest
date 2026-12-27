"""The machine brings a different muster each match, and says which.

Variance and replay pull in opposite directions, so the deck is chosen by
arithmetic on the seed rather than by a roll: a fresh match gets a fresh
seed and so a fresh opponent, while a replay handed the same seed meets the
same one. Nothing is drawn from the seeded stream to decide it, which is
what would put a replay a number out of step.

The cards were always listed at the end. The name was not, and three
unnamed lists of thirty-six are not something anyone tells apart.
"""
import collections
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
        page = b.new_context(viewport={'width': 1280, 'height': 820}).new_page()
        page.goto(BASE + '/?play=1')
        page.wait_for_function('() => window.__inner && window.__inner.G', timeout=30000)
        page.wait_for_timeout(700)

        decks = page.evaluate('() => __inner.AI_DECKS.map(d => d.name)')
        check('there is more than one muster to meet', len(decks) >= 3, True)

        # sixty fresh matches should meet all of them
        seen = collections.Counter(
            page.evaluate('() => { __inner.newGame(); return __inner.G.foeName; }')
            for _ in range(60))
        check('every muster turns up over sixty matches', sorted(seen) == sorted(decks), True)
        # and none of them should dominate: a third each, give or take
        check('none of them takes over', max(seen.values()) <= 40, True)

        # the same seed must still meet the same opponent, or a replay desyncs
        same = page.evaluate("""() => { const a = [];
            for (let i = 0; i < 4; i++) { __inner.newGame(12345); a.push(__inner.G.foeName); }
            return a; }""")
        check('one seed, one opponent, every time', len(set(same)), 1)
        check('and the seed picks it by arithmetic',
              page.evaluate("""() => [1, 2, 3].map(s => { __inner.newGame(s);
                  return __inner.G.foeName; })"""),
              [decks[1 % len(decks)], decks[2 % len(decks)], decks[3 % len(decks)]])

        # the way it plays belongs to the deck it brought
        check('its habits match its cards', page.evaluate("""() => {
            __inner.newGame(7); const G = __inner.G;
            const f = __inner.AI_DECKS.find(d => d.name === G.foeName);
            return !!f && G.aiWay === f.way && G.deckFoe === f.cards; }"""), True)

        # named at the end, with the cards that were already there
        page.evaluate("() => { __inner.newGame(2); __inner.endGame('you'); }")
        page.wait_for_timeout(600)
        theirs = page.evaluate(
            "() => document.querySelector('#over-decks .theirs').textContent")
        check('the end of the match names the muster',
              page.evaluate('() => __inner.G.foeName') in theirs, True)
        check('and still lists what was in it', 'knight' in theirs, True)

        # against a person there is no muster to name
        check('a person is named, not a muster', page.evaluate("""() => {
            __inner.newGame(2); __inner.NET.role = 'host'; __inner.NET.theirName = 'Sabbu';
            __inner.endGame('you');
            const t = document.querySelector('#over-decks .theirs').textContent;
            __inner.NET.role = 'solo'; __inner.NET.theirName = null;
            return t.startsWith('Sabbu') && !t.includes('pyre'); }"""), True)
        b.close()

    print('\n' + str(passed) + ' passed, ' + str(failed) + ' failed')
    return 1 if failed else 0


if __name__ == '__main__':
    sys.exit(main())
