export const S = {
  doc: null,
  current: 0,
  view: "world",
  mapZoom: 0.35,
  mapCamera: { x: 0, y: 0 },
  mapSelection: new Set(),
  sectionCameras: new Map(),
  selection: new Set(),
  catalog: [],
  tool: "select",
  stacked: true,
  timeline: "moss",
  zoom: 4,
  camera: { x: 0, y: 0 },
  snap: 1,
  dirty: false,
  revision: null,
  history: [],
  future: [],
  activePoint: null,
  wirePoint: null,
  terrainPoint: null,
  gameView: true,
  clipboard: [],
  callbacks: {},
};
export const $ = (id) => document.getElementById(id);
export const copy = (value) => structuredClone(value);
export const level = () => S.doc.levels[S.current];
export const all = () => S.doc.levels.flatMap((level) => level.objects);
export const selected = () =>
  level().objects.filter((object) => S.selection.has(object.id));
export const snap = (value) => Math.round(value / S.snap) * S.snap;
export const uid = (prefix) => prefix + "_" + crypto.randomUUID().slice(0, 8);
export function notify(text, error = false) {
  $("status").textContent = text;
  $("status").classList.toggle("error", error);
}
export function remember() {
  S.history.push({ doc: copy(S.doc), ids: [...S.selection] });
  if (S.history.length > 80) S.history.shift();
  S.future = [];
}
export function changed() {
  S.dirty = true;
  refresh();
  notify("Unsaved changes");
}
export function refresh() {
  S.callbacks.refresh?.();
}
export function undo(redo = false) {
  const source = redo ? S.future : S.history,
    target = redo ? S.history : S.future;
  if (!source.length) return;
  target.push({ doc: copy(S.doc), ids: [...S.selection] });
  const value = source.pop();
  S.doc = value.doc;
  S.selection = new Set(value.ids);
  S.terrainPoint = null;
  S.dirty = true;
  refresh();
}
export function visible(object, timeline) {
  return object.type === "box" && object.timebox
    ? object.timeline === timeline
    : !object.timelines || object.timelines.includes(timeline);
}
export const terrainPoints = object => object.type === "terrain" ? object.points : object.type === "actor" && object.entity_class === "Terrain" ? object.settings?.points : null;
export const terrainBottom = object => object.type === "terrain" ? object.bottom : -(object.settings?.depth ?? 100);
export function translateTerrain(object, dx, dy) {
  const points=terrainPoints(object);if (!points)return;
  const moved=points.map(([x,y])=>[x+dx,y+dy]);
  if (object.type==="terrain") {object.points=moved;object.bottom+=dy;}
  else {object.settings.points=moved;object.settings.depth=(object.settings.depth??100)-dy;}
  syncTerrain(object);
}
export function snapGroundObjects(section = level()) {
  const profiles=section.objects.filter(object=>terrainPoints(object));
  for (const object of section.objects) {
    if (object.type!=="actor" || !["Tree","Grass","Rock","LightBeam"].includes(object.entity_class) || object.snap_to_ground===false)continue;
    let floor=-Infinity;
    for (const terrain of profiles) {
      const points=terrainPoints(terrain);
      for (let i=1;i<points.length;i++) if(points[i-1][0]<=object.x && object.x<=points[i][0]) {
        const a=points[i-1],b=points[i];floor=Math.max(floor,a[1]+(b[1]-a[1])*(object.x-a[0])/(b[0]-a[0]));
      }
    }
    if(Number.isFinite(floor))object.y=floor+(object.ground_offset||0);
  }
}
export function syncTerrain(object) {
  const points=terrainPoints(object); if (!points) return;
  object.x=Math.min(...points.map(p=>p[0])); object.y=terrainBottom(object);
  object.width=Math.max(...points.map(p=>p[0]))-object.x;
  object.height=Math.max(...points.map(p=>p[1]))-object.y;
  if(S.doc)snapGroundObjects();
}
export function baseBounds(object) {
  if (object.type === "terrain" && object.points?.length) {
    return {x:Math.min(...object.points.map(p=>p[0])),y:object.bottom,w:Math.max(...object.points.map(p=>p[0]))-Math.min(...object.points.map(p=>p[0])),h:Math.max(...object.points.map(p=>p[1]))-object.bottom};
  }
  if (object.type === "wire" && object.route?.length) {
    const xs = object.route.map((p) => p[0]),
      ys = object.route.map((p) => p[1]);
    return {
      x: Math.min(...xs),
      y: Math.min(...ys),
      w: Math.max(...xs) - Math.min(...xs),
      h: Math.max(...ys) - Math.min(...ys),
    };
  }
  if (object.type === "piston") {
    const a = ((object.rotation || 0) * Math.PI) / 180,
      w = Math.abs(14 * Math.cos(a)) + Math.abs(4 * Math.sin(a)),
      h = Math.abs(14 * Math.sin(a)) + Math.abs(4 * Math.cos(a)),
      direction = a + (object.axis === "horizontal" ? 0 : -Math.PI / 2),
      travel = object.starts_extended
        ? (object.travel ?? (object.axis === "horizontal" ? 16 : 15))
        : 0;
    return {
      x: object.x + 7 - w / 2 + Math.cos(direction) * travel,
      y: (object.floor ?? object.y + 2) - h / 2 + Math.sin(direction) * travel,
      w,
      h,
    };
  }
  if (object.type === "actor" && object.entity_class === "Terrain" && object.settings?.points?.length) {
    const xs=object.settings.points.map(p=>p[0]), ys=object.settings.points.map(p=>p[1]);
    const y=-(object.settings.depth ?? 100);
    return {x:Math.min(...xs),y,w:Math.max(...xs)-Math.min(...xs),h:Math.max(...ys)-y};
  }
  const defaults = {
    plate: [9, 2],
    door: [5, 7],
    box: [5, 5],
    piston: [14, 4],
    swing: [14, 5],
    rat: [13, 17],
    fixture: [20, 5],
    decoration: [20, 17],
    particles: [5, 5],
    actor: [12, 12],
  };
  let [width, height] = defaults[object.type] || [8, 8];
  return {
    x: object.x,
    y: object.y,
    w: object.width ?? object.settings?.width ?? width,
    h: object.height ?? object.settings?.height ?? height,
  };
}
export function bounds(object) {
  const b = baseBounds(object), sx = object.scale_x ?? 1, sy = object.scale_y ?? 1;
  if (object.type === "piston") {
    b.x -= b.w * (sx - 1) / 2;
    b.y -= b.h * (sy - 1) / 2;
  }
  return {...b, w: b.w * sx, h: b.h * sy};
}
export function resizeObject(object, width, height) {
  if (![width, height].every(value => Number.isFinite(value) && value > 0)) throw Error("Dimensions must be positive");
  const b = baseBounds(object);
  if (object.type === "terrain") {
    object.points=object.points.map(([x,y])=>[b.x+(x-b.x)*width/b.w,b.y+(y-b.y)*height/b.h]);
    syncTerrain(object);
  } else if (object.type === "actor" && object.entity_class === "Terrain" && object.settings?.points) {
    object.settings.points = object.settings.points.map(([x,y])=>[b.x+(x-b.x)*width/b.w,b.y+(y-b.y)*height/b.h]);
  } else if (["block", "color_block", "collision", "tunnel", "collapse"].includes(object.type)) {
    object.width = width; object.height = height;
    delete object.scale_x; delete object.scale_y;
  } else if (object.type === "wire") {
    object.route = object.route.map(([x,y]) => [b.x + (x-b.x)*width/(b.w || 1), b.y+(y-b.y)*height/(b.h || 1)]);
  } else {
    object.scale_x = width / (b.w || 1);
    object.scale_y = height / (b.h || 1);
  }
}
export function resizeHandles(object) {
  const b=bounds(object),left=b.x,right=b.x+b.w,bottom=b.y,top=b.y+b.h;
  return [["left bottom",left,bottom],["right bottom",right,bottom],["left top",left,top],["right top",right,top],
    ["left",left,(bottom+top)/2],["right",right,(bottom+top)/2],["bottom",(left+right)/2,bottom],["top",(left+right)/2,top]]
    .map(([side,x,y])=>({side,x,y}));
}
export function makeObject(entry, x, y, timeline) {
  const type = entry.kind,
    object = { id: uid(type), type, x: snap(x), y: snap(y) };
  if (type === "terrain") {
    object.points=[[object.x,object.y],[object.x+8,object.y+1],[object.x+16,object.y-1],[object.x+24,object.y]];
    object.bottom=object.y-12;object.roughness=0;syncTerrain(object);
  }
  if (type === "block" || type === "color_block" || type === "collision" || type === "python_art")
    Object.assign(object, { width: 12, height: 8 });
  if (type === "python_art") {
    object.type = "decoration";
    object.kind = "art";
  }
  if (type === "block") object.material = "slab";
  if (type === "color_block") Object.assign(object,{color:[161,126,87],opacity:1,layer:1});
  if (type === "box")
    Object.assign(object, {
      timebox: !!entry.timebox,
      timeline,
      trapped_region: null,
    });
  if (type === "plate")
    Object.assign(object, { name: uid("plate"), weight_mode: "any" });
  if (type === "door")
    Object.assign(object, {
      inputs: [],
      normally_open: false,
      broken: false,
      latch: false,
    });
  if (type === "piston")
    Object.assign(object, {
      floor: object.y + 2,
      source: all().find((o) => o.type === "plate")?.name || "",
      axis: "vertical",
      rotation: 0,
      travel: 15,
      speed: 12,
      starts_extended: false,
      active_timelines: ["lab"],
    });
  if (type === "swing")
    Object.assign(object, {
      trigger_x: object.x - 30,
      checkpoint: [object.x - 30, level().floor],
    });
  if (type === "decoration")
    Object.assign(object, { kind: "plant", seed: 0, text: "" });
  if (type === "rat") object.sleeping = true;
  if (type === "collapse")
    Object.assign(object, { width: 5, height: 8, trigger_x: object.x + 12 });
  if (type === "tunnel")
    Object.assign(object, { width: 40, height: 8, roughness: 1, seed: 17 });
  if (type === "particles")
    Object.assign(object, {
      rate: 6,
      burst: 0,
      max_particles: 150,
      particle_class: "Particle",
      particle_settings: {
        velocity_x: [-1, 1],
        velocity_y: [1, 4],
        lifetime: [1, 3],
        color: [160, 190, 160],
        opacity: 0.5,
      },
    });
  if (type === "actor")
    Object.assign(object, {
      entity_class: entry.entity_class,
      settings: Object.fromEntries(
        Object.entries(entry.defaults || {}).filter(
          ([key, value]) => value !== null,
        ),
      ),
    });
  if (!["box", "wire"].includes(type)) object.timelines = [timeline];
  return object;
}
export function connect(plate, target) {
  if (
    !plate ||
    plate.type !== "plate" ||
    !target ||
    !["door", "piston", "particles"].includes(target.type)
  )
    throw Error(
      "Connect a pressure plate to a door, piston, or particle system.",
    );
  const existing = all().find(
    (o) =>
      o.type === "wire" && o.source === plate.name && o.target === target.id,
  );
  if (existing) return existing;
  if (target.type === "door") {
    target.inputs ??= [];
    if (!target.inputs.includes(plate.name)) target.inputs.push(plate.name);
  } else if (target.type === "piston") {
    target.inputs ??= [target.source].filter(Boolean);
    if (!target.inputs.includes(plate.name)) target.inputs.push(plate.name);
    target.source = plate.name;
  } else target.source = plate.name;
  const wire = {
    id: uid("wire"),
    type: "wire",
    x: plate.x,
    y: plate.y,
    source: plate.name,
    target: target.id,
    timelines: (plate.timelines || ["lab", "moss"]).filter((t) =>
      (target.timelines || ["lab", "moss"]).includes(t),
    ),
    route: [
      [bounds(plate).x + bounds(plate).w / 2, bounds(plate).y],
      [bounds(plate).x + bounds(plate).w / 2, bounds(plate).y - 3],
      [bounds(target).x + bounds(target).w / 2, bounds(plate).y - 3],
      [bounds(target).x + bounds(target).w / 2, bounds(target).y],
    ],
  };
  level().objects.push(wire);
  return wire;
}
export function moveLinks(object, dx, dy) {
  for (const wire of all().filter(
    (w) => w.type === "wire" && !S.selection.has(w.id),
  )) {
    if (!wire.route?.length) continue;
    if (wire.source === object.name) {
      wire.route[0][0] += dx;
      wire.route[0][1] += dy;
    }
    if (wire.target === object.id) {
      const last = wire.route.length - 1;
      wire.route[last][0] += dx;
      wire.route[last][1] += dy;
    }
  }
}
export async function request(path, options = {}) {
  const controller=new AbortController(),timeout=setTimeout(()=>controller.abort(),30000);
  try{
    const response=await fetch(path,{...options,signal:options.signal||controller.signal,headers:{"Content-Type":"application/json",...(options.headers||{})}});
    const value=await response.json();if(!response.ok)throw Error(value.error||"Request failed");return value;
  }catch(error){if(error.name==="AbortError")throw Error("Local Python server timed out: "+path);throw error;}
  finally{clearTimeout(timeout);}
}

