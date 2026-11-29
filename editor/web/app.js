import {initNodes, saveNodeDrafts, hasNodeChanges, openNodes, reloadNodeDrafts} from "./nodes.js";
import {initDocs} from './docs.js';
import {showLevelSettings} from './level_settings.js';
import { openArtEditor } from "./art_editor.js";
import {thumbnail,clearThumbnails} from "./palette_preview.js";
import {
  sectionBounds,
  fitWorld,
  mapPoint,
  hitSection,
  worldDown,
  worldMove,
  worldUp,
  worldWheel,
  sectionInspector,
} from "./world_map.js";
import {
  S,
  $,
  copy,
  level,
  all,
  selected,
  snap,
  uid,
  notify,
  remember,
  changed,
  refresh,
  undo,
  makeObject,
  connect,
  moveLinks,
  request,
  bounds,
  resizeObject,
  resizeHandles,
  terrainPoints,
  terrainBottom,
  syncTerrain,
  translateTerrain,
  visible,
  disconnectWire,
} from "./state.js";
import {
  canvas,
  ctx,
  draw,
  fit,
  screen,
  world,
  panes,
  hit,
  hits,
  nearestSegment,
  art,
} from "./scene.js";
import { inspect } from "./inspector.js";
let drag = null,
  space = false,
  wireStart = null,
  svgTarget = null;
