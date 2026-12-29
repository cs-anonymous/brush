"""Measure both vectorization scales on the same face rectangle, at the same resolution."""

import csv
from playwright.sync_api import sync_playwright
from scale_report import root, rows, here, page

score = """()=>{
const c=document.createElement('canvas');c.width=c.height=960;
const g=c.getContext('2d',{willReadFrequently:true});
const [x,y]=r.box;
function ref(k){
 const im=refs[k],m=1920/Math.max(im.naturalWidth,im.naturalHeight),w=im.naturalWidth*m,h=im.naturalHeight*m;
 g.fillStyle='white';g.fillRect(0,0,960,960);
 g.drawImage(im,(1920-w)/2-x*1.875,(1920-h)/2-y*1.875,w,h);
 return g.getImageData(0,0,960,960).data;
}
let out=[];
const fixed=ref('1024');
for(const k in lines){
 const source=ref(k.split('/')[1]);
 g.clearRect(0,0,960,960);g.save();
 if(k.startsWith('full')){g.translate(-x*1.875,-y*1.875);g.scale(2,2)}
 g.fillStyle='black';
 for(const p of lines[k])for(const ch of sweep(p,4))g.fill(ch.shape);
 g.restore();
 const pixels=g.getImageData(0,0,960,960).data;
 function dice(a){
  let num=0,den=0;
  for(let i=0;i<a.length;i+=4){let f=255-a[i],b=pixels[i+3];num+=2*Math.min(f,b);den+=f+b}
  return num/den;
 }
 out.push([r.id,...k.split('/'),lines[k].length,dice(source),dice(fixed)])
}
return out
}"""
if __name__ == "__main__":
    page()
    with sync_playwright() as w:
        b = w.chromium.launch(
            executable_path="/usr/bin/google-chrome",
            args=["--allow-file-access-from-files"],
        )
        p = b.new_page(viewport={"width": 1640, "height": 990})
        errors = []
        p.on("pageerror", lambda e: errors.append(e))
        p.goto((root / "index.html").as_uri())
        wait = "!frame&&Object.values(images).every(i=>i.naturalWidth)"
        p.wait_for_function(wait)
        for btn in ["compare", "vector", "trace"]:
            p.click("#" + btn)
            p.wait_for_function(wait)
            p.screenshot(path=root / (btn + ".jpg"), quality=97)
        p.evaluate("preset(['1024','crop/2048','crop/median','crop/sr'])")
        p.wait_for_function(wait)
        p.screenshot(path=root / "variants.jpg", quality=97)
        p.click("#color")
        p.mouse.move(230, 250)
        p.mouse.wheel(0, -220)
        results = []
        for i, r in enumerate(rows):
            p.evaluate("i=>{art.value=i;select()}", i)
            p.wait_for_function(wait)
            if "box" in r:
                p.evaluate(
                    """async()=>{window.refs={};await Promise.all(Object.keys(names).filter(k=>k!=='original').map(k=>{const im=refs[k]=new Image();im.src=r.id+'/'+k+'.png';return im.decode()}))}"""
                )
                results.extend(p.evaluate(score))
        b.close()
        assert not errors, errors
        assert len(results) == 42, len(results)
        with (here / "metrics/scale-vector.csv").open("w") as f:
            writer = csv.writer(f, lineterminator="\n")
            writer.writerow(
                ["id", "mode", "input", "total_strokes_in_input", "roi_own", "roi_1024"]
            )
            writer.writerows(results)
