"""A skin that dresses more than one body.

A knight laid on barracks is a general, and one general in twenty is
Igris. Those are three sprites, and a skin that dressed only the knight
put a stock body on the field the moment the barracks a player paid for
finally paid off -- which the Dark Knight, a skin of one body, still
does. The samurai and elven sets dress all three.

What is worth holding down here is mostly plumbing, and one thing that
is not. The plumbing: that a set covers what it says, that every art key
it names has all four frames built, that wearing it changes what each of
the three bodies is drawn as, and that the barracks rule still promotes.

The thing that is not plumbing is the feet. A sprite can look right on
its own and stand five pixels off the ground once it is in a square --
the Dark Knight did exactly that -- so every texture is checked to have
ink in its bottom row, which is what the game anchors on.
"""

import sys

from playwright.sync_api import sync_playwright

BASE = 'http://127.0.0.1:8787'
SETS = ['samurai', 'elven']
BODIES = ['knight', 'general', 'igris']
FRAMES = ['_f', '_fa', '_b', '_ba']

passed = failed = 0


def check(what, got, want):
    global passed, failed
    ok = got == want
    passed, failed = passed + ok, failed + (not ok)
    print(('  PASS  ' if ok else '  FAIL  ') + what + ': ' + repr(got)
          + ('' if ok else '  (wanted ' + repr(want) + ')'))


# ink in the bottom row of a texture, which is where a figure's feet are
INK = """(key) => {
  const t = window.__inner.TEX[key];
  if (!t) return null;
  const img = t[0].image;
  const c = document.createElement('canvas');
  c.width = img.width; c.height = img.height;
  const x = c.getContext('2d');
  x.imageSmoothingEnabled = false;
  x.drawImage(img, 0, 0);
  const d = x.getImageData(0, 0, c.width, c.height).data;
  let bot = -1;
  for (let y = 0; y < c.height; y++)
    for (let px = 0; px < c.width; px++)
      if (d[(y * c.width + px) * 4 + 3] > 8) bot = y;
  return c.height - 1 - bot;          // rows of nothing below the figure
}"""

