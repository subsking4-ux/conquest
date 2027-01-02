// Accounts: who people are, the decks they keep, and how they have done.
//
// Everything lives in one Durable Object with a SQLite table behind it. That
// is deliberate: it needs no database to be created, no id to be pasted into
// a config, and no dashboard visit. For a game played by a handful of people
// one object is ample, and it can be moved to D1 later without the page
// noticing, because the page only ever speaks to /api.
//
// ---- On passwords -------------------------------------------------------
// The raw password never leaves the browser. The page stretches it with
// PBKDF2 (150,000 rounds, salted from the username) and sends the result;
// this file treats that result as the secret and stores only a salted hash
// of it. Two reasons, in order of importance:
//
//   1. We never hold the thing people reuse elsewhere. Even in memory, even
//      for an instant, even if this code is later made to log its input.
//   2. A Worker on the free plan gets 10ms of CPU per request. Real password
//      stretching costs more than that, so doing it here would either break
//      under load or be weakened until it was decorative. The phone has CPU
//      to spare and only its owner's password to stretch.
//
// What this does NOT protect against is someone who can read the traffic --
// the stretched value is password-equivalent in transit. That is what HTTPS
// is for, and the site is HTTPS-only.

const ROUNDS = 1000;            // cheap second pass; the client did the work
const SESSION_DAYS = 60;
const NAME_OK = /^[A-Za-z0-9._-]{3,20}$/;
const TRIES_BEFORE_PAUSE = 8;
const PAUSE_MS = 5 * 60 * 1000;

const enc = new TextEncoder();
const b64 = buf => btoa(String.fromCharCode(...new Uint8Array(buf)));

async function stretch(secret, salt) {
  const key = await crypto.subtle.importKey('raw', enc.encode(secret), 'PBKDF2', false, ['deriveBits']);
  const bits = await crypto.subtle.deriveBits(
    { name: 'PBKDF2', hash: 'SHA-256', salt: enc.encode(salt), iterations: ROUNDS }, key, 256);
  return b64(bits);
}

async function sha(text) {
  return b64(await crypto.subtle.digest('SHA-256', enc.encode(text)));
}

// Compare without letting the time taken say how much of it matched.
function same(a, b) {
  if (typeof a !== 'string' || typeof b !== 'string' || a.length !== b.length) return false;
  let diff = 0;
  for (let i = 0; i < a.length; i++) diff |= a.charCodeAt(i) ^ b.charCodeAt(i);
  return diff === 0;
}

const token = () => b64(crypto.getRandomValues(new Uint8Array(24))).replace(/[+/=]/g, '');
const reply = (body, status = 200, headers = {}) =>
  new Response(JSON.stringify(body), {
    status, headers: { 'Content-Type': 'application/json', 'Cache-Control': 'no-store', ...headers }
  });