function openSection(index) {
  if (S.view === "section")
    S.sectionCameras.set(level().id, {
      camera: copy(S.camera),
      zoom: S.zoom,
      left: level().left,
      floor: level().floor,
    });
  S.current = index;
  S.view = "section";
  S.selection.clear();
  S.activePoint = null;
  refresh();
  const cached = S.sectionCameras.get(level().id);
  if (cached) {
    S.camera = {
      x: cached.camera.x + level().left - cached.left,
      y: cached.camera.y + level().floor - cached.floor,
    };
    S.zoom = cached.zoom;
    draw();
  } else fit();
  notify("Editing " + level().name + " ? Escape returns to the world map");
}
function openWorld() {
  if (S.view === "section")
    S.sectionCameras.set(level().id, {
      camera: copy(S.camera),
      zoom: S.zoom,
      left: level().left,
      floor: level().floor,
    });
  S.view = "world";
  S.activePoint = null;
  fitWorld(canvas);
  S.mapSelection = new Set([level().id]);
  refresh();
  draw();
  notify("Drag sections to move game geometry. Double-click or Enter to edit.");
}
function palette() {
  clearThumbnails();
  const query = $("toolSearch").value.toLowerCase();
  $("tools").replaceChildren();
  const thumbnails=localStorage.getItem("asciicat.paletteView")!=="list";
  $("tools").classList.toggle("thumbnails",thumbnails);
  $("paletteThumbnails").classList.toggle("active",thumbnails);
  $("paletteList").classList.toggle("active",!thumbnails);
  for (const [index, entry] of S.catalog.entries()) {
    if (!(entry.label + " " + entry.class).toLowerCase().includes(query))
      continue;
    const button = document.createElement("button");
    const label=document.createElement("span");label.textContent=entry.label;
    if(thumbnails)button.append(thumbnail(entry));button.append(label);
    button.title=entry.label+" — click, then click the level to place";
    button.classList.toggle("active", S.tool === index);
    button.onclick = () => {
      if(S.view==="world")openSection(S.current);
      S.tool = entry.kind === "wire" ? "wire" : index;
      wireStart = null;
      palette();
      notify(
        entry.kind === "wire"
          ? "Click a pressure plate, then a target."
          : "Click a timeline to place " + entry.label,
      );
    };
    $("tools").append(button);
  }
}
function list() {
  $("objects").replaceChildren();
  if (S.view === "world") {
    S.doc.levels.map((section,index)=>({section,index})).sort((a,b)=>(a.section.scene === "origin" ? -1 : 0)-(b.section.scene === "origin" ? -1 : 0)).forEach(({section,index}) => {
      const button = document.createElement("button");
      button.textContent = (section.scene === "origin" ? 1 : index + 2) + ". " + section.name.replace(/^Level 1 \/ /, "");
      button.classList.toggle("active", S.mapSelection.has(section.id));
      button.onclick = (e) => {
        if (!e.shiftKey) S.mapSelection.clear();
        S.mapSelection.add(section.id);
        S.current = index;
        refresh();
      };
      button.ondblclick = () => openSection(index);
      $("objects").append(button);
    });
    $("count").textContent = S.doc.levels.length;
    return;
  }
  const query = $("search").value.toLowerCase();
  for (const object of level().objects) {
    if (
      !(
        object.id +
        " " +
        object.type +
        " " +
        (object.name || "") +
        " " +
        (object.entity_class || "")
      )
        .toLowerCase()
        .includes(query)
    )
      continue;
    const b = document.createElement("button");
    b.textContent = object.name || object.entity_class || object.id;
    b.draggable = true;
    b.title = "Drag into the node graph to add a reference";
    b.ondragstart = event => {
      event.dataTransfer.setData("application/x-timecat-object",JSON.stringify({id:object.id,level:level().id}));
      event.dataTransfer.effectAllowed="copy";
    };
    b.classList.toggle("active", S.selection.has(object.id));
    b.onclick = (e) => {
      S.tool = "select";
      palette();
      if (!e.shiftKey) S.selection.clear();
      S.selection.has(object.id)
        ? S.selection.delete(object.id)
        : S.selection.add(object.id);
      refresh();
    };
    $("objects").append(b);
  }
  $("count").textContent = level().objects.length;
}
S.callbacks.refresh = () => {
  S.callbacks.levelChanged?.(level().id);
  S.callbacks.selectionChanged?.();
  $("level").replaceChildren();
  S.doc.levels.forEach((l, i) => {
    const option = document.createElement("option");
    option.value = i;
    option.textContent = l.name;
    $("level").append(option);
  });
  $("level").value = S.current;
  $("save").textContent = S.dirty ? "Save .timecat changes" : "Save .timecat";
  $("undo").disabled = !S.history.length;
  $("redo").disabled = !S.future.length;
  document.body.classList.toggle("world-view", S.view === "world");
  $("worldView").classList.toggle("active", S.view === "world");
  $("sectionView").classList.toggle("active", S.view === "section");
  $("listTitle").textContent = S.view === "world" ? "Sections" : "Objects";
  const hint = document.querySelector(".hint");
  if (hint)
    hint.textContent =
      S.view === "world"
        ? "Drag sections ? Shift selects more ? Double-click / Enter: edit ? Wheel: zoom ? Space-drag: pan"
        : "Escape: world map ? Shift-click: multi-select ? Wheel: zoom ? Space-drag: pan";
  list();
  if (S.view === "world") sectionInspector(openSection);
  else inspect();
  draw();
};
let savePromise=null;
function save(){
  if(savePromise)return savePromise;
  S.saving=true;S.saveEpoch=(S.saveEpoch||0)+1;
  savePromise=performSave().finally(()=>{S.saving=false;S.saveEpoch++;savePromise=null;});
  return savePromise;
}
async function performSave() {
  try {
    const snapshot=JSON.stringify(S.doc);
    const result = await request("/api/level", {
      method: "PUT",
      headers: { "If-Match": S.revision },
      body: snapshot,
    });
    S.revision = result.revision;
    const editedDuringSave=JSON.stringify(S.doc)!==snapshot;
    if(result.document&&!editedDuringSave)S.doc=result.document;
    const savedDocument=JSON.stringify(result.document||JSON.parse(snapshot));
    if(!editedDuringSave)await saveNodeDrafts(savedDocument);
    S.dirty = JSON.stringify(S.doc)!==savedDocument||hasNodeChanges();
    refresh();
    notify(S.dirty?'Saved; newer edits remain unsaved.':'Saved and formatted .timecat content.');
    return true;
  } catch (error) {
    notify(error.message, true);
    return false;
  }
}
async function reload() {
  if (S.dirty && !confirm("Discard unsaved edits and reload  .timecat content?"))
    return;
  try {
    const meta=await request('/api/project');
    S.doc=meta.document;
    S.revision = meta.revision;
    S.catalog = meta.catalog;
    S.catalog.splice(2, 0, {
      kind: "box",
      timebox: true,
      label: "Timebox",
      color: "#72c58b",
    });
    S.current = Math.min(S.current, S.doc.levels.length - 1);
    S.selection.clear();
    S.dirty = false;
    S.history = [];
    S.future = [];
    reloadNodeDrafts();
    palette();
    refresh();
    fit();
    $("source").textContent = meta.source;
    notify("Loaded .timecat levels");
    const names=[...new Set(S.doc.levels.flatMap(section=>section.objects.flatMap(object=>[object.artwork,object.artwork_past,object.artwork_present])).filter(Boolean))];
    const results=await Promise.allSettled(names.map(async name=>art.set(name,await request("/api/art?name="+encodeURIComponent(name)))));
    draw();
    const missing=results.filter(result=>result.status==="rejected").length;
    if(missing)notify(`Loaded levels. ${missing} artwork previews unavailable; objects can still be added.`,true);
  } catch (error) {
    notify(error.message, true);
  }
}
function remove() {
  const objects = selected();
  if (objects.length===1 && terrainPoints(objects[0]) && S.terrainPoint!==null) {
    const points=terrainPoints(objects[0]);
    if (points.length>2) {remember();points.splice(S.terrainPoint,1);S.terrainPoint=null;syncTerrain(objects[0]);changed();}
    return;
  }
  if (
    objects.length === 1 &&
    objects[0].type === "wire" &&
    S.wirePoint !== null
  ) {
    const wire = objects[0];
    if (wire.route.length > 2) {
      remember();
      wire.route.splice(S.wirePoint, 1);
      S.wirePoint = null;
      changed();
    }
    return;
  }
  const protectedIDs = new Set(
    S.doc.levels.flatMap((l) => Object.values(l.refs || {})),
  );
  if (objects.some((o) => protectedIDs.has(o.id))) {
    notify(
      "This selection contains a story reference. Move or configure it, but keep its ID.",
      true,
    );
    return;
  }
  remember();
  for (const wire of objects.filter((o) => o.type === "wire"))
    disconnectWire(wire);
  const ids = new Set(objects.map((o) => o.id)),
    names = new Set(
      objects.filter((o) => o.type === "plate").map((o) => o.name),
    );
  for (const l of S.doc.levels) {
    l.objects = l.objects.filter(
      (o) =>
        !ids.has(o.id) &&
        !(o.type === "wire" && (ids.has(o.target) || names.has(o.source))),
    );
    for (const o of l.objects) {
      if (o.inputs) o.inputs = o.inputs.filter((name) => !names.has(name));
      if (names.has(o.source)) {
        o.source = o.inputs?.[0] || "";
        if (o.type === "piston") o.inputs ??= [];
      }
    }
  }
  S.selection.clear();
  changed();
}
function paste() {
  if (!S.clipboard.length) return;
  remember();
  const objects = copy(S.clipboard),
    ids = new Map(),
    names = new Map();
  for (const o of objects) {
    ids.set(o.id, uid(o.type));
    if (o.type === "plate") names.set(o.name, uid("plate"));
  }
  for (const o of objects) {
    o.id = ids.get(o.id);
    o.x += 4;
    o.y += 2;
    translateTerrain(o,4,2);
    if (o.type === "piston") o.floor += 2;
    if (names.has(o.name)) o.name = names.get(o.name);
    if (names.has(o.source)) o.source = names.get(o.source);
    if (ids.has(o.target)) o.target = ids.get(o.target);
    if (o.inputs) o.inputs = o.inputs.map((name) => names.get(name) || name);
    if (o.route) o.route = o.route.map(([x, y]) => [x + 4, y + 2]);
    level().objects.push(o);
  }
  S.selection = new Set(objects.map((o) => o.id));
  changed();
}
function duplicate() {
  S.clipboard = copy(selected());
  paste();
}
function rotate(degrees) {
  if (!selected().length) return;
  remember();
  const objects = selected(),
    cx =
      objects.reduce((sum, o) => sum + bounds(o).x + bounds(o).w / 2, 0) /
      objects.length,
    cy =
      objects.reduce((sum, o) => sum + bounds(o).y + bounds(o).h / 2, 0) /
      objects.length,
    a = (degrees * Math.PI) / 180;
  for (const o of objects) {
    const b = bounds(o);
    if (o.type === "wire" && o.route) {
      o.route = o.route.map(([x, y]) => {
        const dx = x - cx,
          dy = y - cy;
        return [
          cx + dx * Math.cos(a) - dy * Math.sin(a),
          cy + dx * Math.sin(a) + dy * Math.cos(a),
        ];
      });
      o.rotation = 0;
      continue;
    }
    o.rotation = ((o.rotation || 0) + degrees) % 360;
    if (objects.length > 1) {
      const dx = b.x + b.w / 2 - cx,
        dy = b.y + b.h / 2 - cy;
      o.x += cx + dx * Math.cos(a) - dy * Math.sin(a) - (b.x + b.w / 2);
      const previousY = o.y;
      o.y += cy + dx * Math.sin(a) + dy * Math.cos(a) - (b.y + b.h / 2);
      if (o.type === "piston") o.floor += o.y - previousY;
    }
  }
  changed();
}

