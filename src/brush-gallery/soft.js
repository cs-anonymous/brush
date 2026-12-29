// Rasterize only the viewport plus a blur halo. No texture in the project.
function layerPaint(g, k) {
  shapes[k].forEach((p, i) => {
    g.fillStyle = paint(g, project[k][i]);
    g.fill(p, "evenodd");
  });
}
function surface(n) {
  const c = document.createElement("canvas");
  c.width = c.height = n;
  return c.getContext("2d");
}
function feather(g, k, z, n, effect) {
  // Keep the blur support in drawing units even at extreme zoom.
  const s = Math.min(1, 10 / z),
    pixel = s * z,
    size = Math.max(1, Math.round(n * s));
  const pad = Math.ceil(pixel * effect.sigma * 3.5) + 2;
  const source = surface(size + 2 * pad),
    screen = surface(size);
  const transform = (h) =>
    h.setTransform(pixel, 0, 0, pixel, n * tx * s + pad, n * ty * s + pad);
  transform(source);
  if (k === "fill") {
    source.lineWidth = 1.4 / pixel;
    shapes.fill.forEach((p, i) => {
      if (project.fill[i][0].length === 9 && !project.fill[i][0].endsWith("ff"))
        return;
      source.strokeStyle = paint(source, project.fill[i]);
      source.stroke(p);
    });
  }
  layerPaint(source, k);
  screen.filter = "blur(" + pixel * effect.sigma + "px)";
  screen.drawImage(source.canvas, -pad, -pad);
  screen.filter = "none";
  const matte = surface(size + 2 * pad);
  transform(matte);
  matte.beginPath();
  for (const ring of effect.rings) {
    matte.moveTo(ring[0], ring[1]);
    for (let i = 2; i < ring.length; i += 2) matte.lineTo(ring[i], ring[i + 1]);
    matte.closePath();
  }
  matte.fill("evenodd");
  const mask = surface(size);
  mask.filter = "blur(" + pixel * 3.5 + "px)";
  mask.drawImage(matte.canvas, -pad, -pad);
  screen.globalCompositeOperation = "destination-in";
  screen.drawImage(mask.canvas, 0, 0);
  const hard = surface(n);
  hard.setTransform(z, 0, 0, z, n * tx, n * ty);
  if (k === "fill") {
    hard.lineWidth = 1.4 / z;
    shapes.fill.forEach((p, i) => {
      if (project.fill[i][0].length === 9 && !project.fill[i][0].endsWith("ff"))
        return;
      hard.strokeStyle = paint(hard, project.fill[i]);
      hard.stroke(p);
    });
  }
  layerPaint(hard, k);
  hard.resetTransform();
  hard.globalCompositeOperation = "destination-out";
  hard.drawImage(mask.canvas, 0, 0, n, n);
  hard.globalCompositeOperation = "lighter";
  hard.drawImage(screen.canvas, 0, 0, n, n);
  g.save();
  g.resetTransform();
  g.drawImage(hard.canvas, 0, 0);
  g.restore();
}
function radialPaint(g, k) {
  const gain = +$("strength").value / 100;
  for (const [id, x, y, rx, ry, angle, color, a] of project.radial[k]) {
    g.save();
    g.clip(shapes.fill[id], "evenodd");
    g.translate(x, y);
    g.rotate(angle);
    g.scale(rx, ry);
    const r = g.createRadialGradient(0, 0, 0, 0, 0, 1);
    for (let i = 0; i <= 16; i++) {
      const t = i / 16;
      const value = Math.round(a * (1 - t) * (1 - t) * (1 + 2 * t));
      r.addColorStop(t, color + value.toString(16).padStart(2, "0"));
    }
    g.globalAlpha *= gain;
    g.fillStyle = r;
    g.fillRect(-1, -1, 2, 2);
    g.restore();
  }
}
let eventIndex = -1;
function junction(step) {
  const events = data[idx].events;
  if (!events?.length || !project) return;
  eventIndex = (eventIndex + step + events.length) % events.length;
  const event = events[eventIndex],
    [x, y] = event.xy;
  scale = 17;
  tx = 0.5 - (scale * x) / 960;
  ty = 0.5 - (scale * y) / 960;
  $("single").value = "stroke";
  $("junction").textContent =
    eventIndex +
    1 +
    "/" +
    events.length +
    " · " +
    (event.kind === "join" ? "端点续接" : event.kind + " 形换接");
  inspect();
}
function markBranches(g, z) {
  const e = data[idx]?.events?.[eventIndex];
  if (!e || !$("branches").checked) return;
  const ids = $("level").value === "fair" ? e.old : e.new;
  ids.forEach((i, j) => {
    g.fillStyle = j ? "#087dce" : "#d94125";
    g.fill(shapes.stroke[i]);
  });
  g.beginPath();
  g.arc(...e.xy, 3.5, 0, 2 * Math.PI);
  g.lineWidth = 1.4 / z;
  g.strokeStyle = "#008a71";
  g.stroke();
}

let spot = null;
function selectSpot() {
  const key = $("spot").value;
  inspect();
  $("spot").value = key;
  if (!key || !project?.radial) return;
  const [k, index] = key.split("/");
  spot = project.radial[k][+index];
  $("single").value = k;
  $("spotTools").hidden = false;
  $("spotColor").value = spot[6];
  $("spotAlpha").value = spot[7];
  $("rx").value = spot[3];
  $("ry").value = spot[4];
  $("angle").value = spot[5];
  $("radial").checked = true;
  scale = Math.max(2, Math.min(9, 320 / Math.max(spot[3], spot[4])));
  tx = 0.5 - (scale * spot[1]) / 960;
  ty = 0.5 - (scale * spot[2]) / 960;
  $("selected").textContent = "中图拖动光斑中心";
  queue();
}
function resetSpots() {
  spot = null;
  $("spotTools").hidden = true;
  $("spot").replaceChildren(new Option("编辑光斑", ""));
  $("spot").disabled = !project?.radial;
  if (!project?.radial) return;
  for (const k of ["shadow", "highlight"]) {
    project.radial[k].forEach((p, i) => {
      $("spot").add(
        new Option(
          (k === "shadow" ? "暗" : "亮") +
            " " +
            (i + 1) +
            " · 底色 " +
            (p[0] + 1),
          k + "/" + i,
        ),
      );
    });
  }
}
function drawSpot(g, z) {
  if (!spot) return;
  g.save();
  g.strokeStyle = "#00a599";
  g.lineWidth = 1.8 / z;
  g.beginPath();
  g.ellipse(...spot.slice(1, 6), 0, Math.PI * 2);
  g.stroke();
  g.beginPath();
  g.arc(spot[1], spot[2], 6 / z, 0, Math.PI * 2);
  g.fillStyle = "#fff";
  g.fill();
  g.stroke();
  g.restore();
}
function resizeSpot() {
  if (!spot) return;
  spot.splice(
    3,
    5,
    +$("rx").value,
    +$("ry").value,
    +$("angle").value,
    $("spotColor").value,
    +$("spotAlpha").value,
  );
  $("size").textContent =
    (JSON.stringify(project).length / 1024).toFixed(1) + " KiB";
  queue();
}