export class Vault {
  constructor(state, env) {
    this.state = state;
    this.env = env;
    this.sql = state.storage.sql;
    this.sql.exec(`CREATE TABLE IF NOT EXISTS people (
      lower  TEXT PRIMARY KEY,
      name   TEXT NOT NULL,
      salt   TEXT NOT NULL,
      hash   TEXT NOT NULL,
      made   INTEGER NOT NULL,
      decks  TEXT NOT NULL DEFAULT '[]',
      wins   INTEGER NOT NULL DEFAULT 0,
      losses INTEGER NOT NULL DEFAULT 0,
      pvpw   INTEGER NOT NULL DEFAULT 0,
      pvpl   INTEGER NOT NULL DEFAULT 0,
      fails  INTEGER NOT NULL DEFAULT 0,
      shut   INTEGER NOT NULL DEFAULT 0
    )`);
    // Only a hash of each session token is kept, so a copy of this table is
    // not a set of working keys.
    // What a person owns, and what of it they are wearing. Kept apart from
    // people rather than added to it: that table is made with CREATE TABLE
    // IF NOT EXISTS and has no migration path, so a new column there would
    // never appear on a database that already exists.
    this.sql.exec(`CREATE TABLE IF NOT EXISTS skins (
      lower TEXT NOT NULL,
      skin  TEXT NOT NULL,
      worn  INTEGER NOT NULL DEFAULT 0,
      given INTEGER NOT NULL,
      PRIMARY KEY (lower, skin)
    )`);
    // Ranked play, kept apart from the friendly kind. A match against a
    // friend is still counted, but only on your own page: the board is for
    // matches the keep itself paired, where neither side chose the other.
    this.sql.exec(`CREATE TABLE IF NOT EXISTS rated (
      lower  TEXT PRIMARY KEY,
      elo    INTEGER NOT NULL DEFAULT 1000,
      rw     INTEGER NOT NULL DEFAULT 0,
      rl     INTEGER NOT NULL DEFAULT 0,
      played INTEGER NOT NULL DEFAULT 0
    )`);
    this.sql.exec(`CREATE TABLE IF NOT EXISTS rankseasons (
      season INTEGER NOT NULL, name TEXT NOT NULL, ended INTEGER NOT NULL,
      elo INTEGER NOT NULL, rw INTEGER NOT NULL, rl INTEGER NOT NULL
    )`);
    // Who is waiting to be paired, and who was paired with whom. The second
    // is what makes a rated result worth anything: the keep made the pairing,
    // so it knows which two accounts may report that match, and it settles
    // the match once however many times it is told about it.
    this.sql.exec(`CREATE TABLE IF NOT EXISTS queue (
      lower TEXT PRIMARY KEY, since INTEGER NOT NULL, elo INTEGER NOT NULL
    )`);
    this.sql.exec(`CREATE TABLE IF NOT EXISTS bouts (
      room TEXT PRIMARY KEY, a TEXT NOT NULL, b TEXT NOT NULL,
      made INTEGER NOT NULL, season INTEGER NOT NULL,
      done INTEGER NOT NULL DEFAULT 0
    )`);
    this.sql.exec(`CREATE TABLE IF NOT EXISTS sessions (
      token TEXT PRIMARY KEY, lower TEXT NOT NULL, until INTEGER NOT NULL
    )`);
    // An account locks itself after enough wrong guesses; the admin door had
    // nothing of the kind, so a short key could simply be hammered at. This
    // counts against the door itself, there being no username to count
    // against.
    // What each season ended with. Zeroing the standings without keeping
    // this would make a season a deletion rather than a chapter, and the
    // numbers would be gone for good the first time one ended.
    this.sql.exec(`CREATE TABLE IF NOT EXISTS seasons (
      season INTEGER NOT NULL, name TEXT NOT NULL, ended INTEGER NOT NULL,
      wins INTEGER NOT NULL, losses INTEGER NOT NULL,
      pvpw INTEGER NOT NULL, pvpl INTEGER NOT NULL
    )`);
    // One row per finished match against the machine, naming the muster it
    // brought. Nothing reads this yet beyond the per-muster record below;
    // it exists because a machine that learns from real play cannot learn
    // from matches nobody wrote down, and the writing down has to start
    // before the learning, not with it.
    this.sql.exec(`CREATE TABLE IF NOT EXISTS matches (
      at INTEGER NOT NULL, lower TEXT NOT NULL, foe TEXT NOT NULL,
      won INTEGER NOT NULL, season INTEGER NOT NULL
    )`);
    this.sql.exec('CREATE INDEX IF NOT EXISTS matches_who ON matches (lower)');
    this.sql.exec(`CREATE TABLE IF NOT EXISTS settings (
      k TEXT PRIMARY KEY, v TEXT NOT NULL
    )`);
    this.sql.exec(`CREATE TABLE IF NOT EXISTS guard (
      what TEXT PRIMARY KEY, n INTEGER NOT NULL, until INTEGER NOT NULL
    )`);
    /* How far along each quest somebody is. One row per person per
       quest, counted up as results come in rather than read off the
       records at the end -- a season's end halves the standings and
       clears the rated columns, so anything read off those would go
       backwards the night a season turned over. These do not. */
    this.sql.exec(`CREATE TABLE IF NOT EXISTS questlog (
      lower TEXT NOT NULL, quest TEXT NOT NULL, n INTEGER NOT NULL DEFAULT 0,
      PRIMARY KEY (lower, quest)
    )`);
    /* And what they took when they finished. Recorded on its own rather
       than read back out of the skins they hold, because the keeper can
       hand a skin out too, and a gift is not a reward claimed. */
    this.sql.exec(`CREATE TABLE IF NOT EXISTS questprize (
      lower TEXT PRIMARY KEY, chose TEXT NOT NULL, at INTEGER NOT NULL
    )`);
    // Quests the keeper has called finished. Kept beside the counts and not
    // written over them, so the true tally survives and it can be undone.
    this.sql.exec(`CREATE TABLE IF NOT EXISTS questpass (
      lower TEXT PRIMARY KEY,
      at    INTEGER NOT NULL
    )`);
  }

  /* The three that are posted, and what each counts. The list lives here
     rather than in the page because the page is the one thing a person
     can edit: a quest that counts itself on the client is a quest anyone
     can finish in a console. */
  static QUESTS = [
    { id: 'machine', need: 3,  say: 'Play the machine three times' },
    { id: 'ranked',  need: 10, say: 'Play ten ranked bouts' },
    { id: 'rankwon', need: 5,  say: 'Win five ranked bouts' },
  ];

  // One more toward a quest. Silently does nothing for an unknown id, so
  // a counting call left behind by a removed quest cannot throw.
  bump(lower, quest) {
    if (!Vault.QUESTS.some(q => q.id === quest)) return;
    this.sql.exec(
      `INSERT INTO questlog (lower, quest, n) VALUES (?, ?, 1)
       ON CONFLICT (lower, quest) DO UPDATE SET n = n + 1`, lower, quest);
  }

  // Where somebody stands: every quest with its count, whether the lot is
  // done, and what they took if they have taken it.
  questsOf(lower) {
    const got = {};
    for (const r of this.sql.exec('SELECT quest, n FROM questlog WHERE lower = ?',
                                  lower).toArray()) got[r.quest] = r.n;
    const passed = !!this.sql.exec('SELECT 1 FROM questpass WHERE lower = ?', lower).toArray()[0];
    const list = Vault.QUESTS.map(q => ({
      id: q.id, say: q.say, need: q.need,
      // the true count, not one clipped to what was asked: clipping it
      // made an eleventh bout look exactly like the tenth, which is how
      // a test meant to prove a bout is not counted twice passed while
      // counting nothing at all
      n: got[q.id] || 0,
      done: passed || (got[q.id] || 0) >= q.need,
    }));
    const prize = this.sql.exec('SELECT chose FROM questprize WHERE lower = ?',
                                lower).toArray()[0];
    return { quests: list, all: list.every(q => q.done),
             chose: prize ? prize.chose : null };
  }

