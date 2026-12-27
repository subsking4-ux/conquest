# Conquest

A lane-battler card game in HD-2D: pixel-art farmers, miners and knights
standing in a soft dusk 3D field. Three lanes a side, each a square you can
turn into plains, a mine or a barracks. Gold buys bodies, gems buy spells, and
wheat feeds everyone. After two minutes the wall drops and the knights charge.

Plays against an AI, or against another person over a shared room code.

## Running it

It is a static site. Serve the `public` folder with any web server:

    python3 -m http.server 8000 --directory public

then visit `http://localhost:8000`. Opening the file directly with `file://`
will not work, because the browser blocks the module and texture loads.

Nothing is fetched from anyone else: three.js and the fonts are served from
`vendor/`, so the page works offline and makes no third-party request.

## Layout

    public/index.html   the whole game, one file
    public/vendor/      three.js and the fonts, served from our own origin
    wrangler.jsonc      what Cloudflare deploys (only public/ is published)
    src/worker.js       the room two players talk through, and the file server
    public/sw.js        offline play; BUMP ITS VERSION when a cached file changes
    public/manifest.webmanifest   what the home screen reads

    tools/              build scripts
    tests/              the suites that keep it honest
    art/                sprite sheets, generated from index.html
    docs/               notes on how the thing is put together

## Building a single-file copy

    python3 tools/make_standalone.py

Writes `dist/Conquest.html`: the same game with three.js and the fonts folded
in, so it runs from a bare file with no server and no network.

## Tests

The suites drive a real browser against a real copy of the page, with a fake
clock so a match can be played out in a fraction of a second.

    pip install playwright && playwright install chromium
    python3 tests/reg.py        # the broad regression
    python3 tests/replay2.py    # determinism: a match must replay identically
    python3 tests/pvptank.py    # one of the two-browser suites

Every suite is standalone and prints its own pass count. The ones beginning
`pvp` open two browsers and pass messages between them by hand, so a match can
be played out without a server.

A few are worth knowing about:

- `reg.py` — the broad sweep. Must end `"errors": []`.
- `replay2.py` — a hand-played match and its replay must agree, 70/70.
- `texcheck.py` — every sprite texture has ink. Catches a sprite that silently
  failed to load, which no logic test can see.
- `clocks.py` — the starvation readouts against what actually happens.
- `rooms.py` — the whole room lifecycle, including leaving and re-hosting.

## Adding a card

See `docs/new-card.md`. A card is about twenty edits across rules, art,
combat, economy, AI, deck and network code, and missing one leaves it looking
finished but broken in a way that only shows up in a real match.


## Multiplayer

Static files are served by Cloudflare and never wake the Worker. Only
`/room/<code>` reaches `src/worker.js`, which upgrades it to a WebSocket held
by a Durable Object -- one per room code, anywhere in the world, so both
players reach the same one by naming it. The object relays what each player
says to the other and reads none of it.

The page prefers a room handed to it by `window.claude` when one exists, which
is how the nine PvP suites drive both sides by hand, and otherwise opens its
own socket. `tests/wsroom.py` is the only suite that uses a real one: it serves
the page and relays a room from one process, the same split the Worker makes,
and puts two real browsers through it.

Decks belong to an account, not to a browser (see below).


## On a phone

Open the site in Safari and use Share -> Add to Home Screen. It gets the
knight-helm icon, launches fullscreen with no address bar, and plays offline
against the AI. Multiplayer still needs signal, for obvious reasons.

The manifest asks for portrait. Android honours that; iOS ignores it, so the
landscape layout still has to work there, and it does.

`public/sw.js` is remembered by the browser long after the tab is closed, so
a careless change to it can serve a stale or broken game to someone who
cannot clear it. Three things stop that, none of which need remembering:

- The page is always fetched network-first, so a deploy lands as soon as
  there is signal; the stored copy is only a fallback.
- Nobody chooses the cache version. It is a hash of the files being cached.
  `python3 tools/stamp_sw.py` recomputes it, and `tests/pwa.py` fails if it
  was not run, naming the command.
- `public/_headers` and `updateViaCache:'none'` keep /sw.js itself out of
  every HTTP cache, so a bad worker can always be replaced by the next one.

`tests/pwa.py` also installs the worker, cuts the network and reloads.


## Screens

The page opens on home: Play, Decks, How to play. Play goes to the hub, which
asks who you are fighting and then which deck, and only then starts a match.
Quit, in the match bar, hangs up on anyone you were playing and returns home.

