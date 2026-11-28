import {S,$,copy,level,remember,changed,notify,request} from "./state.js";
import {art} from "./scene.js";

let object, shapes=[], index=-1, aspect=1, size, undo=[], redo=[], drag=null;
let selection=new Set();
let activeTimeline="moss",baseClass=null;const drafts=new Map();
const selectedIndices=()=>[...selection].filter(i=>i>=0&&i<shapes.length).sort((a,b)=>a-b);
function select(i,add=false){if(!add)selection.clear();if(i>=0){if(add&&selection.has(i))selection.delete(i);else selection.add(i);}index=selection.has(i)?i:(selectedIndices().at(-1)??-1);}
const snapshot=()=>({shapes:copy(shapes),selection:[...selection],index});
function restore(value){shapes=value.shapes;selection=new Set(value.selection);index=value.index;refresh();}
const canvas=$("artCanvas"),ctx=canvas.getContext("2d");
let layout={x:30,y:30,w:500,h:400};
let view={zoom:1,panX:0,panY:0,domain:{x0:0,y0:0,x1:1,y1:1}},panHeld=false,shapeClipboard=null;
function calculateLayout(){
  const d=view.domain,dx=d.x1-d.x0,dy=d.y1-d.y0;
  const fit=Math.max(1,Math.min((canvas.width-70)/dx,(canvas.height-70)*aspect/dy));
  const w=fit*view.zoom,h=w/aspect;
  return {w,h,x:(canvas.width-dx*w)/2-d.x0*w+view.panX,y:(canvas.height-dy*h)/2-d.y0*h+view.panY};
}
function fitArtwork(){
  const points=[[0,0],[1,1]];
  for(const shape of shapes){
    if(shape.kind==="ellipse"){
      const [x,y]=shape.center,u=shape.axis_x,v=shape.axis_y;
      const rx=Math.abs(u[0])+Math.abs(v[0]),ry=Math.abs(u[1])+Math.abs(v[1]);points.push([x-rx,y-ry],[x+rx,y+ry]);
    }else points.push(...handles(shape).map(h=>h.p));
  }
  view={zoom:1,panX:0,panY:0,domain:{x0:Math.min(...points.map(p=>p[0])),x1:Math.max(...points.map(p=>p[0])),y0:Math.min(...points.map(p=>p[1])),y1:Math.max(...points.map(p=>p[1]))}};
  refresh();
}
function zoomTo(value,anchor=[canvas.width/2,canvas.height/2]){
  const x=(anchor[0]-layout.x)/layout.w,y=(anchor[1]-layout.y)/layout.h;
  view.zoom=Math.max(.1,Math.min(40,value));
  const next=calculateLayout();view.panX+=anchor[0]-(next.x+x*next.w);view.panY+=anchor[1]-(next.y+y*next.h);refresh();
}
const point=(x,y)=>[layout.x+x*layout.w,layout.y+y*layout.h];
const local=event=>{const r=canvas.getBoundingClientRect();return [(event.clientX-r.left)*canvas.width/r.width,(event.clientY-r.top)*canvas.height/r.height];};
const rgb=color=>`rgb(${color.join(",")})`;
const hex=color=>"#"+color.map(c=>c.toString(16).padStart(2,"0")).join("");
function history(){undo.push(snapshot());if(undo.length>60)undo.shift();redo=[];$("artUndo").disabled=false;$("artRedo").disabled=true;}

