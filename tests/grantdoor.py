"""The skin tool shuts after five wrong keys, like the keeper's other doors.

It bars the keeper for a quarter of an hour, so give it a keep of its own:
    npx wrangler dev --port 8790 --persist-to <an empty folder>
    CONQUEST_BASE=http://127.0.0.1:8790 python3 tests/grantdoor.py
"""
import json
import os
import sys
import urllib.error
import urllib.request

from playwright.sync_api import sync_playwright
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import quests as Q
KEY = os.environ.get('CONQUEST_ADMIN_KEY', 'a-key-for-the-tests')


def grant(who, key):
    req = urllib.request.Request(Q.BASE + '/api/admin/grant', method='POST',
                                 data=json.dumps({'name': who, 'skin': 'darkknight'}).encode(),
                                 headers={'Content-Type': 'application/json', 'X-Admin-Key': key})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return r.status
    except urllib.error.HTTPError as e:
        return e.code


with sync_playwright() as pw:
    br = pw.chromium.launch(args=['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader'])
    who = 'gD' + Q.S
    ctx, p = Q.player(br, who)
    Q.call(p, '/api/admin/claim', 'POST', {'key': KEY})
    if grant(who, KEY) != 200:
        print('  SKIP  this keep is not fresh: the key is not ours or the door is barred'); sys.exit(0)
    Q.check('four wrong keys are refused', [grant(who, 'guess') for _ in range(4)], [401] * 4)
    Q.check('a right one still opens it, and clears the count', grant(who, KEY), 200)
    Q.check('five wrong ones', [grant(who, 'guess') for _ in range(5)], [401] * 5)
    Q.check('and it is shut, even to the right key', grant(who, KEY), 429)
    Q.check('players are unaffected', Q.call(p, '/api/me')['code'], 200)
    br.close()
print('\n%d passed, %d failed' % (Q.passed, Q.failed)); sys.exit(1 if Q.failed else 0)