S.callbacks.importSVG = (target) => {
  svgTarget = target;
  $("svgFile").click();
};
$("svgFile").onchange = async (e) => {
  try {
    const file = e.target.files[0];
    if (!file) return;
    const svg = await file.text(),
      compiled = await request("/api/svg", {
        method: "POST",
        body: JSON.stringify({ svg }),
      });
    remember();
    let object = svgTarget;
    if (!object) {
      const pane = panes()[0],
        point = S.activePoint || {
          x: level().checkpoint[0] + 8,
          y: level().floor,
          pane,
        };
      object = makeObject(
        { kind: "python_art" },
        point.x,
        point.y,
        point.pane.timeline,
      );
      level().objects.push(object);
    }
    const width = object.art_width || bounds(object).w;
    Object.assign(object, {
      artwork: compiled.name,
      art_width: width,
      art_height: width / compiled.aspect,
    });
    art.set(compiled.name, compiled);
    S.selection = new Set([object.id]);
    S.tool = "select";
    palette();
    changed();
    notify(
      "Imported " +
        compiled.shapes.length +
        " primitive shapes" +
        (compiled.warnings.length ? " / " + compiled.warnings.join(", ") : ""),
    );
  } catch (error) {
    notify(error.message, true);
  } finally {
    e.target.value = "";
    svgTarget = null;
  }
};
function point(event, stable = false) {
  const r = canvas.getBoundingClientRect(),
    px = event.clientX - r.left,
    py = event.clientY - r.top,
    p = world(px, py);
  if (stable && drag?.pane) {
    p.pane = drag.pane;
    p.y = (drag.pane.y + drag.pane.h - py) / S.zoom + S.camera.y;
  }
  return p;
}
canvas.onpointerdown = (e) => {
  canvas.focus();
  canvas.setPointerCapture(e.pointerId);
  if (S.view === "world") {
    worldDown(canvas, e, space);
    draw();
    return;
  }
  const p = point(e);
  S.activePoint = p;
  S.wirePoint = null;
  if (e.button === 1 || space) {
    e.preventDefault();
    drag = {
      mode: "pan",
      client: [e.clientX, e.clientY],
      camera: copy(S.camera),
    };
    return;
  }
  if (e.button !== 0) return;
  if(Math.hypot((p.x-level().checkpoint[0])*S.zoom,(p.y-level().checkpoint[1])*S.zoom)<12){remember();drag={mode:'checkpoint',pane:p.pane};return;}
  if (S.tool === "wire") {
    const object = hit(p.x, p.y, p.pane.timeline);
    try {
      if (!wireStart) {
        if (object?.type !== "plate") throw Error("Start on a pressure plate.");
        wireStart = object;
        notify("Click the connected piston, door, or emitter.");
      } else {
        remember();
        const wire = connect(wireStart, object);
        S.selection = new Set([wire.id]);
        wireStart = null;
        S.tool = "select";
        changed();
      }
    } catch (error) {
      notify(error.message, true);
    }
    return;
  }
  if (typeof S.tool === "number") {
    const entry = S.catalog[S.tool];
    if (entry.kind === "spawn") {
      remember();
      level().checkpoint = [snap(p.x), snap(p.y)];
      changed();
      return;
    }
    if (entry.kind === "python_art") {
      S.callbacks.importSVG(null);
      return;
    }
    remember();
    const object = makeObject(entry, p.x, p.y, p.pane.timeline);
    level().objects.push(object);
    if (entry.asset && !art.has(entry.entity_class)) {
      request("/api/art?name=" + encodeURIComponent(entry.entity_class)).then(value => {
        art.set(entry.entity_class, value);
        draw();
      }).catch(error => notify(error.message));
    }
    S.selection = new Set([object.id]);
    changed();
    return;
  }
  for (const o of selected()) {
    if (terrainPoints(o) && visible(o,p.pane.timeline)) {
      const index=terrainPoints(o).findIndex(([x,y])=>Math.hypot(x-p.x,y-p.y)<8/S.zoom);
      if (index>=0) {
        remember();S.terrainPoint=index;drag={mode:"terrain",object:o,index,pane:p.pane};draw();return;
      }
    }
    if (o.type === "wire" && visible(o, p.pane.timeline)) {
      const index = (o.route || []).findIndex(
        (q) => Math.hypot(q[0] - p.x, q[1] - p.y) < 7 / S.zoom,
      );
      if (index >= 0) {
        S.wirePoint = index;
        remember();
        drag = { mode: "wire", object: o, index, pane: p.pane };
        draw();
        return;
      }
    }
    if (
      !["wire", "particles"].includes(o.type) &&
      selected().length === 1 && visible(o,p.pane.timeline) && !terrainPoints(o)
    ) {
      const b = bounds(o);
      const handle=resizeHandles(o).find(h=>Math.hypot(p.x-h.x,p.y-h.y)<7/S.zoom);
      if (handle) {
        remember();
        drag = { mode: "resize", object: o, original:copy(o), side:handle.side, bounds: b, pane: p.pane };
        return;
      }
    }
  }
  const edge=["left","right"].find(side=>Math.abs(p.x-level()[side])*S.zoom<7);
  if(edge){remember();drag={mode:"bounds",side:edge,pane:p.pane};notify(`Drag the ${edge} movement boundary`);return;}
  const candidates=hits(p.x,p.y,p.pane.timeline);
  const signature=level().id+":"+p.pane.timeline+":"+candidates.map(object=>object.id).join(",");
  const now=performance.now();
  const repeat=!e.shiftKey && clickCycle && clickCycle.signature===signature && now-clickCycle.time<1800 && Math.hypot(e.clientX-clickCycle.x,e.clientY-clickCycle.y)<6;
  const cycleIndex=repeat?(clickCycle.index+1)%Math.max(1,candidates.length):0;
  const clickObject=candidates[cycleIndex];
  const selectedUnderPointer=!e.shiftKey && candidates.find(item=>S.selection.has(item.id));
  const object=selectedUnderPointer || clickObject;
  const doubleTargetId=repeat && now-clickCycle.time<350 ? (clickCycle.selectedBeforeId || clickCycle.id) : object?.id;
  const selectedBeforeId=selected().find(item=>candidates.includes(item))?.id;
  clickCycle={signature,index:cycleIndex,id:object?.id,doubleTargetId,selectedBeforeId,time:now,x:e.clientX,y:e.clientY};
  if(object && candidates.length>1)notify(`Selected ${object.entity_class||object.type} (${cycleIndex+1}/${candidates.length}). Click again to select underneath.`);
  if (object) {
    if (!S.selection.has(object.id)) S.terrainPoint=null;
    if (e.shiftKey) {
      S.selection.has(object.id)
        ? S.selection.delete(object.id)
        : S.selection.add(object.id);
    } else if (!S.selection.has(object.id)) {
      S.selection = new Set([object.id]);
    }
    drag = {
      mode: "move",
      pendingSelection: selectedUnderPointer ? clickObject?.id : null,
      recorded: false,
      moved: false,
      start: p,
      pane: p.pane,
      objects: selected().map((o) => ({ object: o, start: copy(o) })),
    };
  } else {
    if (!e.shiftKey) S.selection.clear();
    drag = {
      mode: "marquee",
      start: p,
      current: p,
      add: e.shiftKey,
      pane: p.pane,
    };
  }
  refresh();
};
canvas.onpointermove = (e) => {
  if (S.view === "world") {
    worldMove(canvas, e);
    draw();
    return;
  }
  const p = point(e, true);
  $("coordinates").textContent =
    `${p.pane.timeline === "lab" ? "PAST" : "PRESENT"} / ${p.x.toFixed(1)}, ${p.y.toFixed(1)}`;
  if (!drag) return;
  if (drag.mode === "pan") {
    S.camera.x = drag.camera.x - (e.clientX - drag.client[0]) / S.zoom;
    S.camera.y = drag.camera.y + (e.clientY - drag.client[1]) / S.zoom;
    draw();
    return;
  }
  if(drag.mode==='checkpoint'){level().checkpoint=[snap(p.x),snap(p.y)];S.dirty=true;draw();return;}
  if (drag.mode === "wire") {
    drag.object.route[drag.index] = [snap(p.x), snap(p.y)];
    S.dirty = true;
    draw();
    return;
  }
  if (drag.mode === "terrain") {
    const points=terrainPoints(drag.object), index=drag.index;
    const left=index?points[index-1][0]+.1:-Infinity, right=index+1<points.length?points[index+1][0]-.1:Infinity;
    points[index]=[Math.max(left,Math.min(right,snap(p.x))),Math.max(terrainBottom(drag.object)+.25,snap(p.y))];
    syncTerrain(drag.object);S.dirty=true;draw();return;
  }
  if (drag.mode === "resize") {
    const b=drag.bounds,side=drag.side;
    const left=side.includes("left")?Math.min(snap(p.x),b.x+b.w-.25):b.x;
    const right=side.includes("right")?Math.max(snap(p.x),b.x+.25):b.x+b.w;
    const bottom=side.includes("bottom")?Math.min(snap(p.y),b.y+b.h-.25):b.y;
    const top=side.includes("top")?Math.max(snap(p.y),b.y+.25):b.y+b.h;
    const previous={x:drag.object.x,y:drag.object.y};
    Object.assign(drag.object,copy(drag.original));
    resizeObject(drag.object,right-left,top-bottom);
    const resized=bounds(drag.object),dx=left-resized.x,dy=bottom-resized.y;
    drag.object.x+=dx;drag.object.y+=dy;
    if(drag.object.type==="piston")drag.object.floor=drag.original.floor+drag.object.y-drag.original.y;
    moveLinks(drag.object,drag.object.x-previous.x,drag.object.y-previous.y);
    S.dirty = true;
    draw();
    return;
  }
  if(drag.mode==="bounds"){
    const l=level();l[drag.side]=drag.side==="left"?Math.min(snap(p.x),l.right-1):Math.max(snap(p.x),l.left+1);
    S.dirty=true;draw();return;
  }
  if (drag.mode === "move") {
    if(Math.hypot(p.x-drag.start.x,p.y-drag.start.y)*S.zoom<.5 && !drag.moved)return;
    if(!drag.recorded){remember();drag.recorded=true;}
    drag.moved=true;clickCycle=null;
    for (const { object: o, start } of drag.objects) {
      const x = snap(start.x + p.x - drag.start.x),
        y = snap(start.y + p.y - drag.start.y),
        dx = x - o.x,
        dy = y - o.y;
      o.x = x;
      o.y = y;
      translateTerrain(o,dx,dy);
      if (o.type === "wire")
        o.route = start.route?.map(([a, b]) => [
          a + x - start.x,
          b + y - start.y,
        ]);
      else moveLinks(o, dx, dy);
      if (o.type === "piston") o.floor = start.floor + y - start.y;
    }
    S.dirty = true;
    draw();
    return;
  }
  if (drag.mode === "marquee") {
    drag.current = p;
    draw();
    const [x, y] = screen(drag.start.x, drag.start.y, drag.start.pane),
      [a, b] = screen(p.x, p.y, drag.start.pane);
    ctx.fillStyle = "#b9d49b22";
    ctx.strokeStyle = "#c8e8a4";
    ctx.fillRect(x, y, a - x, b - y);
    ctx.strokeRect(x, y, a - x, b - y);
  }
};
canvas.onpointerup = () => {
  if (S.view === "world") {
    worldUp();
    refresh();
    return;
  }
  if (drag?.mode === "marquee") {
    const a = drag.start,
      b = drag.current;
    for (const o of level().objects.filter((o) =>
      visible(o, a.pane.timeline),
    )) {
      const q = bounds(o);
      if (
        q.x >= Math.min(a.x, b.x) &&
        q.x + q.w <= Math.max(a.x, b.x) &&
        q.y >= Math.min(a.y, b.y) &&
        q.y + q.h <= Math.max(a.y, b.y)
      )
        S.selection.add(o.id);
    }
  }
  if(drag?.mode === "move" && !drag.moved && drag.pendingSelection){S.selection=new Set([drag.pendingSelection]);const chosen=selected()[0];if(chosen)notify(`Selected ${chosen.entity_class||chosen.type}. Click again to select underneath; double-click edits artwork.`);}
  const edited = drag && (drag.mode === "move" ? drag.moved : ["wire", "resize", "terrain", "bounds", "checkpoint"].includes(drag.mode));
  drag = null;
  edited ? changed() : refresh();
};
canvas.oncontextmenu = (e) => e.preventDefault();
canvas.ondblclick = (e) => {
  if (S.view === "world") {
    const hit = hitSection(mapPoint(canvas, e));
    if (hit) openSection(hit.index);
    return;
  }
  const p = point(e),
    o = hits(p.x,p.y,p.pane.timeline).find(object=>object.id===clickCycle?.doubleTargetId) || selected().find(object=>hits(p.x,p.y,p.pane.timeline).includes(object)) || hit(p.x, p.y, p.pane.timeline);
  const terrain=selected().find(item=>terrainPoints(item));
  if (terrain) {
    const segment=nearestSegment(terrainPoints(terrain),p.x,p.y);
    if (Math.hypot(segment.point[0]-p.x,segment.point[1]-p.y)<10/S.zoom) {
      if (terrainPoints(terrain).some(([x,y])=>Math.hypot(x-segment.point[0],y-segment.point[1])<.1)) return;
      remember();terrainPoints(terrain).splice(segment.index,0,[segment.point[0],segment.point[1]]);S.terrainPoint=segment.index;syncTerrain(terrain);changed();return;
    }
  }
  if (o?.type === "wire") {
    remember();
    const segment = nearestSegment(o.route, p.x, p.y);
    o.route.splice(segment.index, 0, [
      snap(segment.point[0]),
      snap(segment.point[1]),
    ]);
    S.selection = new Set([o.id]);
    S.wirePoint = segment.index;
    changed();
  }
  if(o && o.type!=="wire" && !terrainPoints(o)){S.selection=new Set([o.id]);refresh();openArtEditor(o,p.pane.timeline);}
};
canvas.onwheel = (e) => {
  if (S.view === "world") {
    worldWheel(canvas, e);
    draw();
    return;
  }
  e.preventDefault();
  const r = canvas.getBoundingClientRect(),
    px = e.clientX - r.left,
    py = e.clientY - r.top,
    p = world(px, py);
  S.zoom = Math.max(0.3, Math.min(45, S.zoom * Math.exp(-e.deltaY * 0.0015)));
  S.camera.x = p.x - px / S.zoom;
  S.camera.y = p.y - (p.pane.y + p.pane.h - py) / S.zoom;
  draw();
};
$("save").onclick = save;
$("reload").onclick = reload;
$("fit").onclick = fit;
$("undo").onclick = () => undo();
$("redo").onclick = () => undo(true);
$("delete").onclick = remove;
$("duplicate").onclick = duplicate;
$("rotateLeft").onclick = () => rotate(-90);
$("rotateRight").onclick = () => rotate(90);
$("importSVG").onclick = () => S.callbacks.importSVG(null);
$("selectTool").onclick = () => {
  S.tool = "select";
  palette();
};
$("wireTool").onclick = () => {
  S.tool = "wire";
  wireStart = null;
  notify("Click a pressure plate, then its target.");
};
$("toolSearch").oninput = palette;
$("paletteThumbnails").onclick=()=>{localStorage.setItem("asciicat.paletteView","thumbnails");palette();};
$("paletteList").onclick=()=>{localStorage.setItem("asciicat.paletteView","list");palette();};
$("addObjects").onclick=()=>{$("toolSearch").value="";palette();$("toolSearch").scrollIntoView({block:"nearest"});$("toolSearch").focus();notify("Choose an object, then click the level to place it.");};
$("search").oninput = list;
$("snap").onchange = () => (S.snap = Math.max(0.05, Number($("snap").value)));
$("timeline").onchange = () => {
  S.stacked = $("timeline").value === "stacked";
  S.timeline = S.stacked ? "moss" : $("timeline").value;
  fit();
};
$("level").onchange = () => openSection(Number($("level").value));
$("worldView").onclick = openWorld;
$("sectionView").onclick = () => openSection(S.current);
$("levelSettings").onclick = () => showLevelSettings(level());
$("play").onclick = async () => {
  if (S.dirty && !(await save())) return;
  try {
    const pane = S.activePoint?.pane || panes()[0],
      spawn =
        $("fromCursor").checked && S.activePoint
          ? [snap(S.activePoint.x), snap(S.activePoint.y)]
          : null;
    await request("/api/playtest", {
      method: "POST",
      body: JSON.stringify({
        level: level().id,
        timeline: pane.timeline,
        spawn,
        mode: $("playMode").value,
      }),
    });
    notify("Playtest launched. Close its window to return to editing.");
  } catch (error) {
    notify(error.message, true);
  }
};
window.onkeydown = (e) => {
  if($("artDialog").open || e.target.closest?.("#nodePanel"))return;
  if (["INPUT", "SELECT", "TEXTAREA"].includes(e.target.tagName)) return;
  if (S.view === "world" && e.key === "Enter") {
    openSection(S.current);
    e.preventDefault();
    return;
  }
  if (S.view === "section" && e.key === "Escape") {
    openWorld();
    e.preventDefault();
    return;
  }
  const modifier = e.ctrlKey || e.metaKey;
  if (
    S.view === "world" &&
    !(modifier && ["s", "z", "y"].includes(e.key.toLowerCase()))
  ) {
    if (modifier && e.key.toLowerCase() === "a") {
      S.mapSelection = new Set(S.doc.levels.map((level) => level.id));
      refresh();
      e.preventDefault();
    } else if (e.code === "Space") {
      space = true;
      e.preventDefault();
    } else if (e.key === "Escape") {
      S.mapSelection.clear();
      refresh();
    } else if (e.key === "Delete" || e.key === "Backspace") {
      notify("Open a section to delete individual objects.");
      e.preventDefault();
    }
    return;
  }
  if (modifier && e.key.toLowerCase() === "s") {
    e.preventDefault();
    save();
  } else if (modifier && ["z","y"].includes(e.key.toLowerCase())) {
    e.preventDefault();
    undo(e.shiftKey||e.key.toLowerCase()==="y");
  } else if (modifier && e.key.toLowerCase() === "c") {
    S.clipboard = copy(selected());
    e.preventDefault();
  } else if (modifier && e.key.toLowerCase() === "v") {
    paste();
    e.preventDefault();
  } else if (modifier && e.key.toLowerCase() === "a") {
    S.selection = new Set(level().objects.map((o) => o.id));
    refresh();
    e.preventDefault();
  } else if (e.code === "Space") {
    space = true;
    e.preventDefault();
  } else if (e.key === "Delete" || e.key === "Backspace") {
    remove();
    e.preventDefault();
  } else if (e.key === "Escape") {
    S.tool = "select";
    wireStart = null;
    S.wirePoint = null;
    S.selection.clear();
    palette();
    refresh();
  } else if (e.key === "[") rotate(e.shiftKey ? -90 : -15);
  else if (e.key === "]") rotate(e.shiftKey ? 90 : 15);
  else if (e.key.toLowerCase() === "d") duplicate();
};
window.onkeyup = (e) => {
  if (e.code === "Space") space = false;
};
window.onblur = () => {
  space = false;
  drag = null;
};
window.onbeforeunload = (e) => {
  if (S.dirty) {
    e.preventDefault();
    e.returnValue = "";
  }
};
new ResizeObserver(draw).observe(canvas);
initNodes(save);
initDocs();
await reload();
for (const name of ["sleep", "wake"])
  request("/api/art?name=" + name)
    .then((value) => {
      art.set(name, value);
      draw();
    })
    .catch((error) => notify(error.message, true));
