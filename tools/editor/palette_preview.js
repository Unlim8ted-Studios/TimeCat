import {request} from "./state.js";

const cache=new Map();
function icon(entry){
  const color=entry.color||"#a7bcaa",name=entry.entity_class||entry.class||entry.kind;
  let drawing=`<rect x="14" y="11" width="44" height="32" rx="3" fill="${color}"/><path d="M14 11L58 43M58 11L14 43" stroke="#253438" stroke-width="2"/>`;
  if(/tree|grass|plant/i.test(name))drawing=`<path d="M36 49V19" stroke="#9b7048" stroke-width="5"/><circle cx="36" cy="20" r="17" fill="${color}"/>`;
  else if(/door/i.test(name))drawing=`<path d="M21 49V5H52V49" fill="#1b292e" stroke="${color}" stroke-width="5"/><path d="M35 9V47" stroke="${color}"/><circle cx="43" cy="29" r="2" fill="#edd88a"/>`;
  else if(/plate|piston/i.test(name))drawing=`<path d="M14 45H60V34H14Z" fill="${color}"/><path d="M22 32H52" stroke="#e8c997" stroke-width="5"/>`;
  else if(/particle|bubble/i.test(name))drawing=[ [16,30,3],[34,14,4],[52,33,5],[31,43,2],[58,10,2] ].map(([x,y,r])=>`<circle cx="${x}" cy="${y}" r="${r}" fill="${color}"/>`).join("");
  else if(/terrain|ground|floor|block|collision/i.test(name))drawing=`<path d="M4 24L20 19L33 25L49 16L68 20V49H4Z" fill="${color}"/><path d="M4 24L20 19L33 25L49 16L68 20" fill="none" stroke="#c9d5a2" stroke-width="3"/>`;
  else if(/wire/i.test(name))drawing=`<path d="M7 40H26V15H60" fill="none" stroke="${color}" stroke-width="4"/><circle cx="7" cy="40" r="5" fill="${color}"/><circle cx="60" cy="15" r="5" fill="${color}"/>`;
  return "data:image/svg+xml,"+encodeURIComponent(`<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 72 54">${drawing}</svg>`);
}
async function artwork(entry){
  const data=await request("/api/art?name="+encodeURIComponent(entry.entity_class||entry.class));
  const canvas=document.createElement("canvas");canvas.width=144;canvas.height=108;
  const ctx=canvas.getContext("2d"),aspect=data.aspect||1;
  const width=Math.min(136,100*aspect),height=width/aspect,x=(144-width)/2,y=(108-height)/2;
  for(const shape of data.shapes){
    ctx.beginPath();shape.points.forEach(([a,b],i)=>i?ctx.lineTo(x+a*width,y+b*height):ctx.moveTo(x+a*width,y+b*height));
    ctx.globalAlpha=shape.opacity??1;ctx.fillStyle=ctx.strokeStyle=`rgb(${shape.color.join(",")})`;
    if(shape.kind==="polygon"){ctx.closePath();ctx.fill();}else ctx.stroke();
  }
  return canvas.toDataURL();
}
const observer=new IntersectionObserver(entries=>{for(const item of entries)if(item.isIntersecting){observer.unobserve(item.target);const {entry}=item.target;if(!entry.asset)continue;const name=entry.entity_class||entry.class;if(!cache.has(name))cache.set(name,artwork(entry).catch(()=>icon(entry)));cache.get(name).then(src=>item.target.src=src);}},{rootMargin:"100px"});
export function thumbnail(entry){const image=document.createElement("img");image.alt="";image.src=icon(entry);image.entry=entry;observer.observe(image);return image;}
export function clearThumbnails(){observer.disconnect();}
