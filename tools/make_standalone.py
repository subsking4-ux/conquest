"""Fold Conquest into one file you can open with no server and no network.

The repository already serves three.js and the fonts from its own vendor
folder, so this only has to inline what the page links to. The game logic is
copied byte for byte, so the download can never drift from the site.
"""
import base64, pathlib, re, sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
page = (ROOT / 'public' / 'index.html').read_text()

three = (ROOT / 'public' / 'vendor' / 'three.min.js').read_text()
tag = '<script src="vendor/three.min.js"></script>'
assert tag in page, 'three.js tag not found'
page = page.replace(tag, '<script>\n' + three + '\n</script>')

for wt in (400, 500):
    b64 = base64.b64encode((ROOT / 'public' / 'vendor' / 'fonts' / f'dm-mono-{wt}.woff2').read_bytes()).decode()
    page = page.replace(f'url(vendor/fonts/dm-mono-{wt}.woff2)',
                        f'url(data:font/woff2;base64,{b64})')

for bad in ('vendor/', 'cdnjs', 'googleapis', 'gstatic'):
    assert bad not in page, f'{bad} still referenced'

out = ROOT / 'dist' / 'Conquest.html'
out.parent.mkdir(exist_ok=True)
out.write_text(page)
print(f'wrote {out.relative_to(ROOT)}  {len(page)//1024} KB')
