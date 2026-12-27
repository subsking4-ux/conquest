import os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
SITE = os.path.join(ROOT, 'public')
import threading, http.server, functools, socketserver
from playwright.sync_api import sync_playwright
H = functools.partial(http.server.SimpleHTTPRequestHandler, directory=SITE)
socketserver.TCPServer.allow_reuse_address = True
srv = socketserver.TCPServer(("127.0.0.1", 9015), H)
threading.Thread(target=srv.serve_forever, daemon=True).start()
with sync_playwright() as pw:
    b=pw.chromium.launch(args=["--use-gl=angle","--use-angle=swiftshader","--enable-unsafe-swiftshader"])
    pg=b.new_page(viewport={"width":900,"height":600})
    pg.goto("http://127.0.0.1:9015/index.html?seed=1&play=1"); pg.wait_for_timeout(3000)
    r = pg.evaluate("""() => { const I=window.__inner; const out={};
        for (const k of Object.keys(I.TEX)) {
          const c = I.TEX[k][0].image;
          const d = c.getContext('2d').getImageData(0,0,c.width,c.height).data;
          let n=0; for (let i=3;i<d.length;i+=4) if (d[i]>8) n++;
          out[k]=n;
        }
        return out; }""")
    empty = [k for k,v in r.items() if v == 0]
    print("  every unit texture, opaque pixel count:")
    for k in sorted(r): print(f"    {k:12} {r[k]:5}" + ("   <-- EMPTY" if r[k]==0 else ""))
    print("\n  empty textures:", empty or "none")
    b.close()
srv.shutdown()
