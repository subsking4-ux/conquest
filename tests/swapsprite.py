import os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
SITE = os.path.join(ROOT, 'public')
import threading, http.server, functools, socketserver, base64, io, re, pathlib, shutil
from PIL import Image
from playwright.sync_api import sync_playwright

src = pathlib.Path(os.path.join(SITE, 'index.html')).read_text()
base = Image.open('/mnt/user-data/uploads/dff3830f-image.png').convert('RGBA')   # 44x36 front idle
def b64(im):
    b=io.BytesIO(); im.save(b,'PNG'); return 'data:image/png;base64,'+base64.b64encode(b.getvalue()).decode()

VARIANTS = {
  'same 44x36 (control)': base,
  'double 88x72':         base.resize((88,72), Image.NEAREST),
  'small 22x18':          base.resize((22,18), Image.NEAREST),
  'tall 40x64':           base.resize((40,64), Image.NEAREST),
  'odd 57x41':            base.resize((57,41), Image.NEAREST),
  'padded 80x80':         (lambda: (lambda c: (c.paste(base,(4,2),base), c)[1])(Image.new('RGBA',(80,80),(0,0,0,0))))(),
}
pathlib.Path('/tmp/swap').mkdir(exist_ok=True)
shutil.copytree(os.path.join(SITE,'vendor'), '/tmp/swap/vendor', dirs_exist_ok=True)
H = functools.partial(http.server.SimpleHTTPRequestHandler, directory="/tmp/swap")
socketserver.TCPServer.allow_reuse_address = True
srv = socketserver.TCPServer(("127.0.0.1", 9008), H)
threading.Thread(target=srv.serve_forever, daemon=True).start()

MEASURE = """() => { const c = window.__inner.TEX['tank_f'][0].image;
    const x = c.getContext('2d'); const d = x.getImageData(0,0,c.width,c.height).data;
    let lo=99, hi=-1, top=-1, bot=-1, n=0;
    for (let py=0; py<c.height; py++)
      for (let px=0; px<c.width; px++)
        if (d[(py*c.width+px)*4+3] > 8) {
          n++; if(px<lo)lo=px; if(px>hi)hi=px; if(top<0)top=py; bot=py; }
    return { cell:[c.width,c.height], lo, hi, top, bot, ink:n,
             centre:+(((lo+hi+1)/2)).toFixed(1) }; }"""
print(f"  {'source art':22} {'cell':>8} {'x span':>9} {'y span':>9} {'ink':>6} {'h-centre':>9}  verdict")
print("  " + "-"*82)
ok=fail=0
with sync_playwright() as pw:
    b=pw.chromium.launch(args=["--use-gl=angle","--use-angle=swiftshader","--enable-unsafe-swiftshader"])
    for name, im in VARIANTS.items():
        html = re.sub(r"(tank_f:\s*')[^']+'", lambda m: m.group(1)+b64(im)+"'", src, count=1)
        pathlib.Path('/tmp/swap/index.html').write_text(html)
        pg=b.new_page(viewport={"width":700,"height":520}); errs=[]
        pg.on("pageerror", lambda e: errs.append(str(e)[:120]))
        pg.goto("http://127.0.0.1:9008/index.html?seed=2&play=1"); pg.wait_for_timeout(1900)
        r = pg.evaluate(MEASURE)
        fits   = r["lo"]>=0 and r["hi"]<=r["cell"][0]-1 and r["bot"]<=r["cell"][1]-1
        onfloor= r["bot"] >= r["cell"][1]-3
        control = name.startswith('same')
        # cell-sized art is laid down exactly as before, so it keeps the
        # artist's own framing; everything else is centred on its own ink
        centred= True if control else abs(r["centre"] - 22) <= 2.5
        tall   = True if control else (r["bot"] - r["top"]) >= 24
        good = fits and onfloor and centred and tall and r["ink"]>150 and not errs
        ok+=good; fail+=(not good)
        why = "ok" if good else ", ".join(w for w,c in
              (("clipped",not fits),("floating",not onfloor),("off-centre",not centred),
               ("too small",not tall),("no ink",r["ink"]<=150),("error",bool(errs))) if c)
        print(f"  {name:22} {str(r['cell']):>8} {str(r['lo'])+'-'+str(r['hi']):>9} "
              f"{str(r['top'])+'-'+str(r['bot']):>9} {r['ink']:>6} {r['centre']:>9}  {why}")
        pg.close()
    b.close()
srv.shutdown()
print(f"\n  {ok}/{len(VARIANTS)} sprite sizes land correctly")
