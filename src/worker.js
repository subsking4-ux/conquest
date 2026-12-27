// The room two players talk through, and the server that hands out the game.
//
// Static files are served straight from ./public by Cloudflare and never reach
// this code. Only /room/<code> does, and it is upgraded to a WebSocket held
// open by a Durable Object -- one object per room code, anywhere in the world,
// so both players reach the same one by naming it.

export { Vault } from './vault.js';

// Everything a player sends is relayed to everyone else in the same room and
// to nobody outside it. The object reads none of it: the game's own messages
// carry their sender and kind, and both ends run the same code.
export class Room {
  constructor(state) {
    this.state = state;
  }

  async fetch(request) {
    if (request.headers.get('Upgrade') !== 'websocket') {
      return new Response('this address is a room; open it with a websocket', { status: 426 });
    }

    const pair = new WebSocketPair();

    // Hibernation: the runtime holds the socket open while this object sleeps
    // and wakes it only when a message actually arrives. A match that sits
    // paused costs nothing, which is what keeps this inside the free tier.
    this.state.acceptWebSocket(pair[1]);

    return new Response(null, { status: 101, webSocket: pair[0] });
  }

  webSocketMessage(from, message) {
    for (const other of this.state.getWebSockets()) {
      if (other === from) continue;              // their own words coming back
      try { other.send(message); } catch (err) { /* already going away */ }
    }
  }

  webSocketClose(ws, code) {
    // 1006 is "closed without a handshake" and may not be sent back.
    try { ws.close(code === 1006 ? 1000 : code, 'left the room'); } catch (err) { }
  }

  webSocketError(ws) {
    try { ws.close(1011, 'socket error'); } catch (err) { }
  }
}

// A room code is the player's own word, so it is checked rather than trusted:
// only letters, digits, hyphen and underscore, and never long enough to be
// used as a sink for something else.
const ROOM_PATH = /^\/room\/([A-Za-z0-9_-]{1,40})$/;

export default {
  async fetch(request, env) {
    const path = new URL(request.url).pathname;

    // The service worker must never be answered from a cache. It is the only
    // way out of a bad one: the browser escapes it by fetching a different
    // /sw.js and seeing different bytes. public/_headers asks for this too,
    // but there are reports of those rules being skipped over on Workers, and
    // this is not a thing to find out about afterwards -- a header set here
    // is set, because the response is built here.
    if (path === '/sw.js') {
      const file = await env.ASSETS.fetch(request);
      const headers = new Headers(file.headers);
      headers.set('Cache-Control', 'no-cache, max-age=0, must-revalidate');
      return new Response(file.body, { status: file.status, headers });
    }

    // Accounts, decks and records. One object holds them all.
    if (path.startsWith('/api/')) {
      return env.VAULT.get(env.VAULT.idFromName('vault')).fetch(request);
    }

    const match = ROOM_PATH.exec(path);
    if (!match) return env.ASSETS.fetch(request);

    const room = env.ROOM.get(env.ROOM.idFromName(match[1]));
    return room.fetch(request);
  }
};
