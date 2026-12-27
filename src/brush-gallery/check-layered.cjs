const { chromium } = require("playwright-core"),
  fs = require("fs"),
  path = require("path");
const dir = path.resolve(__dirname, "../../build/brush-layered");
(async () => {
  const browser = await chromium.launch({
    executablePath: process.env.CHROME_PATH,
  });
  try {
    const rows = JSON.parse(fs.readFileSync(dir + "/manifest.json")),
      errors = [];
    async function run(batch) {
      const p = await browser.newPage({
        viewport: { width: 1640, height: 884 },
      });
      p.on("pageerror", (e) => {
        console.error(e);
        errors.push(e.message);
      });
      await p.route("http://gallery.local/**", (r) =>
        r.fulfill({
          path: path.join(dir, new URL(r.request().url()).pathname),
        }),
      );
      await p.goto("http://gallery.local/index.html");
      for (const [idx, row] of batch) {
        await p.evaluate((i) => {
          if (i !== idx) select(i);
        }, idx);
        await p.waitForFunction(
          () => project && base && img?.naturalWidth && !frame,
        );
        const scores = await p.evaluate(() => {
          const [w, h] = data[idx].content,
            c = document.createElement("canvas");
          function pixels(i) {
            draw(c, i, 960);
            return c
              .getContext("2d")
              .getImageData((960 - w) >> 1, (960 - h) >> 1, w, h).data;
          }
          const ref = pixels(0);
          function score(i) {
            const result = pixels(i);
            let sse = 0,
              mae = 0,
              large = 0;
            for (let j = 0; j < result.length; j += 4) {
              let max = 0;
              for (let k = j; k < j + 3; k++) {
                let d = Math.abs(result[k] - ref[k]);
                sse += d * d;
                mae += d;
                max = Math.max(max, d);
              }
              if (max > 50) large++;
            }
            return {
              psnr: 10 * Math.log10((255 ** 2 * 3 * w * h) / sse),
              mae: mae / (3 * w * h),
              large: large / (w * h),
            };
          }

          const baseline = score(1),
            full = score(2);
          $("radial").checked = false;
          const axial = score(2);
          $("multi").checked = false;
          const layers = score(2);
          $("radial").checked = true;
          $("multi").checked = true;
          return { baseline, score: full, axial, layers };
        });
        Object.assign(row, scores);
        if (process.env.PREVIEW && [0, 1, 2, 7, 19, 31].includes(idx))
          await p.screenshot({
            path: path.join(process.env.PREVIEW, "layer" + idx + ".jpg"),
          });
        await p.evaluate(() => {
          $("nextbridge").click();
          if (picked < 0 || group[picked].length < 2 || hidden.length === 0)
            throw Error("no linked occlusion");
          $("hide").value = "part";
          draw(document.createElement("canvas"), 2, 960);
          $("hide").value = "all";
          const c = document.createElement("canvas");
          draw(c, 2, 960);
          $("hide").value = "full";
          const edits = [...group[picked]];
          $("change").value = "#104dec";
          $("change").dispatchEvent(new Event("input"));
          if (
            project.fill[master[picked]][0] !== "#104dec" ||
            edits.some((j) => project.fill[master[j]][0] === base[j][0])
          )
            throw Error("colour");
          $("detach").click();
          if (group[picked].length !== 1) throw Error("detach");
          changeGroup(edits.find((j) => j !== picked));
          if (group[picked].length !== edits.length) throw Error("merge");
          $("undo").click();
          if (JSON.stringify(project) !== backup) throw Error("undo");
          $("light").click();
          if (!project.radial[picked]) throw Error("no light");
          reset();
        });
        console.log(idx, row.baseline.psnr, row.score.psnr);
      }
      await p.close();
    }
    await Promise.all(
      [0, 1, 2, 3].map((i) =>
        run([...rows.entries()].filter(([j]) => j % 4 === i)),
      ),
    );
    if (errors.length) throw Error(errors.join(" "));
    fs.writeFileSync(dir + "/report.json", JSON.stringify(rows, null, 2));
  } finally {
    await browser.close();
  }
})();