Each menu is an opaque sheet laid over the board rather than a swap of what is
on the page, so the board keeps its real size underneath and the renderer is
never handed a zero-sized box. The menus hold the simulation, which is why
every suite opens the page with **`?play=1`** -- it skips the menus and drops
straight into a running match. A held match never steps, and a test that
pumps one would hang.


## Accounts

Optional. Everything works signed out; an account adds two things — your
decks, and a record that is kept.

**Decks belong to the account, not the machine.** Signed out there are none:
the standard muster is all there is, and a deck built as a guest lasts as
long as the tab does. Signing out clears them from the browser. Decks used
to live in local storage, so the first sign-in after that change carries
anything still there up to the account and removes the local copy — changing
where decks live should not quietly destroy the ones somebody already built.

`src/vault.js` is a Durable Object with a SQLite table behind it, reached at
`/api`. One object holds every account: no database to create, no id to paste
into a config, no dashboard visit. It can move to D1 later without the page
noticing, because the page only ever speaks to `/api`.

**The raw password never leaves the browser.** The page stretches it with
PBKDF2 (150,000 rounds, salted from the username) and sends only the result;
the server stores a salted hash of *that*. Two reasons: we never hold the
thing people reuse elsewhere, and a Worker on the free plan gets 10 ms of CPU
per request, which is not enough to stretch a password properly at that end.
`tests/accounts.py` watches the wire and fails if the password appears in any
request.

Eight wrong guesses pauses an account for five minutes. Five wrong admin
keys bars the admin door for fifteen — the count is against the door, since
there is no username to count against, and while it is barred even the right
key is refused.

### Standings

`GET /api/standings` is public and drives the Standings screen: name, wins,
losses and rate, **against people only** — an AI record is farmable and says
nothing. Nothing private is in it.

`GET /api/admin/people` needs `X-Admin-Key` and gives everything: both
records, join date, how many decks, whether they are locked out. Never a
hash or a salt.

    curl https://<your-worker>/api/admin/people -H 'X-Admin-Key: <the key>'

### Seasons

The keeper's screen can clear one person's record, or end the season. Ending
one writes every record down under the season that is closing, wipes the
slate, and raises the number — so a season is a chapter, not a deletion, and
past ones stay in the `seasons` table. Both ask twice before acting.

Locally, put `ADMIN_KEY="..."` in a `.dev.vars` file — it is gitignored and
must stay that way.

A secret added in the dashboard does not reach a Worker that is already
running: the Vault object was built with the environment as it stood and
keeps it. Push anything to redeploy and it picks the secret up.

### The keeper's screen

**`/?keeper`** — not on any menu, useless without the key. Type the admin key
and it lists everyone: both records, join dates, deck counts, who is locked
out. It also resets a forgotten password: type a new one for them and it is
scrambled in the browser exactly as at sign-in, so the password itself never
travels, and all their sessions end.

The key goes in a header, never in the address — a query string ends up in
history, in logs, and in anything anyone ever pastes. It is held in a
variable while the screen is open and cleared on the way out.

Set `ADMIN_KEY` first: Cloudflare dashboard → the Worker → Settings →
Variables and Secrets → Add. **Choose Secret (encrypted), not plain text.**
A deploy never deletes a secret, but it does delete plain variables set in
the dashboard before applying the ones in `wrangler.jsonc` — which is how
the key vanished the first time it was set, minutes before a push.
`keep_vars: true` is in the config now as a second line of defence, but the
encrypted kind is the one to use. Without the key the endpoints answer 404
and there is no way in at all. The same thing by hand, if you prefer a terminal:

    curl https://<your-worker>/api/admin/people -H 'X-Admin-Key: <the key>'

### Seasons

The keeper's screen can clear one person's record, or end the season. Ending
one writes every record down under the season that is closing, wipes the
slate, and raises the number — so a season is a chapter, not a deletion, and
past ones stay in the `seasons` table. Both ask twice before acting.

### Running the server locally

    npx wrangler dev --port 8787

That runs `src/worker.js` and `src/vault.js` on the same runtime Cloudflare
uses, with a real Durable Object. `tests/accounts.py` needs it.

## Layout

Every screen is laid out for the shape it is opened on: a phone gets one
scrolling column, a laptop gets the width it has. The rule, the breakpoints
and the traps are in `docs/layout.md`; `tests/sizes.py` enforces it at four
window shapes.
