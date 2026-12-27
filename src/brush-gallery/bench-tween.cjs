// Run with Node, playwright-core and CHROME_PATH set to a Chromium executable.
// Synthetic curves only. Correspondences and path visibility are given.
const { chromium } = require("playwright-core");
const fs = require("node:fs");
(async () => {
  const browser = await chromium.launch({executablePath: process.env.CHROME_PATH});
  try {
    const page = await browser.newPage();
    const engine = fs.readFileSync(__dirname + "/renderer.js", "utf8");
    await page.addScriptTag({content: engine.slice(0, engine.indexOf("const MAX_ZOOM"))});
    console.log(browser.version());
    console.table(await page.evaluate(() => {
      function context() {
        const c = document.createElement("canvas");
        c.width = c.height = 512;
        return c.getContext("2d", {willReadFrequently:true, alpha:false});
      }
      const ctx = context(), base = context();
      const paths = Array.from({length:800}, (_,i) => {
        const x = i%32*16+2, y = Math.floor(i/32)*20+10;
        return [[x,y],[x+4,y-4],[x+8,y+3],[x+12,y]];
      });
      function paint(c, start, end, n, t) {
        for(let i=start;i<end;i++){
          const points = paths[i].map(([x,y],j)=>[x,y+(i<n ? [0,6,-5,1][j]*t : 0)]);
          for(const chunk of sweep({points,width:s=>0.3+s/100},1)) c.fill(chunk.shape);
        }
      }
      function run(n,mode) {
        const rebuild = mode==='rebuild', cache = mode==='cache';
        const before = performance.now();
        base.fillStyle="white";base.fillRect(0,0,512,512);base.fillStyle="black";
        if(cache) paint(base,n,800,n,0);
        const staticPaths = mode==='paths' ? paths.slice(n).flatMap(points=>sweep({points,width:s=>0.3+s/100},1)) : [];
        base.getImageData(0,0,512,512);
        const begin=performance.now();
        for(let f=0;f<17;f++){
          ctx.drawImage(base.canvas,0,0);
          for(const chunk of staticPaths) ctx.fill(chunk.shape);
          paint(ctx,0,rebuild?800:n,n,f/16);
          ctx.getImageData(0,0,512,512);
        }
        return [begin-before,performance.now()-begin];
      }
      const rows=[];
      for(const n of [8,80,800]){
        for(const mode of n===800?['rebuild']:['rebuild','paths','cache']){
          run(n,mode);
          const times=Array.from({length:9},()=>run(n,mode));
          const median=i=>+times.map(t=>t[i]).sort((a,b)=>a-b)[4].toFixed(1);
          rows.push({n,mode,setupMs:median(0),render17Ms:median(1)});
        }
      }
      return rows;
    }));
  } finally { await browser.close(); }
})();