export function disconnectWire(wire) {
  const target = all().find((o) => o.id === wire.target);
  if (
    !target ||
    all().some(
      (o) =>
        o !== wire &&
        o.type === "wire" &&
        o.target === wire.target &&
        o.source === wire.source,
    )
  )
    return;
  if (target.inputs)
    target.inputs = target.inputs.filter((name) => name !== wire.source);
  if (target.source === wire.source) {
    target.source = target.inputs?.[0] || "";
    if (target.type === "piston") target.inputs ??= [];
  }
}
export function rewire(wire, source, targetID) {
  disconnectWire(wire);
  wire.source = source;
  wire.target = targetID;
  const target = all().find((o) => o.id === targetID),
    plate = all().find((o) => o.type === "plate" && o.name === source);
  if (target) {
    if (target.type === "door" || target.type === "piston") {
      target.inputs ??= [];
      if (source && !target.inputs.includes(source)) target.inputs.push(source);
    }
    if (target.type !== "door") target.source = source;
  }
  if (wire.route?.length && plate && target) {
    const a = bounds(plate),
      b = bounds(target);
    wire.route[0] = [a.x + a.w / 2, a.y];
    wire.route[wire.route.length - 1] = [b.x + b.w / 2, b.y];
  }
}

export function setInputs(target, names) {
  target.inputs = [...names];
  if (target.type !== "door") target.source = names[0] || "";
  for (const item of S.doc.levels)
    item.objects = item.objects.filter(
      (o) =>
        !(
          o.type === "wire" &&
          o.target === target.id &&
          !names.includes(o.source)
        ),
    );
  for (const name of names) {
    const plate = all().find((o) => o.type === "plate" && o.name === name);
    if (
      plate &&
      !all().some(
        (o) => o.type === "wire" && o.source === name && o.target === target.id,
      )
    )
      connect(plate, target);
  }
}
