"""Chrome frame intervals on the same 1280 x 800 viewport, with simulated inputs."""

import csv
import sys
from playwright.sync_api import sync_playwright
from statistics import median
from splat_view import dest, here


def bench(browser, name):
    page = browser.new_page(viewport=dict(width=1280, height=800))
    page.on("pageerror", lambda e: print(e))
    starts = []
    settled = []
    for _ in range(5):
        page.goto((dest / (name + ".html")).as_uri())
        starts.append(
            page.evaluate(
                "()=>new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(()=>r(performance.now()))))"
            )
        )
        page.wait_for_function("!frame&&(typeof pending==='undefined'||!pending)")
        settled.append(page.evaluate("performance.now()"))
    print(name, starts, flush=True)
    results = []
    for key in ["8755417", "8659492", "9246148"]:
        page.select_option("#art", key)
        page.wait_for_timeout(300)
        for op in ["handle", "pan"]:
            timings = page.evaluate(
                """async op=>{
                const tick=()=>new Promise(r=>requestAnimationFrame(()=>r(performance.now())))
                const start=point(9), rect=o.getBoundingClientRect()
                const [a,b]=op==='handle'?start:[30,40]
                const px=rect.left+a,py=rect.top+b
                const event=(dx,dy)=>({pointerId:1,clientX:px+dx,clientY:py+dy,offsetX:a+dx,offsetY:b+dy})
                o.setPointerCapture=()=>{};o.hasPointerCapture=()=>true
                o.onpointerdown(event(0,0))
                if((op==='handle')!==(drag.handle>=0))throw Error('Pointer missed its target')
                const times=[await tick()]
                for(let i=1;i<=36;i++){
                    o.onpointermove(event(3*Math.sin(i/3),-4-Math.sin(i/5)*24))
                    times.push(await tick())
                }
                o.onpointerup(event(0,0))
                return times.slice(1).map((v,i)=>v-times[i])
            }""",
                op,
            )
            row = dict(
                version=name,
                image=key,
                op=op,
                preview_ms=round(median(starts), 2),
                settled_ms=round(median(settled), 2),
                median_ms=round(median(timings), 2),
                p95_ms=round(sorted(timings)[-2], 2),
                fps=round(1000 * len(timings) / sum(timings), 2),
            )
            print(row, flush=True)
            results.append(row)
            page.wait_for_timeout(300)
        page.click("#undo")
    page.close()
    return results


if __name__ == "__main__":
    with sync_playwright() as pw:
        b = pw.chromium.launch(executable_path="/usr/bin/google-chrome")
        rows = [
            row
            for name in sys.argv[1:] or ["baseline", "edit"]
            for row in bench(b, name)
        ]
        b.close()
    with (here / "metrics/splat-speed.csv").open("w") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
