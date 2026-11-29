import {
  S,
  $,
  all,
  level,
  selected,
  remember,
  changed,
  notify,
  connect,
  moveLinks,
  rewire,
  bounds,
  resizeObject,
  terrainPoints,
  terrainBottom,
  syncTerrain,
  translateTerrain,
  setInputs,
} from "./state.js";
function heading(text) {
  const h = document.createElement("h3");
  h.textContent = text;
  $("fields").append(h);
}
function input(label, value, apply, { type = "text", choices = null } = {}) {
  const wrap = document.createElement("label");
  wrap.textContent = label;
  let node;
  if (choices) {
    node = document.createElement("select");
    for (const entry of choices) {
      const option = document.createElement("option");
      option.value = typeof entry === "string" ? entry : entry.value;
      option.textContent = typeof entry === "string" ? entry : entry.label;
      node.append(option);
    }
    node.value = String(value);
  } else {
    node = document.createElement("input");
    node.type = type;
    if (type === "checkbox") node.checked = !!value;
    else node.value = value ?? "";
    if (type === "number") node.step = "any";
  }
  node.setAttribute("aria-label", label);
  node.onchange = () => {
    try {
      remember();
      apply(
        type === "checkbox"
          ? node.checked
          : type === "number"
            ? Number(node.value)
            : node.value,
      );
      changed();
    } catch (error) {
      notify(error.message, true);
    }
  };
  wrap.append(node);
  $("fields").append(wrap);
  return node;
}
function jsonField(label, value, apply) {
  const wrap = document.createElement("label");
  wrap.textContent = label;
  const text = document.createElement("textarea");
  text.rows = 6;
  text.value = JSON.stringify(value, null, 2);
  text.onchange = () => {
    try {
      const value = JSON.parse(text.value);
      remember();
      apply(value);
      changed();
    } catch (error) {
      notify(error.message, true);
    }
  };
  wrap.append(text);
  $("fields").append(wrap);
}
const plates = () => all().filter((o) => o.type === "plate");
const sources = () => [
  { value: "", label: "No input" },
  ...plates().map((o) => ({ value: o.name, label: o.name })),
  ...S.doc.levels
    .flatMap((l) => l.signals || [])
    .map((value) => ({ value, label: value + " (story signal)" })),
];
export function inspect() {
  const objects = selected();
  $("fields").replaceChildren();
  $("selectedType").textContent =
    objects.length > 1
      ? objects.length + " objects"
      : objects[0]?.entity_class || objects[0]?.type || "Nothing selected";
  if (!objects.length) {
    $("fields").textContent =
      "Click objects to select. Shift-click adds to the selection; drag empty space for a selection box.";
    return;
  }
  const object = objects[0];
  if(objects.length===1){const nodeButton=document.createElement("button");nodeButton.textContent="Edit entity nodes";nodeButton.onclick=()=>S.callbacks.openEntityNodes?.(object);$("fields").append(nodeButton);}

  if (objects.length === 1)
    input("ID", object.id, (value) => {
      if (!value || all().some((o) => o !== object && o.id === value))
        throw Error("ID must be unique");
      const old = object.id;
      object.id = value;
      for (const o of all()) if (o.target === old) o.target = value;
      for (const l of S.doc.levels)
        for (const key in l.refs || {})
          if (l.refs[key] === old) l.refs[key] = value;
      S.selection = new Set([value]);
    });
  heading("Transform");
  for (const key of ["x", "y"])
    input(
      key.toUpperCase(),
      object[key],
      (value) => {
        const delta = value - object[key];
        for (const o of objects) {
          o[key] += delta;
          translateTerrain(o,key === "x" ? delta : 0,key === "y" ? delta : 0);
          moveLinks(o, key === "x" ? delta : 0, key === "y" ? delta : 0);
          if (o.type === "wire")
            o.route = o.route?.map((p) =>
              key === "x" ? [p[0] + delta, p[1]] : [p[0], p[1] + delta],
            );
          if (key === "y" && o.type === "piston") o.floor += delta;
        }
      },
      { type: "number" },
    );
  input(
    "Rotation (degrees)",
    object.rotation || 0,
    (value) => objects.forEach((o) => (o.rotation = value)),
    { type: "number" },
  );
  input(
    "Layer",
    object.layer ?? 3,
    (value) => objects.forEach((o) => (o.layer = value)),
    { type: "number" },
  );
  input(
    "Exists in",
    object.timelines?.length === 1 ? object.timelines[0] : "both",
    (value) =>
      objects.forEach(
        (o) => (o.timelines = value === "both" ? ["lab", "moss"] : [value]),
      ),
    {
      choices: [
        { value: "both", label: "Both timelines" },
        { value: "lab", label: "Past" },
        { value: "moss", label: "Present" },
      ],
    },
  );
  heading("Size / scale");
  input("Resize selection (%)", 100, value => {
    if (!(value > 0)) throw Error("Scale must be positive");
    for (const item of objects) {
      if (item.type === "particles") continue;
      const b = bounds(item);
      resizeObject(item, b.w * value / 100, b.h * value / 100);
    }
  }, {type: "number"});
  if (objects.length === 1 && object.type !== "particles") {
    const b = bounds(object);
    input("Width", b.w, value => resizeObject(object, value, bounds(object).h), {type: "number"});
    input("Height", b.h, value => resizeObject(object, bounds(object).w, value), {type: "number"});
  }
  if (objects.length === 1 && !["wire","particles","terrain"].includes(object.type) && !terrainPoints(object)) {
    const edit=document.createElement("button");edit.textContent="Edit artwork?";edit.onclick=()=>S.callbacks.editArtwork?.(object);$("fields").append(edit);
  }
  if (objects.length > 1) return;
  for (const key of [
    "art_width",
    "art_height",
    "floor",
    "trigger_x",
    "seed",
    "roughness",
  ])
    if (key in object)
      input(key, object[key], (value) => (object[key] = value), {
        type: "number",
      });
  if (object.type === "color_block") {
    heading("Block appearance");
    const hex="#"+(object.color||[161,126,87]).map(value=>value.toString(16).padStart(2,"0")).join("");
    input("Color",hex,value=>object.color=[1,3,5].map(index=>parseInt(value.slice(index,index+2),16)),{type:"color"});
    input("Opacity",object.opacity??1,value=>object.opacity=Math.max(0,Math.min(1,value)),{type:"number"});
  }
  if (terrainPoints(object)) {
    heading("Terrain profile");
    input("Bottom",terrainBottom(object),value=>{
      if (value>=Math.min(...terrainPoints(object).map(p=>p[1]))) throw Error("Bottom must be below the surface");
      if (object.type==="terrain")object.bottom=value;else object.settings.depth=-value;
      syncTerrain(object);
    },{type:"number"});
    jsonField("Surface points [[x, y], ...]",terrainPoints(object),value=>{
      if (!Array.isArray(value)||value.length<2||value.some((p,i)=>!Array.isArray(p)||p.length!==2||!p.every(Number.isFinite)||(i&&p[0]<=value[i-1][0])))throw Error("Use two or more points ordered left to right");
      if (object.type==="terrain")object.points=value;else object.settings.points=value;
      syncTerrain(object);
    });
  }
  if (object.type === "block")
    input(
      "Material",
      object.material || "slab",
      (value) => (object.material = value),
      { choices: ["slab", "dirt"] },
    );
  if (object.type === "decoration") {
    input("Scenery", object.kind, (value) => (object.kind = value), {
      choices: [
        "plant",
        "roots",
        "web",
        "strand",
        "rocks",
        "desk",
        "monitor",
        "writing",
        "blood",
        "sign",
        "broken_sign",
        "flashlight",
        "cheese",
        "lever",
      ],
    });
    input("Writing", object.text || "", (value) => (object.text = value));
  }
  if (object.type === "box") {
    input("Timebox", object.timebox, (value) => (object.timebox = value), {
      type: "checkbox",
    });
    input(
      "Timebox starts in",
      object.timeline || "moss",
      (value) => (object.timeline = value),
      {
        choices: [
          { value: "moss", label: "Present" },
          { value: "lab", label: "Past" },
        ],
      },
    );
    jsonField(
      "Trapped region [left, right, floor], or null",
      object.trapped_region ?? null,
      (value) => (object.trapped_region = value),
    );
  }
  if (object.type === "plate") {
    heading("Pressure plate / circuit");
    input("Circuit name", object.name, (value) => {
      const old = object.name;
      object.name = value;
      for (const o of all()) {
        if (o.source === old) o.source = value;
        if (o.inputs) o.inputs = o.inputs.map((v) => (v === old ? value : v));
        if (o.latch_inputs)
          o.latch_inputs = o.latch_inputs.map((v) => (v === old ? value : v));
      }
    });
    input(
      "Activated by",
      object.weight_mode || "any",
      (value) => (object.weight_mode = value),
      { choices: ["any", "box"] },
    );
    input(
      "Connect output to",
      "",
      (value) => {
        const target = all().find((o) => o.id === value);
        if (target) connect(object, target);
      },
      {
        choices: [
          { value: "", label: "Choose a target…" },
          ...all()
            .filter((o) => ["piston", "door", "particles"].includes(o.type))
            .map((o) => ({ value: o.id, label: o.id + " / " + o.type })),
        ],
      },
    );
    for (const target of all().filter(
      (o) => o.inputs?.includes(object.name) || o.source === object.name,
    )) {
      const row = document.createElement("div");
      row.className = "connection";
      row.textContent = target.id + " ? " + target.type;
      const button = document.createElement("button");
      button.textContent = "Disconnect";
      button.onclick = () => {
        remember();
        if (target.inputs)
          target.inputs = target.inputs.filter((v) => v !== object.name);
        if (target.source === object.name)
          target.source = target.inputs?.[0] || "";
        for (const l of S.doc.levels)
          l.objects = l.objects.filter(
            (o) =>
              !(
                o.type === "wire" &&
                o.source === object.name &&
                o.target === target.id
              ),
          );
        changed();
      };
      row.append(button);
      $("fields").append(row);
    }
  }
  if (["door", "piston", "particles"].includes(object.type)) {
    heading("Inputs");
    if (object.type !== "particles")
      jsonField(
        "Input circuit names",
        object.inputs ?? (object.source ? [object.source] : []),
        (value) => {
          if (!Array.isArray(value)) throw Error("Inputs must be a list");
          setInputs(object, value);
        },
      );
    input(
      "Primary input",
      object.source || object.inputs?.[0] || "",
      (value) => {
        if (object.type === "particles") object.source = value;
        else setInputs(object, value ? [value] : []);
      },
      { choices: sources() },
    );
  }
  if (object.type === "piston") {
    heading("Piston behavior");
    input(
      "Base direction",
      object.axis || "vertical",
      (value) => (object.axis = value),
      { choices: ["vertical", "horizontal"] },
    );
    input(
      "Starts in moved pose",
      object.starts_extended || false,
      (value) => (object.starts_extended = value),
      { type: "checkbox" },
    );
    input(
      "Travel distance",
      object.travel ?? (object.axis === "horizontal" ? 16 : 15),
      (value) => (object.travel = value),
      { type: "number" },
    );
    input("Speed", object.speed ?? 12, (value) => (object.speed = value), {
      type: "number",
    });
    input(
      "Input logic",
      object.signal_mode || "any",
      (value) => (object.signal_mode = value),
      { choices: ["any", "all", "inverted"] },
    );
    input(
      "Inputs operate in",
      (object.active_timelines || ["lab"]).length === 2
        ? "both"
        : (object.active_timelines || ["lab"])[0],
      (value) =>
        (object.active_timelines =
          value === "both" ? ["lab", "moss"] : [value]),
      {
        choices: [
          { value: "both", label: "Both timelines" },
          { value: "lab", label: "Past" },
          { value: "moss", label: "Present" },
        ],
      },
    );
  }
  if (object.type === "door")
    for (const key of ["normally_open", "latch", "broken"])
      input(
        key.replaceAll("_", " "),
        object[key] || false,
        (value) => (object[key] = value),
        { type: "checkbox" },
      );
  if (object.type === "wire") {
    heading("Wire geometry");
    input(
      "Source",
      object.source,
      (value) => rewire(object, value, object.target),
      {
        choices: plates().map((plate) => ({
          value: plate.name,
          label: plate.name,
        })),
      },
    );
    input(
      "Target",
      object.target,
      (value) => rewire(object, object.source, value),
      {
        choices: all()
          .filter((o) => ["door", "piston", "particles"].includes(o.type))
          .map((o) => ({ value: o.id, label: o.id })),
      },
    );
    jsonField("Route points [[x, y], …]", object.route || [], (value) => {
      if (!Array.isArray(value) || value.length < 2)
        throw Error("A wire needs at least two points");
      object.route = value;
    });
    const text = document.createElement("p");
    text.className = "muted";
    text.textContent =
      "Drag any handle, including endpoints. Double-click a segment to insert a point. Select a handle and press Delete to remove it.";
    $("fields").append(text);
  }
  if (object.type === "particles") {
    heading("Emitter");
    for (const key of ["rate", "burst", "max_particles"])
      input(key, object[key] ?? 0, (value) => (object[key] = value), {
        type: "number",
      });
    input(
      "Particle class",
      object.particle_class || "Particle",
      (value) => {
        object.particle_class = value;
        object.particle_settings = {};
      },
      { choices: ["Particle", "FlyingLeaf", "FlyingBranch", "Bubble"] },
    );
    input(
      "Duration (blank = continuous)",
      object.duration ?? "",
      (value) => (object.duration = value === "" ? null : Number(value)),
    );
    option(
      "Particle settings",
      object.particle_settings || {},
      (value) => (object.particle_settings = value),
    );
  }
  if (!["wire", "particles"].includes(object.type)) {
    heading("SVG shape artwork");
    const b = document.createElement("button");
    b.textContent = "Replace SVG…";
    b.onclick = () => S.callbacks.importSVG?.(object);
    $("fields").append(b);
    if (object.artwork||object.artwork_past||object.artwork_present) {
      const remove = document.createElement("button");
      remove.textContent = "Use original artwork";
      remove.onclick = () => {
        remember();
        for (const key of ["artwork", "artwork_past", "artwork_present", "art_width", "art_height"])
          delete object[key];
        changed();
      };
      $("fields").append(remove);
    }
    $("fields").append(
      Object.assign(document.createElement("p"), {
        className: "muted",
        textContent: object.artwork
          ? "Python function: " + object.artwork
          : "Import generates ordinary Python canvas drawing calls.",
      }),
    );
  }
  const assetEntry = object.type === "actor" && S.catalog.find(entry => entry.asset && entry.entity_class === object.entity_class);
  if (assetEntry && assetEntry.frames > 1) {
    heading("Animation");
    object.settings ||= {};
    input("Frames per second", object.settings.fps ?? 6, value => object.settings.fps = Math.max(0, value), {type: "number"});
    input("Starting frame", object.settings.frame ?? 0, value => object.settings.frame = Math.max(0, Math.min(assetEntry.frames - 1, Math.floor(value))), {type: "number"});
    input("Loop animation", object.settings.loop ?? true, value => object.settings.loop = value, {type: "checkbox"});
  }
  if (object.type === "rat")
    input(
      "Sleeping",
      object.sleeping !== false,
      (value) => (object.sleeping = value),
      { type: "checkbox" },
    );
  const handled=new Set(["id","type","entity_class","x","y","width","height","scale_x","scale_y","rotation","layer","timelines","artwork","artwork_past","artwork_present","art_width","art_height","floor","trigger_x","seed","roughness"]);
  const special={color_block:["color","opacity"],terrain:["points","bottom"],block:["material"],decoration:["kind","text"],box:["timebox","timeline","trapped_region"],plate:["name","weight_mode"],door:["inputs","source","normally_open","latch","broken"],piston:["inputs","source","axis","starts_extended","travel","speed","signal_mode","active_timelines"],wire:["source","target","route"],particles:["source","rate","burst","max_particles","particle_class","duration","particle_settings"],rat:["sleeping"]};
  for(const key of special[object.type]||[])handled.add(key);
  function option(label,value,apply){
    if(Array.isArray(value)){
      const section=document.createElement("div");section.className="option-array";$("fields").append(section);
      value.forEach((entry,i)=>option(`${label} ${i+1}`,entry,next=>{const result=structuredClone(value);result[i]=next;apply(result);}));
      const buttons=document.createElement("div");buttons.className="buttons";
      for(const [name,action] of [["+ Add "+label,()=>apply([...value,value.length?structuredClone(value.at(-1)):""])],["Remove last "+label,()=>apply(value.slice(0,-1))]]){const button=document.createElement("button");button.textContent=name;button.onclick=()=>{remember();action();changed();};buttons.append(button);}$("fields").append(buttons);
    }else if(value&&typeof value==="object")for(const [key,entry] of Object.entries(value))option(label+" / "+key.replaceAll("_"," "),entry,next=>apply({...value,[key]:next}));
    else input(label,value??"",next=>apply(value===null&&next===""?null:next),{type:typeof value==="boolean"?"checkbox":typeof value==="number"?"number":"text"});
  }
  const options=Object.entries(object).filter(([key])=>!handled.has(key)&&key!=="settings");
  if(options.length)heading("Object options");
  for(const [key,value] of options)option(key.replaceAll("_"," "),value,next=>object[key]=next);
  if(object.type==="actor"){
    const entry=S.catalog.find(item=>item.kind==="actor"&&item.entity_class===object.entity_class);
    const settings={...(entry?.defaults||{}),...(object.settings||{})};
    const skip=new Set(["width","height","layer",...(terrainPoints(object)?["points","depth"]:[]),...(assetEntry?.frames>1?["fps","frame","loop"]:[])]);
    heading("Constructor options");
    for(const [key,value] of Object.entries(settings))if(!skip.has(key))option(key.replaceAll("_"," "),value,next=>{object.settings||={};object.settings[key]=next;});
  }

}