function path(shape){
  const p=new Path2D();
  if(shape.kind==="path") {
    for(const command of shape.commands){
      const c=command.slice(1),points=[];
      for(let i=0;i<c.length;i+=2)points.push(...point(c[i],c[i+1]));
      if(command[0]==="M")p.moveTo(...points);
      else if(command[0]==="L")p.lineTo(...points);
      else if(command[0]==="Q")p.quadraticCurveTo(...points);
      else if(command[0]==="C")p.bezierCurveTo(...points);
      else if(command[0]==="Z")p.closePath();
    }
  } else if(shape.kind==="ellipse") {
    const c=shape.center,u=shape.axis_x,v=shape.axis_y,k=.5522847498307936;
    const q=(a,b)=>point(c[0]+u[0]*a+v[0]*b,c[1]+u[1]*a+v[1]*b);
    p.moveTo(...q(1,0));
    for(const [a,b,c] of [[[1,k],[k,1],[0,1]],[[-k,1],[-1,k],[-1,0]],[[-1,-k],[-k,-1],[0,-1]],[[k,-1],[1,-k],[1,0]]])p.bezierCurveTo(...q(...a),...q(...b),...q(...c));
    p.closePath();
  } else {
    (shape.points||[]).forEach(([x,y],i)=>i?p.lineTo(...point(x,y)):p.moveTo(...point(x,y)));
    if(shape.kind==="polygon")p.closePath();
  }
  return p;
}
function handles(shape){
  if(shape.kind==="ellipse")return [
    {p:shape.center,set:p=>shape.center=p},
    {p:[shape.center[0]+shape.axis_x[0],shape.center[1]+shape.axis_x[1]],set:p=>shape.axis_x=[p[0]-shape.center[0],p[1]-shape.center[1]]},
    {p:[shape.center[0]+shape.axis_y[0],shape.center[1]+shape.axis_y[1]],set:p=>shape.axis_y=[p[0]-shape.center[0],p[1]-shape.center[1]]}
  ];
  if(shape.kind==="path")return shape.commands.flatMap(c=>{
    const result=[];for(let i=1;i<c.length;i+=2)result.push({p:[c[i],c[i+1]],set:p=>{c[i]=p[0];c[i+1]=p[1];}});return result;
  });
  return (shape.points||[]).map((p,i)=>({p,set:p=>shape.points[i]=p}));
}
function translate(shape,dx,dy){
  if(shape.kind==="ellipse"){shape.center[0]+=dx;shape.center[1]+=dy;return;}
  const points=handles(shape).map(handle=>({handle,p:[...handle.p]}));
  for(const {handle,p} of points)handle.set([p[0]+dx,p[1]+dy]);
}
function shapeBounds(shape){
  let points=handles(shape).map(h=>h.p);
  if(shape.kind==="ellipse"){
    const [x,y]=shape.center,u=shape.axis_x,v=shape.axis_y;
    const rx=Math.hypot(u[0],v[0]),ry=Math.hypot(u[1],v[1]);
    points=[[x-rx,y-ry],[x+rx,y+ry]];
  }
  return {left:Math.min(...points.map(p=>p[0])),right:Math.max(...points.map(p=>p[0])),top:Math.min(...points.map(p=>p[1])),bottom:Math.max(...points.map(p=>p[1]))};
}
function selectionBounds(){const boxes=selectedIndices().map(i=>shapeBounds(shapes[i]));return {left:Math.min(...boxes.map(b=>b.left)),right:Math.max(...boxes.map(b=>b.right)),top:Math.min(...boxes.map(b=>b.top)),bottom:Math.max(...boxes.map(b=>b.bottom))};}
function resizeHandles(b){
  const cx=(b.left+b.right)/2,cy=(b.top+b.bottom)/2;
  return [["left",b.left,cy],["right",b.right,cy],["top",cx,b.top],["bottom",cx,b.bottom],
    ["left top",b.left,b.top],["right top",b.right,b.top],["left bottom",b.left,b.bottom],["right bottom",b.right,b.bottom]]
    .map(([side,x,y])=>({side,p:[x,y]}));
}
function resizeShape(original,b,side,x,y){
  const target={...b};
  if(side.includes("left"))target.left=Math.min(x,b.right-.0001);
  if(side.includes("right"))target.right=Math.max(x,b.left+.0001);
  if(side.includes("top"))target.top=Math.min(y,b.bottom-.0001);
  if(side.includes("bottom"))target.bottom=Math.max(y,b.top+.0001);
  const sx=(target.right-target.left)/Math.max(.0001,b.right-b.left),sy=(target.bottom-target.top)/Math.max(.0001,b.bottom-b.top);
  const map=p=>[target.left+(p[0]-b.left)*sx,target.top+(p[1]-b.top)*sy];
  const shape=copy(original);
  if(shape.kind==="ellipse"){
    shape.center=map(shape.center);shape.axis_x=[shape.axis_x[0]*sx,shape.axis_x[1]*sy];shape.axis_y=[shape.axis_y[0]*sx,shape.axis_y[1]*sy];
  }else for(const handle of handles(shape))handle.set(map(handle.p));
  return shape;
}
function draw(){
  ctx.clearRect(0,0,canvas.width,canvas.height);
  for(let y=0;y<canvas.height;y+=20)for(let x=0;x<canvas.width;x+=20){ctx.fillStyle=(x/20+y/20)%2?"#28343c":"#202b32";ctx.fillRect(x,y,20,20);}
  layout=calculateLayout();
  $("artZoomLabel").textContent=Math.round(view.zoom*100)+"%";
  ctx.strokeStyle="#81978d";ctx.setLineDash([4,4]);ctx.strokeRect(layout.x,layout.y,layout.w,layout.h);ctx.setLineDash([]);
  shapes.forEach((shape,i)=>{
    const p=path(shape),fill=shape.kind==="polygon"||shape.kind==="ellipse"&&shape.fill!==false||shape.kind==="path"&&shape.fill!==false;
    ctx.globalAlpha=shape.opacity??1;ctx.fillStyle=rgb(shape.color);ctx.strokeStyle=rgb(shape.stroke||shape.color);
    if(shape.gradient){
      const points=handles(shape).map(h=>h.p),xs=points.map(p=>p[0]),ys=points.map(p=>p[1]);
      const x=Math.min(...xs),y=Math.min(...ys),w=Math.max(...xs)-x,h=Math.max(...ys)-y;
      let gradient;
      if(shape.gradient.radial){const [cx,cy,r]=shape.gradient.radial,[a,b]=point(x+cx*w,y+cy*h);gradient=ctx.createRadialGradient(a,b,0,a,b,Math.max(1,r*Math.max(w*layout.w,h*layout.h)));}
      else {const [x1,y1,x2,y2]=shape.gradient.axis;gradient=ctx.createLinearGradient(...point(x+x1*w,y+y1*h),...point(x+x2*w,y+y2*h));}
      shape.gradient.stops.forEach(([t,color])=>gradient.addColorStop(Math.max(0,Math.min(1,t)),rgb(color)));ctx.fillStyle=gradient;
    }
    ctx.lineWidth=Math.max(1,(shape.stroke_width||.005)*Math.sqrt(layout.w*layout.h));
    if(fill)ctx.fill(p,shape.fill_rule==="evenodd"?"evenodd":"nonzero");
    if(!fill||shape.stroke)ctx.stroke(p);
    ctx.globalAlpha=1;
    if(selection.has(i)){ctx.strokeStyle="#f2dc91";ctx.lineWidth=1;ctx.setLineDash([4,3]);ctx.stroke(p);ctx.setLineDash([]);}
  });
  if(index>=0){
    if(selection.size===1)for(const handle of handles(shapes[index])){const [x,y]=point(...handle.p);ctx.fillStyle="#ffe2a1";ctx.fillRect(x-3,y-3,6,6);}
    const b=selectionBounds(),[x,y]=point(b.left,b.top);
    ctx.strokeStyle="#73cce9";ctx.strokeRect(x,y,(b.right-b.left)*layout.w,(b.bottom-b.top)*layout.h);
    for(const handle of resizeHandles(b)){const [x,y]=point(...handle.p);ctx.fillStyle="#73cce9";ctx.fillRect(x-4,y-4,8,8);}
  }
  if(drag?.mode==="marquee"){ctx.fillStyle="#73cce922";ctx.strokeStyle="#73cce9";ctx.fillRect(...drag.start,drag.end[0]-drag.start[0],drag.end[1]-drag.start[1]);ctx.strokeRect(...drag.start,drag.end[0]-drag.start[0],drag.end[1]-drag.start[1]);}
  $("artShapes").replaceChildren();
  shapes.forEach((shape,i)=>{const button=document.createElement("button");button.textContent=`${i+1}. ${shape.kind}`;button.classList.toggle("active",selection.has(i));button.onclick=event=>{select(i,event.shiftKey||event.ctrlKey||event.metaKey);refresh();canvas.focus();};$("artShapes").append(button);});
  $("artSelectionCount").textContent=`${selection.size} selected`;
}
function refresh(){
  const shape=shapes[index];
  $("artColor").disabled=$("artOpacity").disabled=!shape;
  $("artStroke").disabled=!shape?.stroke;
  if(shape?.stroke)$("artStroke").value=hex(shape.stroke);
  if(shape){$("artColor").value=hex(shape.color);$("artOpacity").value=shape.opacity??1;}
  $("artUndo").disabled=!undo.length;$("artRedo").disabled=!redo.length;
  draw();
}