let clickCycle=null;
let last = 0;
function animate(time) {
  if (time - last > 90 && !drag) {
    draw();
    last = time;
  }
  requestAnimationFrame(animate);
}
requestAnimationFrame(animate);
window.workshop = { state: S, save, draw, fit, openSection, openWorld };

$("addLevel").onclick = () => {
  remember();
  const previous = S.doc.levels.at(-1),
    left = previous.right,
    id = uid("chamber"),
    floor = previous.floor;
  S.doc.levels.push({
    id,
    name: "New chamber",
    left,
    right: left + 200,
    floor,
    checkpoint: [left + 8, floor],
    objects: [
      {
        id: uid("floor"),
        type: "block",
        x: left,
        y: floor - 12,
        width: 200,
        height: 12,
        timelines: ["lab", "moss"],
      },
      {
        id: uid("roof"),
        type: "block",
        x: left,
        y: floor + 32,
        width: 200,
        height: 4,
        timelines: ["lab", "moss"],
      },
    ],
    refs: {},
  });
  S.current = S.doc.levels.length - 1;
  S.selection.clear();
  changed();
  fit();
};

$("stopPlay").onclick = async () => {
  try {
    await request("/api/playtest", {
      method: "POST",
      body: JSON.stringify({ action: "stop" }),
    });
    notify("Playtest stopped.");
  } catch (error) {
    notify(error.message, true);
  }
};

