# Lay a page out for the shape it is opened on

A phone is not a narrow laptop and a laptop is not a big phone. Every screen
in Conquest is built twice: once for a tall narrow window and once for a wide
one. Neither is the "real" layout with the other as a fallback.

This is a standing rule, not a preference for one page. It applies to any
page or piece of interface added from here on.

## The two shapes

```css
/* phone: one column, it scrolls */
@media (max-width: 900px), (max-height: 600px) { … }

/* laptop: the width is there, use it */
@media (min-width: 900px) and (min-height: 600px) { … }
```

Height matters as well as width. A laptop in a short window (a browser with
three toolbars, a phone on its side) is closer to a phone than to a desktop,
which is why the phone rule fires on either a narrow width or a short height.

## What each shape wants

**Phone.** One column, about 350 px of usable width. Content stacks in reading
order. Long lists scroll inside their own box so the heading stays put.
Anything draggable needs `touch-action: none`, or Safari reads the drag as a
scroll. Respect `env(safe-area-inset-*)`; use `dvh`, never `vh`, because the
address bar moves.

**Laptop.** Give the screen the width it has. A screen with one short form
stays a centred column — widening a password box helps nobody. A screen
carrying real content goes side by side instead of stacking, so the reader is
not scrolling past empty space to reach a button. The Keeper is the worked
example: a roll of accounts on the left, the tools on the right, nothing
below the fold.

The question to ask is not "how wide should this be" but **"what is below the
fold that need not be"**.

## Scrollbars

A box that scrolls gets the game's scrollbar, not the operating system's:

```css
scrollbar-width: thin;
scrollbar-color: rgba(255,255,255,.17) transparent;
```

plus the `::-webkit-scrollbar` rules beside it in `index.html`. A native grey
Windows scrollbar down the middle of a parchment screen is the single most
noticeable way a page looks unfinished.

## Where the rules live

`public/index.html` has **two** `<style>` blocks. The first is fonts only.
Every layout rule goes in the last one, before the final `</style>`. A media
block added to the first one silently does nothing — this has cost an hour
more than once.

Class names in this file are shared across the game. Before adding one, grep
for it: `.back`, `.roll` and `.one` have each already collided with something
and produced a baffling visual bug.

## Proving it

`tests/sizes.py` opens every screen at four shapes — phone portrait, phone
landscape, and two laptops — and fails if content runs off the side, if the
page scrolls sideways, if a button lands out of reach, if a laptop is served
a phone's narrow column, or if a script errors at one size and not another.

Run it after any layout change:

```bash
python3 tests/sizes.py        # needs wrangler dev on :8787
```

It does not judge whether a screen looks good. Take a screenshot at 1920 and
at 390 and look at it — several layout bugs here were invisible to every
assertion and obvious in a picture.