export async function openArtEditor(selected,timeline){
  try {
    const captured=await request("/api/object-art",{method:"POST",body:JSON.stringify({document:S.doc,level:level().id,object:selected.id,timeline})});
    if(object?.id!==selected.id)drafts.clear();
    const result=drafts.get(selected.id+":"+timeline)||captured;
    activeTimeline=timeline;baseClass=captured.entity_class||baseClass;
    $("artTimeline").value=timeline;
    $("artTimeline").onchange=()=>{drafts.set(object.id+":"+activeTimeline,{...captured,shapes:copy(shapes),aspect,width:size[0],height:size[1]});openArtEditor(object,$("artTimeline").value);};
    object=selected;shapes=copy(result.shapes);aspect=result.aspect;size=[result.width,result.height];select(shapes.length?0:-1);undo=[];redo=[];
    $("artTitle").textContent="Edit artwork: "+(selected.name||selected.entity_class||selected.id);
    $("artReference").src=result.reference||"";
    $("artReference").hidden=!result.reference;
    $("artObject").replaceChildren(...(result.nearby||[{id:selected.id,label:selected.entity_class||selected.id}]).map(item=>{const option=document.createElement("option");option.value=item.id;option.textContent=item.label;return option;}));
    $("artObject").value=selected.id;
    $("artObject").onchange=()=>{const target=level().objects.find(item=>item.id===$("artObject").value);if(target)openArtEditor(target,timeline);};
    $("artError").textContent="";if(!$("artDialog").open)$("artDialog").showModal();panHeld=false;drag=null;fitArtwork();
  } catch(error){notify(error.message,true);}
}
canvas.onpointerdown=event=>{
  canvas.focus();const [x,y]=local(event);
  if(panHeld||event.button===1||event.button===2){event.preventDefault();drag={mode:"pan",start:[x,y],pan:[view.panX,view.panY]};canvas.setPointerCapture(event.pointerId);return;}
  const shape=shapes[index];
  if(shape&&!event.altKey&&!event.shiftKey){const handle=resizeHandles(selectionBounds()).find(h=>Math.hypot(...point(...h.p).map((v,i)=>v-[x,y][i]))<8);if(handle){drag={mode:"resize",side:handle.side,bounds:selectionBounds(),originals:selectedIndices().map(i=>[i,copy(shapes[i])]),start:[x,y],recorded:false};canvas.setPointerCapture(event.pointerId);return;}}
  if(shape&&selection.size===1&&!event.shiftKey){const handle=handles(shape).find(h=>Math.hypot(...point(...h.p).map((v,i)=>v-[x,y][i]))<9);if(handle){drag={mode:"point",handle,start:[x,y],recorded:false};canvas.setPointerCapture(event.pointerId);return;}}
  const selected=shapes.map((shape,i)=>({shape,i})).reverse().find(({shape})=>ctx.isPointInPath(path(shape),x,y)||ctx.isPointInStroke(path(shape),x,y));
  const hit=selected?.i??-1;
  if(hit>=0){
    if(event.shiftKey||event.ctrlKey||event.metaKey)select(hit,true);
    else if(!selection.has(hit))select(hit);
    if(selection.has(hit))drag={mode:"shape",start:[x,y],originals:selectedIndices().map(i=>[i,copy(shapes[i])]),recorded:false};
  }else {if(!event.shiftKey)select(-1);drag={mode:"marquee",start:[x,y],end:[x,y],initial:[...selection]};}
  canvas.setPointerCapture(event.pointerId);
  refresh();
};
canvas.onpointermove=event=>{
  if(!drag)return;const [x,y]=local(event);
  if(drag.mode==="pan"){view.panX=drag.pan[0]+x-drag.start[0];view.panY=drag.pan[1]+y-drag.start[1];draw();return;}
  if(drag.mode==="marquee"){
    drag.end=[x,y];selection=new Set(drag.initial);
    const left=Math.min(x,drag.start[0]),right=Math.max(x,drag.start[0]),top=Math.min(y,drag.start[1]),bottom=Math.max(y,drag.start[1]);
    shapes.forEach((shape,i)=>{const b=shapeBounds(shape),a=point(b.left,b.top),z=point(b.right,b.bottom);if(a[0]>=left&&z[0]<=right&&a[1]>=top&&z[1]<=bottom)selection.add(i);});
    index=selectedIndices().at(-1)??-1;draw();return;
  }
  if(!drag.recorded){if(Math.hypot(x-drag.start[0],y-drag.start[1])<.5)return;history();drag.recorded=true;}
  if(drag.mode==="resize")for(const [i,original] of drag.originals)shapes[i]=resizeShape(original,drag.bounds,drag.side,(x-layout.x)/layout.w,(y-layout.y)/layout.h);
  else if(drag.mode==="point")drag.handle.set([(x-layout.x)/layout.w,(y-layout.y)/layout.h]);
  else for(const [i,original] of drag.originals){shapes[i]=copy(original);translate(shapes[i],(x-drag.start[0])/layout.w,(y-drag.start[1])/layout.h);}
  draw();
};
canvas.onpointerup=()=>{drag=null;refresh();};
canvas.onpointercancel=()=>{drag=null;refresh();};
canvas.oncontextmenu=event=>event.preventDefault();
canvas.addEventListener("wheel",event=>{event.preventDefault();zoomTo(view.zoom*Math.exp(-event.deltaY*.0015),local(event));},{passive:false});
$("artZoomIn").onclick=()=>zoomTo(view.zoom*1.25);
$("artZoomOut").onclick=()=>zoomTo(view.zoom/1.25);
$("artFit").onclick=fitArtwork;
new ResizeObserver(()=>{
  if(!$("artDialog").open)return;
  const viewport=$("artViewport");
  const width=Math.max(100,Math.round(viewport.clientWidth)),height=Math.max(100,Math.round(viewport.clientHeight));
  if(canvas.width!==width||canvas.height!==height){canvas.width=width;canvas.height=height;draw();}
}).observe($("artViewport"));
$("artColor").oninput=()=>{if(index<0)return;history();for(const i of selectedIndices()){shapes[i].color=[1,3,5].map(j=>parseInt($("artColor").value.slice(j,j+2),16));delete shapes[i].gradient;}draw();};
$("artStroke").oninput=()=>{if(index<0)return;history();for(const i of selectedIndices())if(shapes[i].stroke)shapes[i].stroke=[1,3,5].map(j=>parseInt($("artStroke").value.slice(j,j+2),16));draw();};
$("artOpacity").onchange=()=>{if(index<0)return;history();for(const i of selectedIndices())shapes[i].opacity=Math.max(0,Math.min(1,Number($("artOpacity").value)));refresh();};
for(const kind of ["rectangle","ellipse","curve","polygon"]){
  $("artAdd"+kind).onclick=()=>{
    history();const base={color:[178,139,90],opacity:1};
    if(kind==="ellipse")shapes.push({...base,kind,center:[.5,.5],axis_x:[.2,0],axis_y:[0,.2],fill:true});
    else if(kind==="curve")shapes.push({...base,kind:"path",commands:[["M",.2,.5],["C",.35,.2,.65,.8,.8,.5]],fill:false,stroke_width:.012});
    else shapes.push({...base,kind:"polygon",points:kind==="rectangle"?[[.25,.25],[.75,.25],[.75,.75],[.25,.75]]:[[.5,.2],[.8,.8],[.2,.8]]});
    select(shapes.length-1);refresh();
  };
}
$("artDelete").onclick=()=>{if(index<0)return;history();shapes=shapes.filter((_,i)=>!selection.has(i));select(-1);refresh();};
for(const [id,delta] of [["artRaise",1],["artLower",-1]])$(id).onclick=()=>{
  if(index<0)return;history();
  const order=selectedIndices();if(delta>0)order.reverse();
  for(const i of order){const next=i+delta;if(next<0||next>=shapes.length||selection.has(next))continue;[shapes[i],shapes[next]]=[shapes[next],shapes[i]];selection.delete(i);selection.add(next);}
  index=selectedIndices().at(-1)??-1;refresh();
};
$("artUndo").onclick=()=>{if(!undo.length)return;redo.push(snapshot());restore(undo.pop());};
$("artRedo").onclick=()=>{if(!redo.length)return;undo.push(snapshot());restore(redo.pop());};
$("artApply").onclick=async()=>{
  try {
    drafts.set(object.id+":"+activeTimeline,{shapes:copy(shapes),aspect,width:size[0],height:size[1]});
    remember();
    for(const [key,draft] of drafts){
      const timeline=key.split(":").at(-1);
      const result=await request("/api/edit-art",{method:"POST",body:JSON.stringify({shapes:draft.shapes,aspect:draft.aspect,timeline,replace_class:$("artSaveMode").value==="class"?baseClass:null})});
      object[timeline==="lab"?"artwork_past":"artwork_present"]=result.name;
      object.art_width=draft.width;object.art_height=draft.height;art.set(result.name,result);
    }
    drafts.clear();
    $("artDialog").close();changed();notify("Artwork applied to this object. Save Python to keep it.");
  }catch(error){notify(error.message,true);$("artError").textContent=error.message;}
};