  // Returns a Response while the door is barred, and null while it is open.
  barred(what) {
    const row = this.sql.exec('SELECT * FROM guard WHERE what = ?', what).toArray()[0];
    if (row && row.until > Date.now()) {
      return reply({ bad: 'too many tries' }, 429,
                   { 'Retry-After': String(Math.ceil((row.until - Date.now()) / 1000)) });
    }
    return null;
  }

  wrongly(what) {
    const row = this.sql.exec('SELECT * FROM guard WHERE what = ?', what).toArray()[0];
    // A lock that has run out starts the count again. An unlocked row has
    // until = 0, which is also "in the past" -- reading it that way reset
    // the count on every wrong guess, so it could never reach five and the
    // door never shut. The `> 0` is the whole fix.
    const expired = row && row.until > 0 && row.until <= Date.now();
    const n = (expired ? 0 : (row ? row.n : 0)) + 1;
    // Five tries, then a quarter of an hour. Long enough that guessing is
    // hopeless, short enough that locking yourself out is an annoyance
    // rather than a disaster.
    const until = n >= 5 ? Date.now() + 15 * 60 * 1000 : 0;
    this.sql.exec('INSERT INTO guard (what, n, until) VALUES (?, ?, ?) ' +
                  'ON CONFLICT(what) DO UPDATE SET n = ?, until = ?', what, n, until, n, until);
  }

  rightly(what) { this.sql.exec('DELETE FROM guard WHERE what = ?', what); }

  // How this person has fared against each muster, best first.
  musters(lower) {
    return this.sql.exec(
      `SELECT foe, SUM(won) AS w, COUNT(*) - SUM(won) AS l FROM matches
        WHERE lower = ? GROUP BY foe ORDER BY foe ASC`, lower
    ).toArray().map(r => ({ name: r.foe, wins: r.w, losses: r.l }));
  }

  season() {
    const r = this.sql.exec("SELECT v FROM settings WHERE k = 'season'").toArray()[0];
    return r ? +r.v : 1;
  }

  // ---- the admin key -----------------------------------------------------
  // It was meant to be a Worker secret, but this Worker is deployed from a
  // repository by `wrangler deploy`, and that strips bindings the config
  // does not declare: the dashboard showed the secret encrypted and present
  // while the running code could see only ASSETS, ROOM and VAULT. Putting
  // the value in the config would mean putting it in source control, which
  // is worse. So the key lives here instead, beside the accounts it guards,
  // where no deploy can touch it -- and only ever as a hash of itself.
  //
  // An ADMIN_KEY binding, if one ever does arrive, still works and wins.
  // ── rated play ────────────────────────────────────────────────────
  // Everyone starts level. A new player's rating moves fast so it finds
  // roughly the right place in a handful of matches, then settles down so
  // one bad evening does not undo a season.
  rateOf(lower) {
    const r = this.sql.exec('SELECT * FROM rated WHERE lower = ?', lower).toArray()[0];
    if (r) return r;
    this.sql.exec('INSERT OR IGNORE INTO rated (lower) VALUES (?)', lower);
    return this.sql.exec('SELECT * FROM rated WHERE lower = ?', lower).toArray()[0];
  }

  // Beating somebody rated above you is worth more than beating somebody
  // below, which is the whole reason for doing it this way rather than a
  // flat number of points: it cannot be farmed off a weaker opponent.
  settle(room, winner, loser) {
    const w = this.rateOf(winner), l = this.rateOf(loser);
    const k = p => (p < 10 ? 40 : 24);
    const expected = 1 / (1 + Math.pow(10, (l.elo - w.elo) / 400));
    const wNew = Math.round(w.elo + k(w.played) * (1 - expected));
    const lNew = Math.round(l.elo + k(l.played) * (0 - (1 - expected)));
    this.sql.exec(
      'UPDATE rated SET elo = ?, rw = rw + 1, played = played + 1 WHERE lower = ?',
      wNew, winner);
    this.sql.exec(
      'UPDATE rated SET elo = ?, rl = rl + 1, played = played + 1 WHERE lower = ?',
      Math.max(100, lNew), loser);
    this.sql.exec('UPDATE bouts SET done = 1 WHERE room = ?', room);
    // Both of them played one; only one of them won it. Counted here, in
    // the one place a rated bout is ever settled, so neither side can
    // count a bout twice by reporting it twice -- the second report finds
    // it done and never reaches this.
    this.bump(winner, 'ranked');
    this.bump(loser, 'ranked');
    this.bump(winner, 'rankwon');
    return { you: wNew, them: Math.max(100, lNew) };
  }

  storedKey() {
    const r = this.sql.exec("SELECT v FROM settings WHERE k = 'adminkey'").toArray()[0];
    return r ? r.v : null;
  }

  async keyFits(request) {
    const given = request.headers.get('X-Admin-Key') || '';
    if (!given) return false;
    if (this.env.ADMIN_KEY) return same(given, this.env.ADMIN_KEY);
    const held = this.storedKey();
    if (!held) return false;
    const [salt, hash] = held.split(':');
    return same(await stretch(given, salt), hash);
  }

  row(lower) {
    return this.sql.exec('SELECT * FROM people WHERE lower = ?', lower).toArray()[0] || null;
  }

