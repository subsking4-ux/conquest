import os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
SITE = os.path.join(ROOT, 'public')
import threading, http.server, functools, socketserver
from playwright.sync_api import sync_playwright
H = functools.partial(http.server.SimpleHTTPRequestHandler, directory=SITE)
socketserver.TCPServer.allow_reuse_address = True
srv = socketserver.TCPServer(("127.0.0.1", 9020), H)
threading.Thread(target=srv.serve_forever, daemon=True).start()
with sync_playwright() as pw:
    b=pw.chromium.launch(args=["--use-gl=angle","--use-angle=swiftshader","--enable-unsafe-swiftshader"])
    pg=b.new_page(viewport={"width":1000,"height":700})
    pg.goto("http://127.0.0.1:9020/index.html?seed=3&play=1"); pg.wait_for_timeout(2000)
    r = pg.evaluate("""() => { const G=__game(), I=window.__inner;
        G.phase='war'; G.you.wheat=4; G.ai.wheat=4;
        G.knights.length=0;
        // a heavy board: three tanks and nine knights a side, plus farmers
        for (const side of ['you','foe'])
          for (let l=0;l<3;l++) {
            I.launchKnight(side,l,false,false,true);
            for (let i=0;i<3;i++) I.launchKnight(side,l,false,false);
          }
        for (const s of G.slots) { s.field='plains';
          for (let i=0;i<3;i++) if (s.units.length<3) s.units.push(
            {id:Math.random(),type:'farmer',hunger:10,prog:0.3,side:s.side}); }
        const t0=performance.now(); let n=0;
        for (let i=0;i<2000;i++){ I.fallsIn('you'); I.fallsIn('foe'); n+=2; }
        const ms=performance.now()-t0;
        return { mouths:I.TEX?0:0, calls:n, totalMs:+ms.toFixed(1),
                 perCallUs:+(ms*1000/n).toFixed(1),
                 knights:G.knights.length,
                 budgetPctAt60fps:+((ms/n)*2/16.7*100).toFixed(2) }; }""")
    print(f"  heavy board: {r['knights']} knights/tanks + 18 farmers")
    print(f"  {r['calls']} calls in {r['totalMs']} ms  =  {r['perCallUs']} us per call")
    print(f"  two calls a frame costs {r['budgetPctAt60fps']}% of a 60fps frame budget")
    b.close()
srv.shutdown()
