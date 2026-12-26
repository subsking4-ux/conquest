---
name: "conquest-new-card"
description: "Add or change a playable card in the Conquest lane-battler (game.html): the spec to collect, every place in the file that must change, the traps that silently break a card, and the tests that prove it works."
---

# Adding a card to Conquest

Conquest is one self-contained file, `game.html` (~300 KB). A card is not one edit;
it is about twenty, spread across rules, art, combat, economy, AI, deck and
network code. Miss one and the card looks finished but is broken in a way that
only shows up in a real match. This is the map.

## 1. Collect the spec before writing anything

Ask for whatever the person has not already given. Use `AskUserQuestion` when
several are open at once; otherwise just ask in a line.

**Always needed**
- name, and gold or gem cost
- is it a creature (a body on the field) or a spell (an effect)?
- HP, damage per swing, swing interval
- where it may be placed: own slots only, either side, a castle
- food: meals per minute (the default is one; a heavy unit may eat more)

**Needed when it is not an ordinary marching body**
- does it cross to the enemy half, or hold its own ground?
- if it holds ground, how far may it range, and does it return to its post?
- does it count against a square's three, like every other creature?
- can Tactics move it, and may Tactics send it across the field?
- what do Fireball, Arrow Rain, Landslide and a boar charge do to it?

**Decide and state rather than ask, unless the person cares**
- spell saves: give an armoured body the general's rows and let its HP do the
  differentiating; a soft body gets the worker's rows
- whether it goes in `STANDARD`. If it does, the AI **must** be taught to play
  it (see the traps).

If the person supplies sprites, they are four frames: front idle, front attack,
back idle, back attack. Any size works (the loader fits them), but 44x36 RGBA
with hard two-level alpha goes in untouched and is the house format.

## 2. Every place in `game.html` that changes

Work through these in order. `grep -n` for the anchor in brackets.

**Rules and identity**
1. `R.unit.<name>` - `{ cost, hp }`  [`knight:  { cost: 2, hp: 5 }`]
2. `R.<name>Dmg`, `R.<name>SwingSec`, `R.<name>EatSec` if it differs from the default
3. `CARD.<name>` - `{ kind:'creature', name, pay:'gold', cost:R.unit.<name>.cost }`
4. `dmgOf` and `swingSecOf` - add a branch; these are read at the castle too
5. `mealSecOf` - add a branch if it eats at a different rate
6. `rankOf` - **add a branch or spells will treat it as a worker and delete it**

**What spells and boars do to it**
7. `R.saves` - a row in each of the three spell tables, keyed by the new rank
8. `BOAR_CHARGE` - a row keyed by the new rank

**Art**
9. `UNIT_SRC` - four base64 frames named `<name>_f`, `_fa`, `_b`, `_ba`
10. `CARD_FACE.<name>` - a 32x32 base64 card face
11. `CARD_ICON` - `<name>:'<name>'`
12. `attachVisual` - `u.art` must resolve to `<name>`

**Spawning and placement**
13. `launchKnight` - a flag parameter, and `R.unit[...]` picks the right spec.
    Make the other variant flags false when the new one is set.
14. `playCard` - how the card resolves when paid for
15. `canPlay` - placement legality. A creature obeys `capLeft(slot) > 0`.
16. `capLeft` - **if the unit lives loose in `G.knights` rather than in
    `slot.units`, capacity will not see it.** Count it explicitly, as `tanksIn` does.

**Behaviour**
17. `combatTick` - the movement branch, inserted after the `k.order` block and
    before the gate-battering test. End it with `continue`.
18. `orderTactic` - whether Tactics may move it, and where to

**The AI**
19. `aiPlay` - teach it when to play the card, and pick a slot with room

**Decks**
20. `DECK_ORDER` - add the code, or it can never be dealt or built into a deck
21. `STANDARD` - only if it belongs in the base 36; keep the total at exactly 36