with sync_playwright() as pw:
    br = pw.chromium.launch(args=['--use-gl=angle', '--use-angle=swiftshader',
                                  '--enable-unsafe-swiftshader'])
    ctx = br.new_context(viewport={'width': 1100, 'height': 740})
    page = ctx.new_page()
    broke = []
    page.on('pageerror', lambda e: broke.append(str(e)[:160]))
    page.goto(BASE + '/?play=1&seed=3')
    page.wait_for_function('() => window.__inner && window.__inner.TEX', timeout=40000)
    page.wait_for_timeout(1400)

    print('what each set dresses')
    for name in SETS:
        check(name + ' covers all three bodies',
              page.evaluate("(n) => window.__inner.SKIN[n].dresses", name), BODIES)
    check('and a skin of one body still says so',
          page.evaluate("() => window.__inner.SKIN.darkknight.dresses"), None)
    check('which reads as the one body it names', page.evaluate(
        "() => { const I = window.__inner;"
        " return I.skinCovers ? I.skinCovers(I.SKIN.darkknight) : null; }"),
        ['knight'])

    print('\nevery frame is there, and standing on the ground')
    missing, floating = [], []
    for name in SETS:
        art = page.evaluate("(n) => window.__inner.SKIN[n].art", name)
        for body in BODIES:
            for fr in FRAMES:
                key = art[body] + fr
                gap = page.evaluate(INK, key)
                if gap is None:
                    missing.append(key)
                elif gap != 0:
                    floating.append([key, gap])
    check('no frame is missing', missing, [])
    check('and none of them floats', floating, [])
    # the stock bodies are the reference: if they ever stop touching the
    # bottom row then the check above is measuring the wrong thing
    stock = [[b + f, page.evaluate(INK, b + f)] for b in BODIES for f in FRAMES]
    check('the stock bodies sit on it too',
          [s for s in stock if s[1] != 0], [])

    print('\nno two frames are the same picture')
    # a re-export filed under the wrong name is the likeliest way a set
    # goes wrong, and it is invisible until somebody notices the general
    # and Igris are the same man. It happened in the archive these came
    # out of: the elven general and Igris arrived as one image twice.
    same = page.evaluate("""() => {
      const I = window.__inner, seen = {}, dup = [];
      for (const n of ['samurai', 'elven']) {
        const art = I.SKIN[n].art;
        for (const body of ['knight', 'general', 'igris'])
          for (const fr of ['_f', '_fa', '_b', '_ba']) {
            const src = I.UNIT_SRC[art[body] + fr];
            if (!src) continue;
            if (seen[src]) dup.push([seen[src], art[body] + fr]);
            else seen[src] = art[body] + fr;
          }
      }
      return dup; }""")
    check('every one of the twenty-four is its own picture', same, [])


    print('\nas broad as the men they stand beside')
    thin = page.evaluate("""() => { const I = window.__inner;
      // the legs: a skinned soldier once tapered to half a miner's base
      const legs = key => { const im = I.TEX[key][0].image, c = document.createElement('canvas');
        c.width = im.width; c.height = im.height; const x = c.getContext('2d'); x.drawImage(im, 0, 0);
        const y = Math.round(im.height * 31 / 37), d = x.getImageData(0, y, im.width, 1).data;
        let best = 0, run = 0; for (let i = 0; i < im.width; i++) { run = d[i * 4 + 3] > 40 ? run + 1 : 0; best = Math.max(best, run); }
        return best; };
      const miner = legs('miner_b'), out = [];
      for (const s of ['samurai', 'elven']) for (const b of ['', '_gen', '_ig'])
        if (legs(s + b + '_b') < miner * .75) out.push(s + b + ' ' + legs(s + b + '_b') + '/' + miner);
      return out; }""")
    check('none is thin at the legs', thin, [])
    slabs = page.evaluate("""() => { const I = window.__inner;
      // from behind, clear ground between the boots: as much as the knight's own
      const gap = key => { const im = I.TEX[key][0].image, c = document.createElement('canvas');
        c.width = im.width; c.height = im.height; const x = c.getContext('2d'); x.drawImage(im, 0, 0);
        const d = x.getImageData(0, im.height - 2, im.width, 1).data, runs = [];
        for (let i = 0, on = 0, from = 0; i <= im.width; i++) { const q = i < im.width && d[i * 4 + 3] > 40;
          if (q && !on) from = i; if (!q && on) runs.push([from, i]); on = q; }
        return runs[1][0] - runs[0][1]; };
      return ['elven', 'elven_gen', 'elven_ig'].filter(k => gap(k + '_b') < gap('knight_b')); }""")
    check('the elves do not stand on slabs', slabs, [])

    print('\nwearing one changes all three')
    for name in SETS:
        arts = page.evaluate("""(n) => {
            const I = window.__inner, G = I.G;
            for (const k of G.knights.slice()) I.dropVisual(k);
            G.knights.length = 0;
            I.WEAR.you = {knight: n, general: n, igris: n};
            const out = [];
            out.push(I.launchKnight('you', 0, false, false, false, false, false).art);
            out.push(I.launchKnight('you', 1, true,  false, false, false, false).art);
            out.push(I.launchKnight('you', 2, true,  true,  false, false, false).art);
            for (const k of G.knights.slice()) I.dropVisual(k);
            G.knights.length = 0; I.WEAR.you = {};
            return out; }""", name)
        want = page.evaluate("(n) => ['knight','general','igris']"
                             ".map(b => window.__inner.SKIN[n].art[b])", name)
        check(name + ' dresses knight, general and Igris', arts, want)

    print('\nand the barracks still promotes')
    # the rule itself, not the art: a knight laid on barracks is a general
    got = page.evaluate("""() => {
        const I = window.__inner, G = I.G;
        I.WEAR.you = {knight: 'samurai', general: 'samurai', igris: 'samurai'};
        const slot = G.slots.find(s => s.side === 'you');
        const was = slot.field;
        slot.field = 'barracks'; slot.units.length = 0;
        I.addCreature('you', slot, 'knight');
        const u = slot.units[slot.units.length - 1];
        const out = {general: !!u.isGeneral, art: u.art};
        slot.field = 'plains'; slot.units.length = 0;
        I.addCreature('you', slot, 'knight');
        const v = slot.units[slot.units.length - 1];
        out.onPlains = {general: !!v.isGeneral, art: v.art};
        slot.units.length = 0; slot.field = was; I.WEAR.you = {};
        return out; }""")
    check('a knight on barracks is a general', got['general'], True)
    check('and wears the set\'s general', got['art'], 'samurai_gen')
    check('a knight on plains is not', got['onPlains']['general'], False)
    check('and wears the set\'s knight', got['onPlains']['art'], 'samurai')

    print('\none set is in the way of another')
    clash = page.evaluate("""() => {
      const I = window.__inner;
      const covers = s => I.skinCovers(I.SKIN[s]);
      const meets = (a, b) => covers(a).some(k => covers(b).includes(k));
      return { setVsSet: meets('samurai', 'elven'),
               setVsOne: meets('samurai', 'darkknight'),
               oneVsSet: meets('darkknight', 'elven') }; }""")
    check('two sets clash', clash['setVsSet'], True)
    check('a set and a knight skin clash', clash['setVsOne'], True)
    check('and it reads the same the other way round', clash['oneVsSet'], True)

    print('\nand it crosses to the other player')
    # the handshake keeps a claim only for a body the skin really dresses
    kept = page.evaluate("""() => {
      const I = window.__inner;
      I.NET.receive([{ k: 'also', from: 'them', c: I.NET.code,
        b: { role: 'guest', mark: 'x', who: 'theirs',
             wear: { knight: 'samurai', general: 'samurai', igris: 'samurai',
                     tank: 'samurai', farmer: 'elven' } } }]);
      return I.WEAR.foe; }""")
    check('all three bodies of the set come across',
          [kept.get(b) for b in BODIES], ['samurai'] * 3)
    check('a body the set does not dress is dropped', 'tank' in kept, False)
    check('and so is one it was never worn on', 'farmer' in kept, False)

    check('nothing threw', broke, [])
    ctx.close()
    br.close()

print('\n%d passed, %d failed' % (passed, failed))
sys.exit(1 if failed else 0)
