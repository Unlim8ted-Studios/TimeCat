import { S, request, notify } from "./state.js";

export const rendered = new Map();
let busy = false, last = 0, generation = 0;

export function updateRender(panes, redraw) {
  if (!S.gameView || S.view !== "section" || busy || performance.now() - last < 180) return;
  last = performance.now(); busy = true;
  const current = ++generation, section = S.doc.levels[S.current];
  const key = section.id;
  const camera = { ...S.camera }, zoom = S.zoom;
  Promise.all(panes.map(async pane => {
    const response = await request("/api/render", {method: "POST", body: JSON.stringify({
      document: S.doc, level: key, timeline: pane.timeline, time: performance.now()/1000,
      camera: {x: camera.x, y: camera.y, world_width: pane.w/zoom, world_height: pane.h/zoom, pixels: 240}
    })});
    const image = new Image(); image.src = response.image; await image.decode();
    if (current === generation && S.doc.levels[S.current].id === key) {
      rendered.set(pane.timeline, {image, key, camera, world_width: pane.w/zoom, world_height: pane.h/zoom});
    }
  })).then(() => redraw()).catch(error => notify("Render view: " + error.message, true)).finally(() => busy = false);
}

export function drawRender(ctx, pane, screen) {
  const result = rendered.get(pane.timeline);
  if (!result || result.key !== S.doc.levels[S.current].id) return false;
  const [x,y] = screen(result.camera.x,result.camera.y+result.world_height,pane);
  ctx.imageSmoothingEnabled = false;
  ctx.drawImage(result.image,x,y,result.world_width*S.zoom,result.world_height*S.zoom);
  return true;
}