// Watch saved  .timecat contents without overwriting unsaved editor work.
let pollingSource = false;
setInterval(async () => {
  if (pollingSource || !S.doc || S.saving) return;
  pollingSource = true;
  const epoch=S.saveEpoch||0;
  try {
    const status = await request("/api/revision");
    if(S.saving||epoch!==(S.saveEpoch||0))return;
    if (status.revision !== S.revision) {
      if (S.dirty) notify(".timecat content changed outside the editor. Save or reload to resolve the changes.", true);
      else {
        const currentId = level().id;
        const snapshot=await request('/api/project');
        if(S.saving||S.dirty||epoch!==(S.saveEpoch||0))return;
        S.doc = snapshot.document;
        S.current = Math.max(0, S.doc.levels.findIndex(section => section.id === currentId));
        S.revision = snapshot.revision;
        S.selection.clear();
        refresh();
        if (S.view === "world") { fitWorld(canvas); draw(); }
        notify("World map updated from .timecat changes.");
      }
    }
  } catch (error) { /* A temporary connection failure must not discard edits. */ }
  finally { pollingSource = false; }
}, 1500);

$("gameView").onchange=()=>{S.gameView=$("gameView").checked;draw();};
$("terrainTool").onclick=()=>{
  const terrain=selected().find(item=>terrainPoints(item)) || level().objects.find(item=>terrainPoints(item));
  if (!terrain) {notify("Choose Terrain / editable ground from the palette to add ground.");return;}
  S.tool="select";S.selection=new Set([terrain.id]);S.terrainPoint=null;refresh();
  notify("Drag terrain nodes. Double-click a surface segment to add a node; Delete removes the selected node.");
};

S.callbacks.editArtwork=object=>openArtEditor(object,S.activePoint?.pane?.timeline || panes()[0].timeline);
