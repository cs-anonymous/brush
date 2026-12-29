"""Raster samples for fitting only. Keep these out of exported Brush files."""

import base64
import json
import sys
from pathlib import Path
from playwright.sync_api import sync_playwright

root = Path(__file__).resolve().parents[2] / "build/brush-refined"
script = """()=>{
 const n=960;
 const c=document.createElement('canvas');
 c.width=c.height=n;
 const g=c.getContext('2d');
 geometry(1);
 let out={};
 for(const k of ['fill','shadow','highlight']){
  g.clearRect(0,0,n,n);
  if(k==='fill')draw(c,k,n);
  else layerPaint(g,k);
  out[k]=c.toDataURL().split(',')[1];
 }
 g.clearRect(0,0,n,n);
 shapes.fill.forEach((p,i)=>{g.fillStyle='rgb('+(i+1)+',0,0)';g.fill(p,'evenodd')});
 out.owner=c.toDataURL().split(',')[1];
 return out;
}"""

if __name__ == "__main__":
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path="/usr/bin/google-chrome")
        page = browser.new_page()
        page.on("pageerror", lambda e: print(e, flush=True))
        page.goto((root / "index.html").as_uri() + "#joined")
        for i, row in enumerate(json.loads((root / "manifest.json").read_text())):
            key = str(row["id"])
            if sys.argv[1:] and key not in sys.argv[1:]:
                continue
            page.evaluate("""i=>{$('level').value='joined';select(i)}""", i)
            page.wait_for_function("project&&img.naturalWidth&&!frame")
            for name, raw in page.evaluate(script).items():
                (root / key / (name + ".png")).write_bytes(base64.b64decode(raw))
            print(key, flush=True)
        browser.close()
