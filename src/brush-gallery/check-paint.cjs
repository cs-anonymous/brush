const { chromium } = require("playwright-core"),
  fs = require("fs"),
  path = require("path");
(async () => {
  const browser = await chromium.launch({
    executablePath: process.env.CHROME_PATH,
  });
  try {
    const p = await browser.newPage({ viewport: { width: 1520, height: 740 } });
    const errors = [];
    p.on("pageerror", (e) => errors.push(e.message));
    const dir = path.resolve(__dirname, "../../build",process.argv.includes("--gradient") ? "brush-gradient" : "brush-paint");
    await p.route("http://paint.local/**", (r) => {
      const u = new URL(r.request().url());
      return r.fulfill({ path: path.join(dir, u.pathname) });
    });
    await p.goto("http://paint.local/index.html");
    const result = [];
    for (let i = 0; i < 32; i++) {
      await p.waitForFunction(
        (i) =>
          idx === i &&
          project &&
          img.complete &&
          img.naturalWidth &&
          detail > 0,
        i,
        { timeout: 12000 },
      );
      if (process.env.PREVIEW && [0, 1, 6, 11, 28, 31].includes(i))
        await p.screenshot({
          path: path.join(process.env.PREVIEW, "color" + i + ".jpg"),
        });
      const d = await p.evaluate(() => {
        let ref;
        const scores = [];
        const [w, h] = data[idx].content,
          x0 = Math.floor((960 - w) / 2),
          y0 = Math.floor((960 - h) / 2);
        for (let j = 0; j <= 4; j++) {
          if (j === 4) $("soft").checked = false;
          const c = document.createElement("canvas");
          draw(c, Math.min(j, 3), 960);
          const pix = c.getContext("2d").getImageData(x0, y0, w, h).data;
          if (!j) {
            ref = pix;
            continue;
          }
          let err = 0,
            mae = 0;
          for (let k = 0; k < pix.length; k++)
            if (k % 4 !== 3) {
              let diff = pix[k] - ref[k];
              err += diff * diff;
              mae += Math.abs(diff);
            }
          scores.push({
            mae: mae / (w * h * 3),
            psnr: 10 * Math.log10((255 * 255 * w * h * 3) / err),
          });
        }
        $("soft").checked = true;
        return { id: data[idx].id, scores };
      });
      result.push(d);
      if (i < 31) await p.evaluate(() => select(idx + 1));
    }
    await p.click("#plus");
    await p.uncheck("#soft");
    await p.uncheck("#line");
    await p.waitForFunction(() => scale === 1.5 && !frame);
    await p.locator("article button").last().click();
    await p.waitForSelector(".focus article.on");
    if (errors.length) throw Error(errors.join(" "));
    fs.writeFileSync(dir + "/report.json", JSON.stringify(result, null, 2));
  } finally {
    await browser.close();
  }
})();
