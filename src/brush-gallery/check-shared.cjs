const { chromium } = require("playwright-core"),
  fs = require("fs"),
  path = require("path");
const dir = path.resolve(__dirname, "../../build/brush-shared");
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
        for (const penalty of [30000, 18000, 60000]) {
          await p.evaluate((pen) => {
            if (+$("level").value !== pen) {
              $("level").value = pen;
              option();
            }
          }, penalty);
          await p.waitForFunction(
            () => old && project && img?.naturalWidth && !frame,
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
            const base = +$("level").value === 30000 ? score(1) : null,
              full = score(2);
            $("line").checked = false;
            const fill = score(2);
            $("line").checked = true;
            $("grad").checked = false;
            const flat = score(2);
            $("grad").checked = true;
            return { base, full, fill, flat };
          });
          if (scores.base) row.score = scores.base;
          Object.assign(
            row.options.find((o) => o.penalty === penalty),
            {
              score: scores.full,
              withoutLine: scores.fill,
              withoutGradient: scores.flat,
            },
          );
          if (
            process.env.PREVIEW &&
            [0, 1, 2, 7, 19, 31].includes(idx) &&
            penalty === 30000
          )
            await p.screenshot({
              path: path.join(process.env.PREVIEW, "shared" + idx + ".jpg"),
            });
        }
        await p.evaluate(() => {
          const id = project.edges.findIndex(
            (e, i) =>
              e.length === 5 && users[i].length === 2 && arcs[i].length > 2,
          );
          if (id < 0) throw Error("no shared span");
          const j = users[id][0];
          inspect(j);
          const k = edge,
            orig = arcs[k][0][0],
            before = users[k].map((v) => faces[v]);
          $("shift").click();
          if (
            Math.abs(arcs[k][0][0] - orig - 1) > 1e-6 ||
            users[k].some((v, i) => faces[v] === before[i])
          )
            throw Error("move failed");
          $("change").value = "#f10322";
          $("change").dispatchEvent(new Event("input"));
          if (project.fill[j][0] !== "#f10322") throw Error("paint");
          $("undo").click();
          if (JSON.stringify(project) !== backup) throw Error("undo");
        });
        console.log(
          idx,
          row.score.psnr,
          ...row.options.map((o) => o.score.psnr),
        );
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
