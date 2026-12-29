"""Assemble the local synchronized line comparison and measure its Canvas output."""

import base64
from pathlib import Path
import csv
import json
import shutil
from playwright.sync_api import sync_playwright

here = Path(__file__).resolve().parent
root = here.parents[1] / "build"
dest = root / "brush-flow"


def page():
    data = []
    for r in json.loads((root / "brush-refined/manifest.json").read_text()):
        k = str(r["id"])
        d = dest / k
        old = root / "brush-refined" / k
        for name in ("reference.png", "line.png"):
            shutil.copyfile(old / name, d / name)
        shutil.copyfile(old / "fair.brush", d / "before.brush")
        shutil.copyfile(root / "brush-light" / k / "final.brush", d / "initial.brush")
        row = {name: r[name] for name in ("id", "game", "face")}
        row["codes"] = [
            (d / (n + ".brush")).read_text()
            for n in ["initial", "before", "auto"]
            + (["guided"] if k == "8755417" else [])
        ]
        data.append(row)
    engine = (here / "renderer.js").read_text().split("// Only the viewport")[0]
    html = (
        (here / "flow.html")
        .read_text()
        .replace("/*ENGINE*/", engine)
        .replace("DATA", json.dumps(data, ensure_ascii=False))
    )
    (dest / "index.html").write_text(html)
    return data


measure = """()=>{
 const c=document.createElement('canvas');c.width=c.height=960;
 const g=c.getContext('2d',{willReadFrequently:true});
 g.drawImage(images[1],0,0,960,960);
 const ref=g.getImageData(0,0,960,960).data;
 return lines.slice(1).map(paths=>{
    g.clearRect(0,0,960,960);
    let short=0,points=0,reversals=0;
    for(const p of paths){
      for(const ch of sweep(p,2))g.fill(ch.shape);
      points+=p.points.length;
      const q=spline(p.points),d=[0];
      for(let i=1;i<q.length;i++)d.push(d[i-1]+dist(q[i],q[i-1]));
      if(d.at(-1)<10)short++;
      let j=0,prev=0,last=0;
      for(let i=0;i<d.length;i++){
        if(d[i]<d[j]+4)continue;
        const a=Math.atan2(q[i][1]-q[j][1],q[i][0]-q[j][0]);
        const turn=j===0?0:Math.atan2(Math.sin(a-prev),Math.cos(a-prev));
        if(last*turn<0&&Math.min(Math.abs(turn),Math.abs(last))>.12)reversals++;
        last=turn;prev=a;j=i;
      }
    }
    let num=0,den=0;
    const m=g.getImageData(0,0,960,960).data;
    for(let i=0;i<m.length;i+=4){const a=255-ref[i],b=m[i+3];num+=2*Math.min(a,b);den+=a+b}
    return [paths.length,short,points,reversals,num/den];
 });
}"""

if __name__ == "__main__":
    rows = page()
    with sync_playwright() as w:
        b = w.chromium.launch(executable_path="/usr/bin/google-chrome")
        p = b.new_page(viewport={"width": 1520, "height": 980})
        errors = []
        p.on("pageerror", lambda e: errors.append(e))
        p.goto((dest / "index.html").as_uri())
        for i, r in enumerate(rows):
            p.evaluate("i=>{art.value=i;select()}", i)
            p.wait_for_function("!frame&&images.every(im=>im.naturalWidth)")
            line = (dest / str(r["id"]) / "line.png").read_bytes()
            p.evaluate(
                "s=>{images[1].src=s;return images[1].decode()}",
                "data:image/png;base64," + base64.b64encode(line).decode(),
            )
            r["metrics"] = p.evaluate(measure)
        p.click("#eye")
        p.wait_for_function("!frame&&images.every(im=>im.naturalWidth)")
        p.screenshot(path=dest / "comparison.jpg", quality=96)
        p.click("#color")
        p.mouse.move(400, 280)
        p.mouse.wheel(0, -250)
        p.wait_for_function("!frame")
        assert not errors, errors
        b.close()
    with (here.parents[1] / "metrics/brush-flow.csv").open("w") as f:
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow(
            ["id", "variant", "strokes", "under10", "anchors", "reversals", "overlap"]
        )
        for row in rows:
            for name, m in zip(("before", "auto", "guided"), row["metrics"]):
                writer.writerow([row["id"], name, *m])