$("artDialog").onkeydown=event=>{
  const key=event.key.toLowerCase(),modifier=event.ctrlKey||event.metaKey;
  if(modifier && (key==="z"||key==="y")){
    event.preventDefault();event.stopPropagation();$(key==="y"||event.shiftKey?"artRedo":"artUndo").click();return;
  }
  if(event.target.matches("input,textarea,select"))return;
  if(event.code==="Space"){panHeld=true;event.preventDefault();return;}
  if(modifier&&key==="0"){event.preventDefault();fitArtwork();return;}
  if(modifier&&key==="a"){event.preventDefault();selection=new Set(shapes.map((_,i)=>i));index=shapes.length-1;refresh();return;}
  if(modifier&&["c","x","v","d"].includes(key)){
    event.preventDefault();
    if((key==="c"||key==="x")&&index>=0){shapeClipboard=selectedIndices().map(i=>copy(shapes[i]));if(key==="x")$("artDelete").click();return;}
    const source=key==="d"?selectedIndices().map(i=>shapes[i]):shapeClipboard;
    if(source?.length){history();const pasted=source.map(s=>{const shape=copy(s);translate(shape,.02,.02);return shape;});const start=shapes.length;shapes.push(...pasted);selection=new Set(pasted.map((_,i)=>start+i));index=shapes.length-1;refresh();}return;
  }
  if(event.key==="Delete"||event.key==="Backspace"){event.preventDefault();$("artDelete").click();return;}
  if(index>=0&&["ArrowLeft","ArrowRight","ArrowUp","ArrowDown"].includes(event.key)){
    event.preventDefault();history();const amount=event.shiftKey?10:1;
    for(const i of selectedIndices())translate(shapes[i],(event.key==="ArrowRight"?amount:event.key==="ArrowLeft"?-amount:0)/layout.w,(event.key==="ArrowDown"?amount:event.key==="ArrowUp"?-amount:0)/layout.h);refresh();
  }
};
$("artDialog").onkeyup=event=>{if(event.code==="Space")panHeld=false;};