  async whoIs(request) {
    const raw = (request.headers.get('Cookie') || '')
      .split(';').map(s => s.trim()).find(s => s.startsWith('cq='));
    if (!raw) return null;
    const hit = this.sql.exec('SELECT lower, until FROM sessions WHERE token = ?',
                              await sha(raw.slice(3))).toArray()[0];
    if (!hit) return null;
    if (hit.until < Date.now()) {
      this.sql.exec('DELETE FROM sessions WHERE lower = ? AND until < ?', hit.lower, Date.now());
      return null;
    }
    return this.row(hit.lower);
  }

  async startSession(lower, https) {
    const t = token();
    const until = Date.now() + SESSION_DAYS * 86400000;
    this.sql.exec('INSERT INTO sessions (token, lower, until) VALUES (?, ?, ?)', await sha(t), lower, until);
    this.sql.exec('DELETE FROM sessions WHERE until < ?', Date.now());   // tidy as we go
    return 'cq=' + t + '; Path=/; HttpOnly; SameSite=Lax; Max-Age=' + SESSION_DAYS * 86400
         + (https ? '; Secure' : '');
  }

  // What the page is told about you. Never the hash, never the salt.
  seen(p) {
    let decks = [];
    try { decks = JSON.parse(p.decks); } catch (e) { }
    return {
      name: p.name, decks,
      record: { wins: p.wins, losses: p.losses, pvpWins: p.pvpw, pvpLosses: p.pvpl },
      musters: this.musters(p.lower),
      // the friendly record is yours to see; the rated one is also on the board
      rated: (r => ({ elo: r.elo, wins: r.rw, losses: r.rl, played: r.played }))(
        this.rateOf(p.lower)),
      skins: this.sql.exec(
        'SELECT skin, worn FROM skins WHERE lower = ? ORDER BY given', p.lower)
        .toArray().map(r => ({ skin: r.skin, worn: !!r.worn }))
    };
  }