**Across the wire**
22. `snapshot()` - carry the flag and any station index on the knight record
23. `applySnapshot()` - restore them
24. `mirrorSnap` - swap sides if the field is side-dependent

**Tests**
25. `window.__inner` - export anything a test needs. Top-level `const`s are not
    reachable from Playwright otherwise, and this is the single most common
    reason a test fails for no real reason.

## 3. Traps that cost real time

- **A card the AI cannot play is a dead card.** If it is in `STANDARD` and
  `aiPlay` has no branch for it, the AI holds it forever, its hand is
  effectively four cards, and gold piles up. This is the same shape as the
  historic gold-stall bug.
- **`rankOf` falls through to `'worker'`.** A worker is killed outright by
  Fireball. An armoured unit with no rank branch evaporates.
- **Only three files per lane.** `k.col` wraps `% 3`, so a fourth stationary
  body in a lane sits exactly inside the first. Marching men self-separate
  (they hold station 1.35 behind a man in their own file); stationary ones do
  not. Give them distinct stations, as `tankStation`/`tankPost` do.
- **The host validates, the guest does not.** `applyPlay` checks
  `p.hand.includes(m.code)`. A guest playing a card its dealt deck never held
  is correctly refused - so a PvP test must give the guest a deck that really
  contains the card, via `useDeck`.
- **Replay determinism.** Never consume `rng()` on a path that a replay does
  not also take. Run `/tmp/replay2.py`; it must stay 70/70.
- **`FX` one-shots must be events.** Anything drawn at the moment of an action
  needs a `note(...)` in the `FX` facade and a case in `playEvents`, or the
  watching player sees nothing. Effects carrying two positions (a fireball has
  origin and target) need **both** flipped in `mirrorSnap`.

## 4. Test harness

Tests are Playwright against a local copy. `game.html` keeps the CDN URL for
three.js; the served copy rewrites it:

```bash
cp game.html /tmp/tserve/index.html
sed -i 's#https://cdnjs.cloudflare.com/ajax/libs/three.js/r128/three.min.js#three.min.js#' /tmp/tserve/index.html
```

Launch with `--use-gl=angle --use-angle=swiftshader --enable-unsafe-swiftshader`.
Install the fake clock with `add_init_script` **before** `goto`; `window.__pump(n)`
then drives n frames of 50 ms.

**Traps in the harness itself** - each of these has produced a false failure:
- Marching knights used as filler will take the enemy keep and **end the
  match**, freezing the sim. Set `G.ai.castle = 99999` or use workers.
- The AI keeps playing during a test. Silence it with
  `G.ai.gold=0; G.ai.gems=0; G.ai.hand.length=0; G.ai.deck.length=0;`
- In PvP, pumping only the host makes the guest look dropped and the host
  **holds the match**. Tick both sides and flush messages each way.
- A unit with no wheat starves mid-test. Set `G.you.wheat` high unless
  starvation is the thing under test.
- Draining `G.deaths` to count effects: read and clear every tick, do not
  sample, or you will race the animation.

## 5. Prove it before publishing

Write a suite for the new card covering: stats as specified; placement legality
including the capacity cap; its movement rule in both directions; what spells do
to it; its appetite as counted by every readout; Tactics; the AI playing it;
and the same again in PvP from both chairs.

Then the standing suites, all of which must stay green:

```
/tmp/reg.py          -> "errors": []
/tmp/replay2.py      -> identical states: 70/70
/tmp/pvp.py          -> all pass
python3 make_standalone.py && /tmp/offline.py   -> no blocked requests, no errors
```

Look at the result with a screenshot before saying it works. Several bugs this
file has had - a sprite 6 px off its feet, a bar left of its keep, fifteen
tanks rendering as nine - were invisible to every assertion and obvious in a
picture.

Publish with `mcp__claude-artifacts__publish_files` over the current
`base_version`, which `get_artifact` returns.