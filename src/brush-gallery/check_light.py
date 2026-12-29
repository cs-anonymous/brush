"""Measure actual Canvas2D output and exercise the offline four-layer viewer."""

import csv
import json
import os
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

root = (
    Path(__file__).resolve().parents[2]
    / "build"
    / ("brush-fair" if "--fair" in sys.argv else "brush-light")
)
evaluate = """() => {
 const c=document.createElement("canvas"), [x,y,r,b]=project.box;
 const read=mode=>{
   draw(c,mode,960);
   return c.getContext("2d").getImageData(x,y,r-x,b-y).data;
 };
 const ref=read("reference");
 const score={};
 for(const [name,shadow,highlight,stroke] of [
     ['base',false,false,true],['dark',true,false,true],
     ['lit',true,true,false],['full',true,true,true]
 ]){
   $('shadow').checked=shadow;$('highlight').checked=highlight;$('stroke').checked=stroke;
   const result=read("mix");
   let mse=0,mae=0;
   for(let i=0;i<ref.length;i+=4) for(let j=i;j<i+3;j++){
     const d=Math.abs(result[j]-ref[j]);mse+=d*d;mae+=d;
   }
   score[name+"_psnr"]=10*Math.log10(255*255*ref.length*.75/mse);
   score[name+"_mae"]=mae/(ref.length*.75);
 }
 const sets=keys.map(k=>new Set(project[k].flatMap(p=>p[1].flat().map(Math.abs))));
 const overlap=[...sets[0]].filter(e=>sets[1].has(e)||sets[2].has(e)).length;
 const lights=project.shadow.concat(project.highlight);
 return {strokes:ink.length,flat:project.fill.length,shadow:project.shadow.length,
     highlight:project.highlight.length,gradients:lights.filter(p=>p.length===3).length,
     opaque:lights.filter(p=>p[0].endsWith('ff')).length,flat_edges:sets[0].size,
     reused:overlap,ink_edges:project.edges.filter(e=>e.length===5).length,
     bytes:backup.length,...score};
}"""


def style_test(p):
    p.select_option("#single", "stroke")
    p.wait_for_function("!frame")
    xy = p.evaluate(
        """()=>{
      const c=canvases[1],rect=c.getBoundingClientRect();
      for(const s of ink){
        const q=s.points[Math.floor(s.points.length/2)];
        if(s.points.length>3&&s.width(50)>0.6&&q.every(v=>v>25&&v<935)){
          return {x:rect.x+q[0]*rect.width/960,y:rect.y+q[1]*rect.height/960};
        }
      }
    }"""
    )
    p.mouse.click(xy["x"], xy["y"])
    assert p.evaluate("selection>=0")
    p.evaluate(
        """()=>{
      for (const [id,v] of [['width',175],['opacity',128],['color','#00aaff'],['ramp',1],['endColor','#ff0000']]){
        if(id==='ramp')$(id).checked=true;else $(id).value=v;
        $(id).dispatchEvent(new Event('input'));
      }
    }"""
    )
    p.wait_for_function("!frame")
    with p.expect_download() as result:
        p.click("#save")
    obj = json.loads(result.value.path().read_text())
    idx = str(p.evaluate("selection"))
    style = obj["stroke"]["style"][idx]
    assert style["scale"] == 1.75 and style["axis"][4:] == ["#00aaff80", "#ff000080"]
    p.click("#reset")
    p.select_option("#single", "fill")
    p.check("#seams")
    p.check("#guides")
    p.wait_for_function("!frame")
    p.uncheck("#seams")
    p.uncheck("#guides")
    p.wait_for_function("!frame")
    assert p.evaluate("JSON.stringify(project)===backup")


def run():
    rows = []
    errors = []
    data = json.loads((root / "manifest.json").read_text())
    with sync_playwright() as pw:
        browser = pw.chromium.launch(
            executable_path=os.getenv("CHROME_PATH", "/usr/bin/google-chrome"),
            args=["--allow-file-access-from-files"],
        )
        p = browser.new_page(viewport=dict(width=1260, height=940))
        p.on("pageerror", lambda e: errors.append(str(e)))
        p.goto((root / "index.html").as_uri())
        for level, i, row in [
            (level, i, r)
            for i, r in enumerate(data)
            for level in (
                ["fair", 60000]
                if r.get("fair")
                else [60000, 30000] if r["fine"] else [60000]
            )
        ]:
            p.evaluate("v=>$('level').value=v", str(level))
            p.evaluate("i=>select(i)", i)
            p.wait_for_function("project&&img.naturalWidth&&!frame")
            if i == 2 and level == "fair":
                style_test(p)
            stats = p.evaluate(evaluate)
            for key in ["shadow", "highlight", "stroke", "fill"]:
                p.select_option("#single", key)
                p.wait_for_function("!frame")
            p.locator("canvas").nth(1).click()
            assert p.evaluate("selection>=0")
            p.evaluate(
                """()=>{$('color').value='#00ff00';$('color').dispatchEvent(new Event('input'))}"""
            )
            assert p.evaluate("project.fill[selection][0]==='#00ff00'")
            p.click("#reset")
            assert p.evaluate("JSON.stringify(project)===backup")
            p.click("#face")
            p.wait_for_function("!frame&&scale>1")
            rows.append(dict(id=row["id"], game=row["game"], penalty=level, **stats))
            print(i + 1, row["id"], round(stats["full_psnr"], 3), flush=True)
        browser.close()
    assert not errors, errors
    with (root / "results.csv").open("w", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=rows[0])
        writer.writeheader()
        writer.writerows(rows)


if __name__ == "__main__":
    run()
