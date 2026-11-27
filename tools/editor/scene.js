import { drawWorld, fitWorld } from "./world_map.js";
import { S, $, level, visible, bounds, selected } from "./state.js";
export const canvas = $("canvas"),
  ctx = canvas.getContext("2d");
export const art = new Map();
export function panes() {
  const width = canvas.clientWidth,
    height = canvas.clientHeight;
  return S.stacked
    ? [
        { timeline: "moss", x: 0, y: 0, w: width, h: height / 2 },
        { timeline: "lab", x: 0, y: height / 2, w: width, h: height / 2 },
      ]
    : [{ timeline: S.timeline, x: 0, y: 0, w: width, h: height }];
}
export function screen(x, y, pane) {
  return [
    (x - S.camera.x) * S.zoom,
    pane.y + pane.h - (y - S.camera.y) * S.zoom,
  ];
}
export function world(x, y) {
  const pane = panes().find((p) => y >= p.y && y <= p.y + p.h) || panes()[0];
  return {
    x: x / S.zoom + S.camera.x,
    y: (pane.y + pane.h - y) / S.zoom + S.camera.y,
    pane,
  };
}
export function rect(x, y, w, h, fill, stroke, pane) {
  const [sx, sy] = screen(x, y + h, pane);
  ctx.fillStyle = fill;
  ctx.fillRect(sx, sy, w * S.zoom, h * S.zoom);
  if (stroke) {
    ctx.strokeStyle = stroke;
    ctx.lineWidth = 1;
    ctx.strokeRect(sx, sy, w * S.zoom, h * S.zoom);
  }
}
export function line(points, color, pane, width = 1) {
  if (!points.length) return;
  ctx.beginPath();
  points.forEach((p, i) =>
    i ? ctx.lineTo(...screen(...p, pane)) : ctx.moveTo(...screen(...p, pane)),
  );
  ctx.strokeStyle = color;
  ctx.lineWidth = width;
  ctx.stroke();
}
function vector(shapes, x, y, w, h, pane, rotation = 0) {
  for (const shape of shapes) {
    const angle = (rotation * Math.PI) / 180,
      c = Math.cos(angle),
      s = Math.sin(angle);
    const points = shape.points.map(([px, py]) => {
      let dx = (px - 0.5) * w,
        dy = (0.5 - py) * h;
      return [x + w / 2 + dx * c - dy * s, y + h / 2 + dx * s + dy * c];
    });
    ctx.globalAlpha = shape.opacity ?? 1;
    const color = `rgb(${shape.color.join(",")})`;
    if (shape.kind === "polygon") {
      ctx.beginPath();
      points.forEach((p, i) =>
        i
          ? ctx.lineTo(...screen(...p, pane))
          : ctx.moveTo(...screen(...p, pane)),
      );
      ctx.closePath();
      ctx.fillStyle = color;
      ctx.fill();
    } else line(points, color, pane);
  }
  ctx.globalAlpha = 1;
}
function drawObject(o, pane) {
  const b = bounds(o),
    past = pane.timeline === "lab",
    entry = S.catalog.find((e) => e.kind === o.type),
    color = entry?.color || "#9aaebb";
  if (o.type === "wire") {
    line(o.route || [], S.selection.has(o.id) ? "#fff2ac" : "#8fc5b2", pane, 2);
    return;
  }
  if (o.artwork && art.has(o.artwork)) {
    const artwork = art.get(o.artwork);
    const settings = o.settings || {};
    let frame = Math.floor(performance.now() / 1000 * (settings.fps ?? 6)) + (settings.frame || 0);
    if (artwork.animation) frame = settings.loop === false ? Math.max(0, Math.min(artwork.animation.length - 1, frame)) : ((frame % artwork.animation.length) + artwork.animation.length) % artwork.animation.length;
    vector(
      artwork.animation ? artwork.animation[frame] : artwork.shapes,
      o.x,
      o.y,
      o.type === "actor" ? b.w : o.art_width || b.w,
      o.type === "actor" ? b.h : o.art_height || b.h,
      pane,
      o.rotation || 0,
    );
    return;
  }
  if (o.type === "rat" && art.has(o.sleeping ? "sleep" : "wake")) {
    const data = art.get(o.sleeping ? "sleep" : "wake"),
      h = 17,
      w = h * data.aspect;
    vector(data.shapes, o.x + 6 - w * 0.5, o.y, w, h, pane);
    return;
  }
  if (o.type === "particles") {
    const settings = o.particle_settings || {},
      mean = (v) => (Array.isArray(v) ? (v[0] + v[1]) / 2 : v),
      t = performance.now() / 1000,
      life = mean(settings.lifetime ?? 2),
      count = Math.min(
        50,
        Math.max(o.burst || 0, Math.ceil((o.rate || 0) * life)),
      ),
      color = settings.color || [180, 200, 160];
    ctx.globalAlpha = mean(settings.opacity ?? 0.6);
    for (let i = 0; i < count; i++) {
      const age = (t + i * 0.617) % Math.max(0.1, life),
        vx = mean(settings.velocity_x ?? 0) + Math.sin(i * 7) * 0.4,
        vy = mean(settings.velocity_y ?? 2),
        gravity = mean(settings.gravity ?? 0);
      rect(
        o.x + vx * age,
        o.y + vy * age - gravity * age * age * 0.5,
        0.3,
        0.3,
        `rgb(${color.join(",")})`,
        null,
        pane,
      );
    }
    ctx.globalAlpha = 1;
    return;
  }
  if (o.type === "piston") {
    const a = ((o.rotation || 0) * Math.PI) / 180,
      c = Math.cos(a),
      s = Math.sin(a),
      cx = b.x + b.w / 2,
      cy = b.y + b.h / 2;
    line(
      [
        [o.x + 7, o.floor ?? o.y + 2],
        [cx, cy],
      ],
      "#647f88",
      pane,
      Math.max(2, S.zoom * 1.1),
    );
    const points = [
      [-7, -2],
      [7, -2],
      [7, 2],
      [-7, 2],
    ].map(([x, y]) => [cx + x * c - y * s, cy + x * s + y * c]);
    ctx.beginPath();
    points.forEach((point, i) =>
      i
        ? ctx.lineTo(...screen(...point, pane))
        : ctx.moveTo(...screen(...point, pane)),
    );
    ctx.closePath();
    ctx.fillStyle = color;
    ctx.fill();
    ctx.strokeStyle = "#d4d8b9";
    ctx.stroke();
    return;
  }
  if (o.type === "decoration") {
    if (o.kind === "plant") {
      for (let i = 0; i < 4; i++)
        line(
          [
            [o.x + i, o.y],
            [
              o.x + i + Math.sin(i + performance.now() / 1000) * 0.5,
              o.y + 3 + i,
            ],
          ],
          "#75a65e",
          pane,
        );
      return;
    }
    if (["writing", "blood", "sign", "broken_sign"].includes(o.kind)) {
      const [x, y] = screen(o.x, o.y + 5, pane);
      ctx.font = `${Math.max(10, S.zoom * 2)}px monospace`;
      ctx.fillStyle = o.kind === "blood" ? "#a34a48" : "#8cb2ad";
      ctx.fillText(o.text || "UNLIM8TED", x, y);
      return;
    }
  }
  const [cx, cy] = screen(o.x + b.w / 2, o.y + b.h / 2, pane);
  ctx.save();
  ctx.translate(cx, cy);
  ctx.rotate((-(o.rotation || 0) * Math.PI) / 180);
  ctx.translate(-cx, -cy);
  if (o.type === "block") {
    rect(o.x, o.y, b.w, b.h, past ? "#bdcbd0" : "#667778", "#a5b7ae", pane);
    for (let x = Math.ceil(o.x / 12) * 12; x < o.x + b.w; x += 12)
      line(
        [
          [x, o.y],
          [x, o.y + b.h],
        ],
        past ? "#8298a3" : "#34494b",
        pane,
      );
  } else if (o.type === "plate") {
    rect(o.x, o.y, 9, 1, "#485961", "#9aada6", pane);
    rect(o.x + 0.7, o.y + 1, 7.6, 0.55, "#d69d71", null, pane);
  } else if (o.type === "door") {
    rect(o.x - 0.4, o.y, 5.8, 7.8, "#252f35", "#abbcc0", pane);
    rect(o.x + 0.3, o.y + 0.3, 4.4, 6.6, "#607c87", "#859ca6", pane);
    rect(o.x + 1, o.y + 4, 2.8, 1, "#243b43", null, pane);
    rect(o.x + 3.7, o.y + 2, 0.4, 1, "#e4c87d", null, pane);
  } else if (o.type === "box") {
    rect(
      o.x,
      o.y,
      5,
      5,
      o.timebox ? "#287f4a" : "#a5753e",
      o.timebox ? "#82fca3" : "#e3bf7f",
      pane,
    );
    line(
      [
        [o.x, o.y],
        [o.x + 5, o.y + 5],
      ],
      "#d6c78f",
      pane,
    );
    line(
      [
        [o.x, o.y + 5],
        [o.x + 5, o.y],
      ],
      "#d6c78f",
      pane,
    );
  } else if (o.type === "tunnel") {
    rect(o.x, o.y, b.w, b.h, "#5b4532", "#a48762", pane);
  } else {
    rect(o.x, o.y, b.w, b.h, color + "55", color, pane);
    const [x, y] = screen(o.x, o.y + b.h + 1, pane);
    ctx.font = "10px monospace";
    ctx.fillStyle = "#b9c9c5";
    ctx.fillText(o.entity_class || o.kind || o.type, x, y);
  }
  ctx.restore();
}
export function draw() {
  if (!S.doc) return;
  const ratio = devicePixelRatio || 1,
    w = canvas.clientWidth,
    h = canvas.clientHeight;
  if (
    canvas.width !== Math.round(w * ratio) ||
    canvas.height !== Math.round(h * ratio)
  ) {
    canvas.width = Math.round(w * ratio);
    canvas.height = Math.round(h * ratio);
  }
  ctx.setTransform(ratio, 0, 0, ratio, 0, 0);
  ctx.clearRect(0, 0, w, h);
  if (S.view === "world") {
    drawWorld(ctx, canvas);
    return;
  }
  for (const pane of panes()) {
    ctx.save();
    ctx.beginPath();
    ctx.rect(pane.x, pane.y, pane.w, pane.h);
    ctx.clip();
    ctx.fillStyle = pane.timeline === "lab" ? "#1b303a" : "#101f1c";
    ctx.fillRect(0, pane.y, pane.w, pane.h);
    const left = S.camera.x,
      right = left + pane.w / S.zoom,
      bottom = S.camera.y,
      top = bottom + pane.h / S.zoom;
    const grid = S.zoom < 2 ? 20 : 10;
    for (let x = Math.floor(left / grid) * grid; x < right; x += grid)
      line(
        [
          [x, bottom],
          [x, top],
        ],
        "#a0b9b911",
        pane,
      );
    for (let y = Math.floor(bottom / grid) * grid; y < top; y += grid)
      line(
        [
          [left, y],
          [right, y],
        ],
        "#a0b9b911",
        pane,
      );
    const objects = level().objects.filter((o) => visible(o, pane.timeline));
    for (const o of objects) {
      const b = bounds(o);
      if (o.type !== "wire" && (b.x + b.w < left - 20 || b.x > right + 20))
        continue;
      drawObject(o, pane);
    }
    const [spawnX, spawnY] = level().checkpoint;
    line(
      [
        [spawnX - 1, spawnY],
        [spawnX + 1, spawnY + 5],
        [spawnX + 3, spawnY],
      ],
      "#e9bd72",
      pane,
      2,
    );
    for (const o of selected().filter((o) => visible(o, pane.timeline))) {
      const b = bounds(o);
      rect(b.x, b.y, b.w, b.h, "#ffffff08", "#e9e3a7", pane);
      if (["block", "tunnel", "decoration"].includes(o.type)) {
        const [hx, hy] = screen(o.x + b.w, o.y + b.h, pane);
        ctx.fillStyle = "#e9e3a7";
        ctx.fillRect(hx - 3, hy - 3, 6, 6);
      }
      if (o.type === "wire")
        for (const [index, point] of (o.route || []).entries()) {
          const [x, y] = screen(...point, pane);
          ctx.beginPath();
          ctx.arc(x, y, 5, 0, Math.PI * 2);
          ctx.fillStyle = index === S.wirePoint ? "#ffba7f" : "#dce9b2";
          ctx.fill();
        }
    }
    ctx.fillStyle = "#101a1feb";
    ctx.fillRect(0, pane.y, pane.w, 25);
    ctx.fillStyle = pane.timeline === "moss" ? "#bdcfaa" : "#b1d8ed";
    ctx.font = "bold 12px sans-serif";
    ctx.fillText(
      pane.timeline === "moss" ? "PRESENT / RUINS" : "PAST / LABORATORY",
      12,
      pane.y + 17,
    );
    ctx.restore();
    ctx.strokeStyle = "#58766f";
    ctx.strokeRect(0, pane.y, pane.w, pane.h);
  }
  $("zoomLabel").textContent = S.zoom.toFixed(1) + "×";
}
export function fit() {
  if (S.view === "world") {
    fitWorld(canvas);
    draw();
    return;
  }
  const l = level(),
    pane = panes()[0];
  const low = Math.min(l.floor - 12, ...l.objects.map((o) => o.y)),
    high = Math.max(l.floor + 35, ...l.objects.map((o) => o.y + bounds(o).h));
  S.zoom = Math.max(
    0.4,
    Math.min((pane.w - 60) / (l.right - l.left), (pane.h - 60) / (high - low)),
  );
  S.camera = { x: l.left - 20 / S.zoom, y: low - 15 / S.zoom };
  draw();
}
export function hit(x, y, timeline) {
  const objects = level().objects.filter((o) => visible(o, timeline));
  objects.sort(
    (a, b) =>
      (S.selection.has(a.id) ? -1 : a.type === "block" ? 2 : 0) -
      (S.selection.has(b.id) ? -1 : b.type === "block" ? 2 : 0),
  );
  return objects.find((o) => {
    if (o.type === "wire")
      return nearestSegment(o.route || [], x, y).distance < 5 / S.zoom;
    const b = bounds(o),
      angle = (-(o.rotation || 0) * Math.PI) / 180,
      dx = x - (b.x + b.w / 2),
      dy = y - (b.y + b.h / 2),
      px = dx * Math.cos(angle) - dy * Math.sin(angle),
      py = dx * Math.sin(angle) + dy * Math.cos(angle);
    return Math.abs(px) <= b.w / 2 && Math.abs(py) <= b.h / 2;
  });
}
export function nearestSegment(points, x, y) {
  let result = { distance: Infinity, index: 1, point: [x, y] };
  for (let i = 1; i < points.length; i++) {
    const a = points[i - 1],
      b = points[i],
      dx = b[0] - a[0],
      dy = b[1] - a[1],
      t = Math.max(
        0,
        Math.min(
          1,
          ((x - a[0]) * dx + (y - a[1]) * dy) / (dx * dx + dy * dy || 1),
        ),
      ),
      point = [a[0] + t * dx, a[1] + t * dy],
      distance = Math.hypot(x - point[0], y - point[1]);
    if (distance < result.distance) result = { distance, index: i, point };
  }
  return result;
}
