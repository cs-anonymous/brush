"""Measure fixed-frame Canvas2D renders. Keep the guide raster out of project data."""

import csv
import json
from pathlib import Path
import sys
from concurrent.futures import ThreadPoolExecutor
from playwright.sync_api import sync_playwright
from check_light import style_test

root = Path(__file__).resolve().parents[2] / "build/brush-refined"
measure = """async () => {
 const [left,top,right,bottom]=project.box;
 const n=960,c=document.createElement('canvas');
 c.width=c.height=n;
 const g=c.getContext('2d',{willReadFrequently:true});
 const get=()=>g.getImageData(0,0,n,n).data;
 draw(c,"reference",n);const ref=get();
 const guide=new Image();guide.src=data[idx].id+'/line.png';await guide.decode();
 g.drawImage(guide,0,0,n,n);
 const ink=get();
 draw(c,"stroke",n);const mask=get();
 let area=0,overlap=0;
 for(let i=0;i<ink.length;i+=4){
   let a=(255-ink[i])/255,b=(255-mask[i])/239;
   area+=a+b;overlap+=2*Math.min(a,b);
 }
 const dice=overlap/area;
 const result={dice,bytes:backup.length,strokes:inkCount(),fills:project.fill.length,shadow:project.shadow.length,highlight:project.highlight.length};
 function inkCount(){return project.stroke.colors.length}
 function evaluate(mode){
   draw(c,"mix",n);const rgb=get();
   let mae=0,sse=0,total=0,jump=0,smooth=0;
   for(let y=top+1;y<bottom;y++)for(let x=left+1;x<right;x++){
     let i=(y*n+x)*4;
     for(let j=i;j<i+3;j++){
       const d=rgb[j]-ref[j];mae+=Math.abs(d);sse+=d*d;total++;
     }
     if(ink[i]<240)continue;
     for(const stride of [4,n*4]){
       if(ink[i-stride]<240)continue;
       let max=0,actual=0;
       for(let j=i;j<i+3;j++){
         max=Math.max(max,Math.abs(ref[j]-ref[j-stride]));
         actual=Math.max(actual,Math.abs(rgb[j]-rgb[j-stride]));
       }
       if(max<=3){smooth++;if(actual>=9)jump++;}
     }
   }
   result[mode+'PSNR']=10*Math.log10(255**2*total/sse);
   result[mode+'MAE']=mae/total;
   result[mode+'Steps']=jump/smooth;
 }
 if(project.radial){
    result.radial=project.radial.shadow.length+project.radial.highlight.length;
    $('radial').checked=false;evaluate("feather");
    $('radial').checked=true;
 }
 evaluate("full");return result;
}"""


def batch(items):
    with sync_playwright() as pw:
        b = pw.chromium.launch(
            executable_path="/usr/bin/google-chrome",
            args=["--allow-file-access-from-files"],
        )
        p = b.new_page(viewport=dict(width=1280, height=970))
        errors = []
        p.on("pageerror", lambda e: errors.append(str(e)))
        p.goto((root / "index.html").as_uri())
        ret = []
        for i, row in items:
            for mode in ["fair", "joined", "soft"]:
                p.evaluate(
                    """([i,m])=>{$('level').value=m;select(i);$('single').value='fill';eventIndex=-1}""",
                    [i, mode],
                )
                p.wait_for_function("project&&img.naturalWidth&&!frame")
                res = p.evaluate(measure)
                ret.append(dict(id=row["id"], variant=mode, **res))
                if mode == "soft":
                    if i == 2:
                        style_test(p)
                        p.select_option("#spot", "shadow/0")
                        p.wait_for_function("spot&& !frame")
                        p.evaluate(
                            """()=>{$('rx').value=54;$('rx').dispatchEvent(new Event('input'))}"""
                        )
                        x = p.evaluate("spot[1]")
                        p.mouse.move(
                            **p.evaluate(
                                "()=>{const b=canvases[1].getBoundingClientRect();return {x:b.x+b.width/2,y:b.y+b.height/2}}"
                            )
                        )
                        box = p.locator("canvas").nth(1).bounding_box()
                        p.mouse.down()
                        p.mouse.move(
                            box["x"] + 0.55 * box["width"],
                            box["y"] + 0.5 * box["height"],
                        )
                        p.mouse.up()
                        assert p.evaluate("spot[1]") > x
                        with p.expect_download() as file:
                            p.click("#save")
                        assert (
                            json.loads(file.value.path().read_text())["radial"][
                                "shadow"
                            ][0][3]
                            == 54
                        )
                        p.click("#reset")
                        assert p.evaluate("JSON.stringify(project)===backup")

                    p.click("#nextJ")
                    p.wait_for_function("!frame&&eventIndex===0&&scale===17")
                    p.select_option("#level", "fair")
                    p.wait_for_function("project&&img.naturalWidth&&!frame&&scale===17")
                    assert p.evaluate("eventIndex===0&&$('single').value==='stroke'")
            print(row["id"], [round(a["fullPSNR"], 3) for a in ret[-3:]], flush=True)
        b.close()
        assert not errors, errors
        return ret


if __name__ == "__main__":
    items = list(enumerate(json.loads((root / "manifest.json").read_text())))
    if sys.argv[1:]:
        items = [(i, r) for i, r in items if str(r["id"]) in sys.argv[1:]]
    with ThreadPoolExecutor(4) as pool:
        results = [
            r
            for group in pool.map(batch, [items[j::4] for j in range(4)])
            for r in group
        ]
    with (root / ("probe.csv" if sys.argv[1:] else "results.csv")).open("w") as f:
        w = csv.DictWriter(f, fieldnames=list(results[2]))
        w.writeheader()
        w.writerows(results)