  async fetch(request) {
    const url = new URL(request.url);
    const path = url.pathname.replace(/^\/api/, '');
    const https = url.protocol === 'https:';
    let body = {};
    if (request.method === 'POST' || request.method === 'PUT') {
      // An empty body is fine -- logout carries nothing. Only malformed JSON
      // is an error. Treating "empty" as "malformed" left logout returning
      // 400 and the session alive, which looks exactly like signing out.
      const text = await request.text();
      if (text) {
        try { body = JSON.parse(text); } catch (e) { return reply({ bad: 'that made no sense' }, 400); }
      }
    }
    const name = typeof body.name === 'string' ? body.name.trim() : '';
    const lower = name.toLowerCase();
    // A fixed-length base64 proof: 32 bytes as the page produces it.
    const proofOk = typeof body.proof === 'string' && body.proof.length >= 40 && body.proof.length <= 64;

    if (path === '/signup' && request.method === 'POST') {
      if (!NAME_OK.test(name)) {
        return reply({ bad: 'three to twenty letters, digits, dot, dash or underscore' }, 400);
      }
      if (!proofOk) return reply({ bad: 'that password did not arrive properly' }, 400);
      if (this.row(lower)) return reply({ bad: 'that name is taken' }, 409);
      const salt = token();
      this.sql.exec('INSERT INTO people (lower, name, salt, hash, made) VALUES (?, ?, ?, ?, ?)',
                    lower, name, salt, await stretch(body.proof, salt), Date.now());
      return reply({ you: this.seen(this.row(lower)) }, 200,
                   { 'Set-Cookie': await this.startSession(lower, https) });
    }

    if (path === '/login' && request.method === 'POST') {
      const p = this.row(lower);
      // The same answer either way: whether a name exists is not something a
      // stranger needs to be able to ask.
      const no = () => reply({ bad: 'no such name, or the wrong password' }, 401);
      if (!p || !proofOk) return no();
      if (p.shut > Date.now()) {
        return reply({ bad: 'too many tries \u2014 wait a few minutes' }, 429);
      }
      if (!same(await stretch(body.proof, p.salt), p.hash)) {
        const fails = p.fails + 1;
        if (fails >= TRIES_BEFORE_PAUSE) {
          this.sql.exec('UPDATE people SET fails = 0, shut = ? WHERE lower = ?', Date.now() + PAUSE_MS, lower);
        } else {
          this.sql.exec('UPDATE people SET fails = ? WHERE lower = ?', fails, lower);
        }
        return no();
      }
      this.sql.exec('UPDATE people SET fails = 0, shut = 0 WHERE lower = ?', lower);
      return reply({ you: this.seen(p) }, 200, { 'Set-Cookie': await this.startSession(lower, https) });
    }

    if (path === '/logout' && request.method === 'POST') {
      const raw = (request.headers.get('Cookie') || '')
        .split(';').map(s => s.trim()).find(s => s.startsWith('cq='));
      if (raw) this.sql.exec('DELETE FROM sessions WHERE token = ?', await sha(raw.slice(3)));
      return reply({ out: true }, 200,
                   { 'Set-Cookie': 'cq=; Path=/; HttpOnly; SameSite=Lax; Max-Age=0' + (https ? '; Secure' : '') });
    }

    const me = await this.whoIs(request);

    if (path === '/me') return reply({ you: me ? this.seen(me) : null });

    if (path === '/decks' && request.method === 'PUT') {
      if (!me) return reply({ bad: 'not signed in' }, 401);
      const decks = Array.isArray(body.decks) ? body.decks.slice(0, 3) : null;
      if (!decks) return reply({ bad: 'that is not a set of decks' }, 400);
      const text = JSON.stringify(decks);
      if (text.length > 20000) return reply({ bad: 'those decks are too big' }, 413);
      this.sql.exec('UPDATE people SET decks = ? WHERE lower = ?', text, me.lower);
      return reply({ saved: true });
    }

    // Which of the skins you own you are wearing. Only ones you own can be
    // set, so a page that asks to wear something it was never given is
    // simply refused rather than argued with.
    if (path === '/wear' && request.method === 'PUT') {
      if (!me) return reply({ bad: 'not signed in' }, 401);
      const want = Array.isArray(body.worn) ? body.worn.slice(0, 40) : null;
      if (!want) return reply({ bad: 'that is not a set of skins' }, 400);
      const owned = new Set(this.sql.exec(
        'SELECT skin FROM skins WHERE lower = ?', me.lower).toArray().map(r => r.skin));
      for (const id of want) {
        if (!owned.has(id)) return reply({ bad: 'that one is not yours' }, 403);
      }
      this.sql.exec('UPDATE skins SET worn = 0 WHERE lower = ?', me.lower);
      for (const id of want) {
        this.sql.exec('UPDATE skins SET worn = 1 WHERE lower = ? AND skin = ?',
                      me.lower, id);
      }
      return reply({ saved: true, skins: this.seen(this.row(me.lower)).skins });
    }

    // Granting one. Behind the keeper's key, because owning a skin is the
    // whole of what makes it worth anything.
    if (path === '/admin/grant' && request.method === 'POST') {
      // The same lock as the other keeper's doors. Without it this was the
      // one place the key could be guessed at for as long as anybody liked.
      const shut = this.barred('admin');
      if (shut) return shut;
      if (!await this.keyFits(request)) {
        if (this.storedKey() || this.env.ADMIN_KEY) this.wrongly('admin');
        return reply({ bad: 'no' }, 401);
      }
      this.rightly('admin');
      const who = String(body.name || '').toLowerCase();
      const skin = String(body.skin || '');
      if (!who || !skin) return reply({ bad: 'name and skin, please' }, 400);
      if (!this.row(who)) return reply({ bad: 'nobody by that name' }, 404);
      if (body.take) {
        this.sql.exec('DELETE FROM skins WHERE lower = ? AND skin = ?', who, skin);
        return reply({ taken: true });
      }
      this.sql.exec(
        'INSERT OR IGNORE INTO skins (lower, skin, worn, given) VALUES (?, ?, 0, ?)',
        who, skin, Date.now());
      return reply({ granted: true });
    }

    // ── the queue ──────────────────────────────────────────────────
    // Join, and either somebody is already waiting and the keep pairs you
    // both at once, or you wait. The pairing is made here, which is what
    // lets the keep know later which two accounts may report that match.
    if (path === '/queue' && request.method === 'POST') {
      if (!me) return reply({ bad: 'not signed in' }, 401);
      const now = Date.now();
      // anyone who stopped asking two minutes ago has gone
      this.sql.exec('DELETE FROM queue WHERE since < ?', now - 120000);
      const mine = this.sql.exec(
        'SELECT * FROM bouts WHERE done = 0 AND (a = ? OR b = ?) AND made > ? ' +
        'ORDER BY made DESC LIMIT 1', me.lower, me.lower, now - 300000).toArray()[0];
      if (mine) {
        const other = mine.a === me.lower ? mine.b : mine.a;
        const them = this.row(other);
        return reply({ room: mine.room, foe: them ? them.name : other,
                       foeElo: this.rateOf(other).elo,
                       host: mine.a === me.lower });
      }
      const waiting = this.sql.exec(
        'SELECT * FROM queue WHERE lower != ? ORDER BY since ASC LIMIT 1',
        me.lower).toArray()[0];
      if (!waiting) {
        this.sql.exec(
          'INSERT OR REPLACE INTO queue (lower, since, elo) VALUES (?, ?, ?)',
          me.lower, now, this.rateOf(me.lower).elo);
        return reply({ waiting: true });
      }
      // First come rather than closest rating: with a handful of people
      // online, waiting for a nearer match means waiting for nobody.
      this.sql.exec('DELETE FROM queue WHERE lower IN (?, ?)', me.lower, waiting.lower);
      const room = 'r' + Math.random().toString(36).slice(2, 10);
      this.sql.exec(
        'INSERT INTO bouts (room, a, b, made, season) VALUES (?, ?, ?, ?, ?)',
        room, waiting.lower, me.lower, now, this.season());
      const them = this.row(waiting.lower);
      return reply({ room, foe: them ? them.name : waiting.lower,
                     foeElo: waiting.elo, host: false });
    }

    if (path === '/queue' && request.method === 'DELETE') {
      if (!me) return reply({ bad: 'not signed in' }, 401);
      this.sql.exec('DELETE FROM queue WHERE lower = ?', me.lower);
      return reply({ left: true });
    }

    // The page reports its own result, so a determined person can pad their
    // own record. For a game between friends that is a fair trade against
    // the work of judging every match on the server.
    if (path === '/result' && request.method === 'POST') {
      if (!me) return reply({ bad: 'not signed in' }, 401);
      const col = body.pvp ? (body.won ? 'pvpw' : 'pvpl') : (body.won ? 'wins' : 'losses');
      this.sql.exec('UPDATE people SET ' + col + ' = ' + col + ' + 1 WHERE lower = ?', me.lower);
      // Against the machine, remember which muster it was. The name comes
      // from the client and is only ever shown back to the person it came
      // from, so it is held to a short plain string and nothing more.
      // a bout against the machine counts toward the first quest, win or
      // lose: it asks you to play three, not to win three
      if (!body.pvp) this.bump(me.lower, 'machine');
      const foe = typeof body.foe === 'string' ? body.foe.slice(0, 40) : '';
      if (!body.pvp && foe) {
        this.sql.exec('INSERT INTO matches (at, lower, foe, won, season) VALUES (?, ?, ?, ?, ?)',
                      Date.now(), me.lower, foe, body.won ? 1 : 0, this.season());
      }
      return reply({ record: this.seen(this.row(me.lower)).record,
                     musters: this.musters(me.lower) });
    }

    // A rated result. Only the two the keep paired may report it, and only
    // the first report counts: the other side reporting the same match
    // finds it settled and is told the standing rather than moving it
    // again. That is also what stops a lost match being reported as a win
    // by the loser -- whoever speaks first is believed, and both of them
    // were put there by the keep rather than by each other.
    if (path === '/rated' && request.method === 'POST') {
      if (!me) return reply({ bad: 'not signed in' }, 401);
      const room = String(body.room || '');
      const bout = this.sql.exec('SELECT * FROM bouts WHERE room = ?', room).toArray()[0];
      if (!bout) return reply({ bad: 'no such match' }, 404);
      if (bout.a !== me.lower && bout.b !== me.lower) {
        return reply({ bad: 'that was not your match' }, 403);
      }
      if (!bout.done) {
        const other = bout.a === me.lower ? bout.b : bout.a;
        if (body.won) this.settle(room, me.lower, other);
        else this.settle(room, other, me.lower);
      }
      const r = this.rateOf(me.lower);
      return reply({ settled: true,
                     rated: { elo: r.elo, wins: r.rw, losses: r.rl, played: r.played } });
    }

    // Where somebody stands on the quests.
    if (path === '/quests') {
      if (!me) return reply({ bad: 'not signed in' }, 401);
      return reply(this.questsOf(me.lower));
    }

    /* Taking the prize. Once, and only with every quest finished, and
       only one of the two on offer -- which is the whole point of the
       choice. The check is here and not in the page because the page
       belongs to the person reading it. */
    if (path === '/quests/claim' && request.method === 'POST') {
      if (!me) return reply({ bad: 'not signed in' }, 401);
      const want = String(body.skin || '');
      if (want !== 'samurai' && want !== 'elven') {
        return reply({ bad: 'that is not one of the two' }, 400);
      }
      const where = this.questsOf(me.lower);
      if (!where.all) return reply({ bad: 'the quests are not finished' }, 403);
      if (where.chose) {
        return reply({ bad: 'you have already taken the ' + where.chose }, 409);
      }
      this.sql.exec(
        'INSERT INTO questprize (lower, chose, at) VALUES (?, ?, ?)',
        me.lower, want, Date.now());
      this.sql.exec(
        'INSERT OR IGNORE INTO skins (lower, skin, worn, given) VALUES (?, ?, 0, ?)',
        me.lower, want, Date.now());
      return reply({ chose: want, skins: this.seen(this.row(me.lower)).skins });
    }

    // Has anybody taken the keys yet? The keeper's screen asks this so it
    // knows whether to offer the lock or the key.
    if (path === '/admin/state') {
      return reply({ claimed: !!(this.storedKey() || this.env.ADMIN_KEY) });
    }

    // Taking the keys, once, and only by the person whose account came
    // first. Letting anyone who found the address claim an unset key would
    // have left the door open to whoever arrived first, which is not a
    // thing to decide quietly: the oldest account is the one that stood the
    // site up, and tying the claim to it closes the window almost entirely.
    // Afterwards there is no way to change the key but to know it.
    if (path === '/admin/claim' && request.method === 'POST') {
      if (this.storedKey() || this.env.ADMIN_KEY) {
        return reply({ bad: 'the keys are already taken' }, 409);
      }
      const me = await this.whoIs(request);
      if (!me) return reply({ bad: 'sign in first \u2014 only the oldest account may take the keys' }, 401);
      const first = this.sql.exec('SELECT lower FROM people ORDER BY made ASC LIMIT 1').toArray()[0];
      if (!first || first.lower !== me.lower) {
        return reply({ bad: 'only the first account made on this site may take the keys' }, 403);
      }
      const want = typeof body.key === 'string' ? body.key : '';
      if (want.length < 8) return reply({ bad: 'eight characters at least' }, 400);
      const salt = token();
      this.sql.exec("INSERT INTO settings (k, v) VALUES ('adminkey', ?)",
                    salt + ':' + await stretch(want, salt));
      this.sql.exec("INSERT OR REPLACE INTO settings (k, v) VALUES ('claimedby', ?)",
                    me.name + ' on ' + new Date().toISOString().slice(0, 16));
      return reply({ claimed: true });
    }

    // The standings everyone can see. Only matches against people count --
    // a record against the machine is farmable and says nothing about who is
    // any good. Nothing private is here: a chosen name and a tally of games
    // other people were present for.
    if (path === '/standings') {
      // Which seasons there are to look at, so the board can offer them.
      // Only seasons that hold a match against a person: this board shows
      // nothing else, so offering an empty one is a dead end.
      // The board is rated play only. A match against a friend is still
      // counted and still shown on that person's own page, but it is not
      // standing: both sides chose each other, and anybody can choose an
      // opponent they beat.
      const past = this.sql.exec(
        `SELECT season, MAX(ended) AS ended FROM rankseasons
          GROUP BY season ORDER BY season DESC`
      ).toArray().map(s => ({ season: s.season,
                              ended: new Date(s.ended).toISOString().slice(0, 10) }));
      const asked = +(url.searchParams.get('season') || 0);
      const now = this.season();
      // A closed season is read from what was written down when it ended;
      // the running one from the live tallies.
      const rows = asked && asked !== now
        ? this.sql.exec(
            `SELECT name, elo, rw, rl FROM rankseasons
              WHERE season = ? ORDER BY elo DESC, rw DESC, name ASC LIMIT 100`,
            asked).toArray()
        : this.sql.exec(
            // This season's competitors, not everyone who ever played one.
            // A standing survives a season, softly pulled back toward the
            // middle, but a board of people who have not turned up is not a
            // board -- it is last season's, with the numbers rubbed out.
            `SELECT p.name AS name, r.elo AS elo, r.rw AS rw, r.rl AS rl
               FROM rated r JOIN people p ON p.lower = r.lower
              WHERE r.rw + r.rl > 0
              ORDER BY r.elo DESC, r.rw DESC, p.name ASC LIMIT 100`).toArray();
      return reply({
        season: asked && asked !== now ? asked : now,
        running: !asked || asked === now,
        past,
        standings: rows.map(r => ({
          name: r.name, wins: r.rw, losses: r.rl, elo: r.elo,
          rate: (r.rw + r.rl) ? Math.round(r.rw / (r.rw + r.rl) * 100) : 0
        }))
      });
    }

    // Everything, for whoever holds the key: both records, when they joined,
    // how many decks they keep. Never a hash, never a salt -- there is no
    // reason to move those and every reason not to.
    if (path === '/admin/people') {
      const shut = this.barred('admin');
      if (shut) return shut;
      if (!(await this.keyFits(request))) {
        if (!this.storedKey() && !this.env.ADMIN_KEY) {
          return reply({ bad: 'no admin key has been claimed yet' }, 404);
        }
        this.wrongly('admin');
        return reply({ bad: 'no' }, 403);
      }
      this.rightly('admin');
      const rows = this.sql.exec('SELECT * FROM people ORDER BY made ASC').toArray();
      const past = this.sql.exec(
        'SELECT season, COUNT(*) AS n, MAX(ended) AS ended FROM seasons GROUP BY season ORDER BY season'
      ).toArray();
      return reply({
        season: this.season(),
        past: past.map(s => ({ season: s.season, people: s.n,
                               ended: new Date(s.ended).toISOString().slice(0, 10) })),
        people: rows.map(r => {
          let decks = [];
          try { decks = JSON.parse(r.decks); } catch (e) { }
          const played = r.wins + r.losses, met = r.pvpw + r.pvpl;
          return {
            name: r.name, joined: new Date(r.made).toISOString().slice(0, 10),
            ai: { wins: r.wins, losses: r.losses,
                  rate: played ? Math.round(r.wins / played * 100) : null },
            people: { wins: r.pvpw, losses: r.pvpl,
                      rate: met ? Math.round(r.pvpw / met * 100) : null },
            decks: decks.filter(Boolean).length,
            lockedOut: r.shut > Date.now()
          };
        })
      });
    }

    // Call somebody's quests finished, or take that back. It opens the same
    // choice they would have earned and no more: they still pick one of the
    // two themselves, once. Taking it back leaves a prize already taken alone.
    if (path === '/admin/quests' && request.method === 'POST') {
      const shut = this.barred('admin');
      if (shut) return shut;
      if (!(await this.keyFits(request))) {
        if (!this.storedKey() && !this.env.ADMIN_KEY) {
          return reply({ bad: 'no admin key has been claimed yet' }, 404);
        }
        this.wrongly('admin');
        return reply({ bad: 'no' }, 403);
      }
      this.rightly('admin');
      const who = this.row(lower);
      if (!who) return reply({ bad: 'nobody by that name' }, 404);
      if (body.undo) this.sql.exec('DELETE FROM questpass WHERE lower = ?', lower);
      else this.sql.exec('INSERT OR IGNORE INTO questpass (lower, at) VALUES (?, ?)', lower, Date.now());
      const now = this.questsOf(lower);
      return reply({ name: who.name, all: now.all, chose: now.chose });
    }

    // Wipe one person's record. Their account, decks and password are
    // untouched -- this is for a record spoiled by testing, not a purge.
    if (path === '/admin/record' && request.method === 'POST') {
      const shut = this.barred('admin');
      if (shut) return shut;
      if (!(await this.keyFits(request))) {
        if (!this.storedKey() && !this.env.ADMIN_KEY) {
          return reply({ bad: 'no admin key has been claimed yet' }, 404);
        }
        this.wrongly('admin');
        return reply({ bad: 'no' }, 403);
      }
      this.rightly('admin');
      const who = this.row(lower);
      if (!who) return reply({ bad: 'no such name' }, 404);
      this.sql.exec('UPDATE people SET wins = 0, losses = 0, pvpw = 0, pvpl = 0 WHERE lower = ?', lower);
      return reply({ cleared: who.name });
    }

    // End the season: everyone's record is written down under the season
    // that is closing, then the slate is wiped and the number goes up. The
    // old figures are kept, so a season is a chapter and not a deletion.
    if (path === '/admin/season' && request.method === 'POST') {
      const shut = this.barred('admin');
      if (shut) return shut;
      if (!(await this.keyFits(request))) {
        if (!this.storedKey() && !this.env.ADMIN_KEY) {
          return reply({ bad: 'no admin key has been claimed yet' }, 404);
        }
        this.wrongly('admin');
        return reply({ bad: 'no' }, 403);
      }
      this.rightly('admin');
      const now = this.season(), when = Date.now();
      const rows = this.sql.exec(
        'SELECT name, wins, losses, pvpw, pvpl FROM people WHERE wins+losses+pvpw+pvpl > 0').toArray();
      for (const r of rows) {
        this.sql.exec(`INSERT INTO seasons (season, name, ended, wins, losses, pvpw, pvpl)
                       VALUES (?, ?, ?, ?, ?, ?, ?)`,
                      now, r.name, when, r.wins, r.losses, r.pvpw, r.pvpl);
      }
      this.sql.exec('UPDATE people SET wins = 0, losses = 0, pvpw = 0, pvpl = 0');
      // Rated play is written down the same way, then pulled halfway back
      // toward where everyone started. A season should begin with the board
      // open again without throwing away what was learned about who is good.
      const rank = this.sql.exec(
        `SELECT p.name AS name, r.* FROM rated r JOIN people p ON p.lower = r.lower
          WHERE r.rw + r.rl > 0`).toArray();
      for (const r of rank) {
        this.sql.exec(
          `INSERT INTO rankseasons (season, name, ended, elo, rw, rl)
           VALUES (?, ?, ?, ?, ?, ?)`, now, r.name, when, r.elo, r.rw, r.rl);
      }
      this.sql.exec('UPDATE rated SET elo = 1000 + (elo - 1000) / 2, rw = 0, rl = 0');
      this.sql.exec('DELETE FROM queue');
      this.sql.exec("INSERT OR REPLACE INTO settings (k, v) VALUES ('season', ?)", String(now + 1));
      return reply({ ended: now, kept: rows.length, season: now + 1 });
    }

    // Start the count again at one. The ladder is left exactly as it
    // stands -- every rating, every rated win and loss -- and only the
    // record of seasons gone by is dropped, along with the number that
    // says which one this is. For a game whose seasons were a counter
    // ticking up while nobody was looking: it is season one now, and it
    // says so, and there is nothing behind it to look at.
    //
    // It clears no account's own tally and no rating. Ending a season is
    // the other button, and still the one that archives and resets.
    if (path === '/admin/firstseason' && request.method === 'POST') {
      const shut = this.barred('admin');
      if (shut) return shut;
      if (!(await this.keyFits(request))) {
        if (!this.storedKey() && !this.env.ADMIN_KEY) {
          return reply({ bad: 'no admin key has been claimed yet' }, 404);
        }
        this.wrongly('admin');
        return reply({ bad: 'no' }, 403);
      }
      this.rightly('admin');
      const was = this.season();
      const dropped = this.sql.exec('SELECT COUNT(*) AS n FROM rankseasons')
        .toArray()[0].n + this.sql.exec('SELECT COUNT(*) AS n FROM seasons')
        .toArray()[0].n;
      this.sql.exec('DELETE FROM rankseasons');
      this.sql.exec('DELETE FROM seasons');
      // A bout carries the season it was fought in, and a finished one is
      // of no further use; an unfinished one would be settled under a
      // number that no longer exists.
      this.sql.exec('DELETE FROM bouts');
      this.sql.exec('DELETE FROM queue');
      this.sql.exec("INSERT OR REPLACE INTO settings (k, v) VALUES ('season', '1')");
      const standing = this.sql.exec(
        'SELECT COUNT(*) AS n FROM rated WHERE rw + rl > 0').toArray()[0].n;
      return reply({ season: 1, was, dropped, standing });
    }

    // The way back in for someone who has forgotten theirs. Off unless an
    // ADMIN_KEY secret has been set on the Worker; there is no other path.
    if (path === '/admin/reset' && request.method === 'POST') {
      const shut = this.barred('admin');
      if (shut) return shut;
      if (!(await this.keyFits(request))) {
        if (!this.storedKey() && !this.env.ADMIN_KEY) {
          return reply({ bad: 'no admin key has been claimed yet' }, 404);
        }
        this.wrongly('admin');
        return reply({ bad: 'no' }, 403);
      }
      this.rightly('admin');
      const p = this.row(lower);
      if (!p) return reply({ bad: 'no such name' }, 404);
      if (!proofOk) return reply({ bad: 'that password did not arrive properly' }, 400);
      const salt = token();
      this.sql.exec('UPDATE people SET salt = ?, hash = ?, fails = 0, shut = 0 WHERE lower = ?',
                    salt, await stretch(body.proof, salt), lower);
      this.sql.exec('DELETE FROM sessions WHERE lower = ?', lower);   // old sessions die with it
      return reply({ reset: p.name });
    }

    return reply({ bad: 'no such thing here' }, 404);
  }
}
