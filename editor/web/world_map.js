import {
  S,
  $,
  bounds,
  copy,
  remember,
  changed,
  notify,
  refresh,
  snap,
} from "./state.js";
const mapOffset = section => section.scene === "origin" ? 180 : 0;
import {levelFields} from './level_settings.js';
export function sectionBounds(section) {
  let left = section.left, right = section.right, bottom = section.floor - 12,
    top = section.floor + 36;
  for (const object of section.objects) {
    const b = bounds(object);
    left = Math.min(left, b.x);
    right = Math.max(right, b.x+b.w);
    bottom = Math.min(bottom, b.y);
    top = Math.max(top, b.y + b.h);
    if (object.type === "piston") bottom = Math.min(bottom, object.floor - 20);
  }
  return {
    x: left,
    y: bottom + mapOffset(section),
    w: right - left,
    h: top - bottom,
  };
}
export function moveSections(ids, dx, dy) {
  const moving = S.doc.levels.filter((section) => ids.has(section.id)),
    objects = new Set(
      moving.flatMap((section) => section.objects.map((o) => o.id)),
    ),
    plates = new Set(
      moving.flatMap((section) =>
        section.objects.filter((o) => o.type === "plate").map((o) => o.name),
      ),
    );
  for (const section of moving) {
    if ("origin_x" in section) section.origin_x += dx;
    if ("origin_y" in section) section.origin_y += dy;
    section.left += dx;
    section.right += dx;
    section.floor += dy;
    section.checkpoint = [
      section.checkpoint[0] + dx,
      section.checkpoint[1] + dy,
    ];
    if (section.exit_y != null) section.exit_y += dy;
    for (const object of section.objects) {
      object.x += dx;
      object.y += dy;
      if (object.type === "terrain") {object.points=object.points.map(([x,y])=>[x+dx,y+dy]);object.bottom+=dy;}
      if (typeof object.floor === "number") object.floor += dy;
      if (object.entity_class === "HouseFurniture") object.settings.floor = (object.settings.floor ?? section.floor-dy)+dy;
      if (typeof object.trigger_x === "number") object.trigger_x += dx;
      if (object.checkpoint)
        object.checkpoint = [
          object.checkpoint[0] + dx,
          object.checkpoint[1] + dy,
        ];
      if (object.route)
        object.route = object.route.map(([x, y]) => [x + dx, y + dy]);
      if (object.trapped_region)
        object.trapped_region = [
          object.trapped_region[0] + dx,
          object.trapped_region[1] + dx,
          object.trapped_region[2] + dy,
        ];
      if (
        object.type === "actor" &&
        object.entity_class === "Terrain" &&
        object.settings?.points
      )
        { object.settings.points = object.settings.points.map(([x, y]) => [x + dx,y + dy]);
          if ("depth" in object.settings) object.settings.depth -= dy;
        }
    }
  }
  for (const section of S.doc.levels)
    for (const wire of section.objects) {
      if (wire.type !== "wire" || objects.has(wire.id) || !wire.route?.length)
        continue;
      if (plates.has(wire.source)) {
        wire.route[0][0] += dx;
        wire.route[0][1] += dy;
      }
      if (objects.has(wire.target)) {
        const last = wire.route.length - 1;
        wire.route[last][0] += dx;
        wire.route[last][1] += dy;
      }
    }
}
export function mapPoint(canvas, event) {
  const r = canvas.getBoundingClientRect();
  return {
    x: (event.clientX - r.left) / S.mapZoom + S.mapCamera.x,
    y:
      (canvas.clientHeight - event.clientY + r.top) / S.mapZoom + S.mapCamera.y,
  };
}
export function mapScreen(canvas, x, y) {
  return [
    (x - S.mapCamera.x) * S.mapZoom,
    canvas.clientHeight - (y - S.mapCamera.y) * S.mapZoom,
  ];
}
export function hitSection(point) {
  return S.doc.levels
    .map((section, index) => ({ section, index, b: sectionBounds(section) }))
    .reverse()
    .find(
      ({ b }) =>
        point.x >= b.x &&
        point.x <= b.x + b.w &&
        point.y >= b.y &&
        point.y <= b.y + b.h,
    );
}
export function fitWorld(canvas, selection = false) {
  const list = S.doc.levels.filter(
    (level) => !selection || S.mapSelection.has(level.id),
  );
  if (!list.length) return;
  const boxes = list.map(sectionBounds),
    left = Math.min(...boxes.map((b) => b.x)),
    right = Math.max(...boxes.map((b) => b.x + b.w)),
    bottom = Math.min(...boxes.map((b) => b.y)),
    top = Math.max(...boxes.map((b) => b.y + b.h));
  S.mapZoom = Math.max(
    0.04,
    Math.min(
      (canvas.clientWidth - 100) / (right - left),
      (canvas.clientHeight - 100) / (top - bottom),
      6,
    ),
  );
  S.mapCamera = {
    x: (left + right) / 2 - canvas.clientWidth / (2 * S.mapZoom),
    y: (bottom + top) / 2 - canvas.clientHeight / (2 * S.mapZoom),
  };
}
export function drawWorld(ctx, canvas) {
  const w = canvas.clientWidth,
    h = canvas.clientHeight;
  ctx.fillStyle = "#101a20";
  ctx.fillRect(0, 0, w, h);
  const step = S.mapZoom < 0.4 ? 200 : S.mapZoom < 1 ? 100 : 20;
  ctx.strokeStyle = "#aac7c510";
  ctx.lineWidth = 1;
  for (
    let x = Math.floor(S.mapCamera.x / step) * step;
    x < S.mapCamera.x + w / S.mapZoom;
    x += step
  ) {
    const [sx] = mapScreen(canvas, x, 0);
    ctx.beginPath();
    ctx.moveTo(sx, 0);
    ctx.lineTo(sx, h);
    ctx.stroke();
  }
  for (
    let y = Math.floor(S.mapCamera.y / step) * step;
    y < S.mapCamera.y + h / S.mapZoom;
    y += step
  ) {
    const [, sy] = mapScreen(canvas, 0, y);
    ctx.beginPath();
    ctx.moveTo(0, sy);
    ctx.lineTo(w, sy);
    ctx.stroke();
  }
  for (const [index, section] of S.doc.levels.entries()) {
    const offset = mapOffset(section);
    const b = sectionBounds(section),
      [x, y] = mapScreen(canvas, b.x, b.y + b.h),
      width = b.w * S.mapZoom,
      height = b.h * S.mapZoom,
      selected = S.mapSelection.has(section.id);
    ctx.fillStyle = selected ? "#30493c" : "#1d3038";
    ctx.fillRect(x, y, width, height);
    ctx.save();
    ctx.beginPath();
    ctx.rect(x, y, width, height);
    ctx.clip();
    for (const object of section.objects) {
      if (object.type === "wire") {
        const route = object.route || [];
        ctx.beginPath();
        route.forEach(([px, py], i) =>
          i
            ? ctx.lineTo(...mapScreen(canvas, px, py + offset))
            : ctx.moveTo(...mapScreen(canvas, px, py + offset)),
        );
        ctx.strokeStyle = "#77a99b";
        ctx.lineWidth = 1;
        ctx.stroke();
        continue;
      }
      const a = bounds(object),
        [px, py] = mapScreen(canvas, a.x, a.y + a.h + offset);
      const both = !object.timelines || object.timelines.length === 2;
      ctx.fillStyle =
        object.type === "block"
          ? "#7b9295"
          : object.type === "box"
            ? "#c5a269"
            : both
              ? "#92b0a0"
              : object.timelines?.includes("lab")
                ? "#80bbd1"
                : "#9ca977";
      ctx.fillRect(
        px,
        py,
        Math.max(1, a.w * S.mapZoom),
        Math.max(1, a.h * S.mapZoom),
      );
    }
    ctx.restore();
    ctx.strokeStyle = selected ? "#d3eab2" : "#658c8c";
    ctx.lineWidth = selected ? 2 : 1;
    ctx.strokeRect(x, y, width, height);
    ctx.fillStyle = selected ? "#d3eab2" : "#b4d0cb";
    ctx.font = "bold 12px Segoe UI";
    ctx.fillText(
      (section.scene === "origin" ? 1 : index + 2) + ". " + section.name.replace(/^Level 1 \/ /, ""),
      x + 3,
      y - 7,
      Math.max(75, width),
    );
    if (width > 110) {
      ctx.font = "10px monospace";
      ctx.fillText(
        `${Math.round(section.left)}, ${Math.round(section.floor)} · ${section.objects.length} objects`,
        x + 4,
        y + 13,
        width - 8,
      );
    }
    const [sx, sy] = mapScreen(canvas, section.checkpoint[0], section.checkpoint[1] + offset);
    ctx.fillStyle = "#f4c788";
    ctx.beginPath();
    ctx.arc(sx, sy, 3, 0, Math.PI * 2);
    ctx.fill();
  }
  $("zoomLabel").textContent = "World · " + S.mapZoom.toFixed(2) + "×";
  if(drag?.mode==="marquee"){
    const [x,y]=mapScreen(canvas,drag.point.x,drag.point.y),[a,b]=mapScreen(canvas,drag.end.x,drag.end.y);
    ctx.fillStyle="#b9d49b22";ctx.strokeStyle="#c8e8a4";ctx.fillRect(x,y,a-x,b-y);ctx.strokeRect(x,y,a-x,b-y);
  }
}
let drag = null;
export function worldDown(canvas, event, space) {
  const point = mapPoint(canvas, event);
  if (event.button === 1 || space) {
    drag = {
      mode: "pan",
      point: copy(point),
      camera: copy(S.mapCamera),
      client: [event.clientX, event.clientY],
    };
    return;
  }
  if (event.button !== 0) return;
  const checkpoint=S.doc.levels.find(section=>Math.hypot((point.x-section.checkpoint[0])*S.mapZoom,(point.y-section.checkpoint[1]-mapOffset(section))*S.mapZoom)<9);
  if(checkpoint){remember();S.mapSelection=new Set([checkpoint.id]);S.current=S.doc.levels.indexOf(checkpoint);drag={mode:'checkpoint',section:checkpoint,recorded:true};refresh();return;}
  const found = hitSection(point);
  if (!found) {
    if (!event.shiftKey) S.mapSelection.clear();
    drag={mode:"marquee",point,end:point,initial:new Set(S.mapSelection)};
    refresh();
    return;
  }
  if (event.shiftKey) {
    S.mapSelection.has(found.section.id)
      ? S.mapSelection.delete(found.section.id)
      : S.mapSelection.add(found.section.id);
  } else if (!S.mapSelection.has(found.section.id))
    S.mapSelection = new Set([found.section.id]);
  S.current = found.index;
  drag = {
    mode: "move",
    point,
    applied: [0, 0],
    recorded: false,
    ids: new Set(S.mapSelection),
  };
  refresh();
}
export function worldMove(canvas, event) {
  const point = mapPoint(canvas, event);
  $("coordinates").textContent =
    `WORLD / ${point.x.toFixed(0)}, ${point.y.toFixed(0)}`;
  if (!drag) return;
  if(drag.mode==='checkpoint'){drag.section.checkpoint=[snap(point.x),snap(point.y-mapOffset(drag.section))];S.dirty=true;return;}
  if(drag.mode==="marquee"){
    drag.end=point;S.mapSelection=new Set(drag.initial);
    const left=Math.min(point.x,drag.point.x),right=Math.max(point.x,drag.point.x),bottom=Math.min(point.y,drag.point.y),top=Math.max(point.y,drag.point.y);
    for(const section of S.doc.levels){const b=sectionBounds(section);if(b.x>=left&&b.x+b.w<=right&&b.y>=bottom&&b.y+b.h<=top)S.mapSelection.add(section.id);}
    return;
  }
  if (drag.mode === "pan") {
    S.mapCamera.x =
      drag.camera.x - (event.clientX - drag.client[0]) / S.mapZoom;
    S.mapCamera.y =
      drag.camera.y + (event.clientY - drag.client[1]) / S.mapZoom;
    return;
  }
  const dx = snap(point.x - drag.point.x),
    dy = snap(point.y - drag.point.y);
  if (!drag.recorded && Math.hypot(dx * S.mapZoom, dy * S.mapZoom) > 3) {
    remember();
    drag.recorded = true;
  }
  if (drag.recorded) {
    moveSections(drag.ids, dx - drag.applied[0], dy - drag.applied[1]);
    drag.applied = [dx, dy];
    S.dirty = true;
  }
}
export function worldUp() {
  if (drag?.recorded) changed();
  drag = null;
}
export function worldWheel(canvas, event) {
  event.preventDefault();
  const point = mapPoint(canvas, event),
    r = canvas.getBoundingClientRect(),
    px = event.clientX - r.left,
    py = event.clientY - r.top;
  S.mapZoom = Math.max(
    0.04,
    Math.min(12, S.mapZoom * Math.exp(-event.deltaY * 0.0015)),
  );
  S.mapCamera.x = point.x - px / S.mapZoom;
  S.mapCamera.y = point.y - (canvas.clientHeight - py) / S.mapZoom;
}
export function sectionInspector(open) {
  $("fields").replaceChildren();
  const sections = S.doc.levels.filter((level) => S.mapSelection.has(level.id));
  $("selectedType").textContent =
    sections.length > 1
      ? sections.length + " sections"
      : sections[0]?.name || "World overview";
  if (!sections.length) {
    $("fields").textContent =
      "Select a section to move it. Double-click to edit its objects.";
    return;
  }
  const first = sections[0];
  for (const [label, key] of [
    ["World X", "left"],
    ["Floor Y", "floor"],
  ]) {
    const wrap = document.createElement("label");
    wrap.textContent = label;
    const input = document.createElement("input");
    input.type = "number";
    input.value = first[key];
    input.onchange = () => {
      const value = Number(input.value);
      if (!Number.isFinite(value)) return;
      remember();
      moveSections(
        new Set(sections.map((l) => l.id)),
        key === "left" ? value - first[key] : 0,
        key === "floor" ? value - first[key] : 0,
      );
      changed();
    };
    wrap.append(input);
    $("fields").append(wrap);
  }
  if (sections.length === 1) {
    levelFields($("fields"),first,{bounds:false});
    for (const [label,key] of [["Left movement edge","left"],["Right movement edge","right"]]) {
      const wrap=document.createElement("label"), input=document.createElement("input");
      wrap.textContent=label; input.type="number"; input.value=first[key];
      input.onchange=()=>{
        const value=Number(input.value);
        if (!Number.isFinite(value) || (key==="left" ? value>=first.right : value<=first.left)) { notify("Left edge must be before right edge",true);return; }
        remember(); first[key]=value; changed();
      };
      wrap.append(input); $("fields").append(wrap);
    }
    const help=document.createElement("p"); help.className="muted";
    help.textContent="Edges change the section bounds without moving geometry. The outermost left and right edges set the game's invisible movement walls.";
    $("fields").append(help);
  }
  const text = document.createElement("p");
  text.className = "muted";
  text.textContent =
    "Moves real game geometry, spawn points, mechanisms and wire routes. Undo restores the whole move.";
  $("fields").append(text);
  const edit = document.createElement("button");
  edit.textContent = "Zoom in & edit section";
  edit.onclick = () => open(S.doc.levels.indexOf(first));
  $("fields").append(edit);
}
