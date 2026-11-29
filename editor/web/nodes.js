import {S,$,copy,level,selected,notify,uid,changed,refresh,request} from './state.js';
import {draw as drawWorld,panes,screen} from './scene.js';

const colors={execution:'#e6ede8',number:'#a4d481',boolean:'#ec8194',string:'#cc9be5',color:'#8eb9f5',vector:'#e6cb7b',entity:'#7ad1d7',geometry:'#e9a971',any:'#b3bfc4',array:'#9fb7e7',dictionary:'#bda6df'};
const drafts=new Map();
export const nodes={active:null,open:false,group:'graph',root:null,selection:new Set(),pan:{x:30,y:30},zoom:1,wire:null,drag:null,history:[],future:[],spatial:null};
let canvas,ctx,saveWorld,menu,observer,loadToken=0;
const el=(tag,text,className)=>{const item=document.createElement(tag);if(text!==undefined)item.textContent=text;if(className)item.className=className;return item;};
const graph=()=>{
  const data=nodes.active.content;
  if(nodes.group==='logic')return data.logic;
  if(nodes.group.startsWith('function:')){
    const host=data.kind==='entity'?data:(data.graph??={nodes:[],links:[]});
    return (host.functions??={})[nodes.group.slice(9)];
  }
  return data.kind==='entity'?(data.graphs??={})[nodes.group]:(data.graph??={nodes:[],links:[],variables:{}});
};
const program=()=>nodes.group==='logic'&&graph()?.format==='timecat.program';
const syntax=()=>nodes.group==='logic'&&!program();
const byID=()=>new Map((graph()?.nodes||[]).map(node=>[node.id,node]));
const mark=()=>{nodes.active.dirty=true;S.dirty=true;$('nodeSaveState').textContent='Unsaved graph';$('nodeSaveState').classList.add('dirty');};
function remember(circuits=false){nodes.history.push({content:copy(nodes.active.content),group:nodes.group,root:nodes.root,circuits:circuits?circuitSnapshot():null});nodes.history=nodes.history.slice(-60);nodes.future=[];}
function undo(redo=false){const source=redo?nodes.future:nodes.history,target=redo?nodes.history:nodes.future;if(!source.length)return;const value=source.pop();target.push({content:copy(nodes.active.content),group:nodes.group,root:nodes.root,circuits:value.circuits?circuitSnapshot():null});nodes.active.content=value.content;if(value.circuits)restoreCircuits(value.circuits);nodes.group=value.group;nodes.root=value.root;mark();renderInspector();draw();}

export function hasNodeChanges(){return [...drafts.values()].some(draft=>draft.dirty);}
export async function saveNodeDrafts(savedDocument=JSON.stringify(S.doc)){
  for(const draft of drafts.values()){
    if(JSON.stringify(S.doc)!==savedDocument)return;
    if(!draft.dirty)continue;
    const snapshot=copy(draft.content);
    // The world save has already checked the repository revision and updated
    // geometry; merge graph changes into that same client's new file revision.
    const fresh=await request('/api/nodes?kind='+draft.kind+'&id='+encodeURIComponent(draft.id));
    let changes={};
    const base=copy(draft.base||fresh.content);
    for(const key of draft.kind==='level'?['graph','logic','editor']:['graphs','logic','properties','children','functions','editor','public'])if(snapshot[key]!==undefined)changes[key]=copy(snapshot[key]);
    if(draft.kind==='level'){
      const current=new Map(fresh.content.graph.nodes.filter(n=>n.op==='entity.instance').map(n=>[n.id,n]));
      const existing=new Map(changes.graph.nodes.map(n=>[n.id,n]));
      base.graph??={nodes:[],links:[]};
      const known=new Set(base.graph.nodes.map(n=>n.id));
      for(const node of current.values())if(!known.has(node.id))base.graph.nodes.push(copy(node));
      changes.graph.nodes=[...current.values()].map(node=>({...node,editor:existing.get(node.id)?.editor||node.editor})).concat(changes.graph.nodes.filter(n=>n.op!=='entity.instance'));
      const ids=new Set(changes.graph.nodes.map(n=>n.id));changes.graph.links=changes.graph.links.filter(link=>ids.has(link.from[0])&&ids.has(link.to[0]));
    }
    const result=await request('/api/nodes',{method:'PUT',body:JSON.stringify({kind:draft.kind,id:draft.id,revision:draft.revision,base,changes})});
    draft.revision=result.revision;draft.base=copy(result.content);draft.dirty=JSON.stringify(draft.content)!==JSON.stringify(snapshot);
    if(!draft.dirty)draft.content=result.content;
    S.revision=result.repository_revision;
  }
  if(nodes.active){$('nodeSaveState').textContent='Saved .timecat';$('nodeSaveState').classList.remove('dirty');}
}

export async function openNodes(kind='level',id=level().id,followScript=true){
  try{
    const token=++loadToken;
    const key=kind+':'+id;
    if(!drafts.has(key)||!drafts.get(key).dirty){const result=await request('/api/nodes?kind='+kind+'&id='+encodeURIComponent(id));if(token!==loadToken)return;drafts.set(key,{...result,base:copy(result.content),kind,id,dirty:false});}
    nodes.levelID=level().id;
    nodes.active=drafts.get(key);nodes.open=true;nodes.selection.clear();nodes.history=[];nodes.future=[];
    if(kind==='level')nodes.related=nodes.active.related_graphs||[];
    nodes.group=kind==='level'?'graph':nodes.active.content.logic?'logic':'update';nodes.root=null;nodes.pan={x:30,y:30};nodes.zoom=.85;
    if(kind==='level'){synchronizeInstances();nodes.worldSignature=worldSignature();}
    document.querySelector('.stage').classList.add('nodes-open');$('nodePanel').hidden=false;$('nodesView').classList.add('active');
    $('nodeTitle').textContent=(kind==='level'?'Level / ':kind==='library'?'Library / ':'Entity / ')+id;
    $('nodeLibrary').replaceChildren(el('option','Libraries?'));for(const library of nodes.active.libraries||[]){const option=el('option',library.id);option.value=library.id;$('nodeLibrary').append(option);}
    $('nodeSaveState').textContent=nodes.active.dirty?'Unsaved graph':'Saved .timecat';
    groups();autoArrange(false,true);syncWorldSelection(true);renderInspector();resize();drawWorld();draw();
    if(followScript&&kind==='level'&&id==='rat_chase_6'&&nodes.related.length){await openRelated(nodes.related[0]);return;}
    notify('Nodes: drag sockets to connect · double-click an entity to edit its definition · right-click to add');
  }catch(error){notify(error.message,true);}
}

async function openRelated(source){
  const related=nodes.related,worldID=level().id;await openNodes(source.kind||'library',source.id||source.module,false);
  if(level().id!==worldID||nodes.active?.id!==(source.id||source.module)||nodes.active?.kind!==(source.kind||'library'))return;
  nodes.related=related;nodes.group='logic';nodes.root=nodes.active.content.logic.groups[source.group];nodes.selection.clear();
  $('nodeTitle').textContent='Level / '+level().id+' / '+source.group;groups();autoArrange(false);renderInspector();draw();
}

function synchronizeInstances(){
  const section=S.doc.levels.find(item=>item.id===nodes.active.id);if(!section)return;
  const data=nodes.active.content;data.level=copy(section);data.graph??={nodes:[],links:[]};
  const existing=new Map(data.graph.nodes.map(node=>[node.id,node]));
  data.graph.nodes=section.objects.map((object,index)=>({...existing.get(object.id),id:object.id,op:'entity.instance',entity:object.id,definition:object.definition||object.entity_class||object.type,editor:existing.get(object.id)?.editor||{x:index%4*260,y:Math.floor(index/4)*190}})).concat(data.graph.nodes.filter(node=>node.op!=='entity.instance'));
}

function groups(){
  const select=$('nodeGroup');select.replaceChildren();const data=nodes.active.content;
  const entries=data.kind==='level'?[['graph','Level graph']]:Object.keys(data.graphs||{}).map(key=>[key,key[0].toUpperCase()+key.slice(1)]);
  if(data.logic){entries.push(['logic','Implementation / all groups']);for(const [name,id] of Object.entries(data.logic.groups||{}))entries.push(['syntax:'+id,name]);}
  for(const [index,source] of (nodes.related||[]).entries())entries.push(['related:'+index,'Level script / '+source.group]);
  const host=data.kind==='entity'?data:data.graph;
  for(const name of Object.keys(host?.functions||{}))entries.push(['function:'+name,'Function / '+name]);
  for(const [value,label] of entries){const option=el('option',label);option.value=value;select.append(option);}
  select.value=nodes.group==='logic'&&nodes.root?'syntax:'+nodes.root:nodes.group;
}

function portTypes(node,output){
  if(program())return node.interface?.[output?'outputs':'inputs']||{};
  if(syntax()){
    if(output)return {value:node.output_type||'any'};
    const result={};function refs(value,path){if(value&&typeof value==='object'&&!Array.isArray(value)&&Object.keys(value).length===1&&value.node)result[path]='any';else if(Array.isArray(value))value.forEach((item,index)=>refs(item,path+'/'+index));}
    for(const [key,value] of Object.entries(node.fields||{}))refs(value,key);return result;
  }
  if(node.op==='entity.instance'){
    const types=nodes.active.entity_ports,result={entity:'entity',position:'vector',x:'number',y:'number'};
    const definition=nodes.active.definitions.find(item=>item.id===node.definition);
    const properties={...(definition?.properties||{}),...(node.sockets||{})};
    for(const [name,property] of Object.entries(properties))if(!['game','world','encounter','player'].includes(name))result[name]=types[name]||(typeof property==='string'?property:property.type||'any');
    if(['plate','PressurePlate','ExampleButton'].includes(definition?.base_definition||node.definition))result.pressed='boolean';
    if(['door','Door','ExampleDoor'].includes(definition?.base_definition||node.definition))result.open='boolean';
    if(['piston','Piston'].includes(definition?.base_definition||node.definition))result[output?'powered':'signal']='boolean';
    for(const link of graph().links||[]){const port=link[output?'from':'to'];if(port[0]===node.id)result[port[1]]=types[port[1]]||'any';}
    return result;
  }
  const result={...(nodes.active.operations[node.op]?.[output?'outputs':'inputs']||{})};if(output&&node.output_type&&result.value)result.value=node.output_type;return result;
}

function visibleNodes(){
  const all=graph()?.nodes||[];
  if(program()){const root=all.find(n=>n.id===nodes.root),scope=root?.body_scope||'',ids=new Set(all.filter(n=>(n.scope||'')===scope||n.id===root?.id).map(n=>n.id));for(const link of graph().links)if(ids.has(link.to[0])&&link.to[1]!=='exec')ids.add(link.from[0]);return all.filter(n=>ids.has(n.id));}
  if(!syntax()){
    const linked=new Set((graph().links||[]).flatMap(link=>[link.from[0],link.to[0]]));
    return all.filter(node=>node.op!=='entity.instance'||node.editor?.in_graph===true||linked.has(node.id));
  }
  const records=byID(),seen=new Set(),result=[];
  function visit(id,depth=0){if(seen.has(id)||depth>2||result.length>130)return;const item=records.get(id);if(!item)return;seen.add(id);result.push(item);
    function refs(value){if(value&&typeof value==='object'&&!Array.isArray(value)&&value.node)visit(value.node,depth+1);else if(Array.isArray(value))value.forEach(refs);}
    Object.values(item.fields||{}).forEach(refs);
  }visit(nodes.root||graph().root);return result;
}

function layout(node,index){
  node.editor??={};const p=node.editor;
  if(!syntax()&&node.op==='entity.instance'&&!p.web_layout){p.x=(p.x??index%4*260)*1.15;p.y=(p.y??Math.floor(index/4)*190)*1.4;p.web_layout=true;}
  const x=syntax()?(p.web_x??index%3*290):(p.x??index%4*270),y=syntax()?(p.web_y??Math.floor(index/3)*260):(p.web_y??p.y??Math.floor(index/4)*210);
  const count=Math.max(Object.keys(portTypes(node,false)).length,Object.keys(portTypes(node,true)).length);
  return {x,y,w:250,h:Math.max(92,58+count*22)};
}
function point(x,y){return {x:(x-nodes.pan.x)/nodes.zoom,y:(y-nodes.pan.y)/nodes.zoom};}
function socket(node,box,name,output){const index=Object.keys(portTypes(node,output)).indexOf(name);return {x:box.x+(output?box.w:0),y:box.y+49+index*22};}
function connections(){if(!syntax())return graph().links||[];const result=[];for(const node of visibleNodes())for(const key of Object.keys(portTypes(node,false))){let value=node.fields;for(const part of key.split('/'))value=value[part];result.push({from:[value.node,'value'],to:[node.id,key]});}return result;}
function nodeTitle(node){if(node.op==='entity.instance')return node.id;if(node.op==='literal')return 'Value / '+String(JSON.stringify(node.value)).slice(0,23);return (node.name||node.fields?.name||node.fields?.attr||node.fields?.id||node.op).replace('syntax.','');}

function draw(){
  if(!nodes.open||!nodes.active||!canvas)return;
  const dpr=window.devicePixelRatio||1,w=canvas.clientWidth,h=canvas.clientHeight;ctx.setTransform(dpr,0,0,dpr,0,0);ctx.fillStyle='#101b20';ctx.fillRect(0,0,w,h);
  const step=24*nodes.zoom;ctx.fillStyle='#283940';for(let x=nodes.pan.x%step;x<w;x+=step)for(let y=nodes.pan.y%step;y<h;y+=step)ctx.fillRect(x,y,1,1);
  ctx.save();ctx.translate(nodes.pan.x,nodes.pan.y);ctx.scale(nodes.zoom,nodes.zoom);
  const visible=visibleNodes(),records=new Map(visible.map((node,index)=>[node.id,{node,box:layout(node,index)}]));
  function wire(a,b,color){ctx.beginPath();ctx.moveTo(a.x,a.y);const distance=Math.max(60,Math.abs(b.x-a.x)*.5);ctx.bezierCurveTo(a.x+distance,a.y,b.x-distance,b.y,b.x,b.y);ctx.strokeStyle=color;ctx.lineWidth=2;ctx.stroke();}
  for(const link of connections()){
    const a=records.get(link.from[0]),b=records.get(link.to[0]);if(!a||!b)continue;
    wire(socket(a.node,a.box,link.from[1],true),socket(b.node,b.box,link.to[1],false),colors[portTypes(a.node,true)[link.from[1]]]||colors.any);
  }
  if(nodes.wire){const a=records.get(nodes.wire[0]);if(a)wire(socket(a.node,a.box,nodes.wire[1],true),nodes.wirePoint||{x:0,y:0},'#e7d7a3');}
  for(const [id,{node,box:b}] of records){
    ctx.fillStyle=nodes.selection.has(id)?'#293f45':'#1d2e34';ctx.strokeStyle=nodes.selection.has(id)?'#d5dca4':'#41585e';ctx.lineWidth=nodes.selection.has(id)?2:1;
    ctx.beginPath();ctx.roundRect(b.x,b.y,b.w,b.h,7);ctx.fill();ctx.stroke();
    const category=syntax()?node.category:node.op==='entity.instance'?node.definition:node.category||nodes.active.operations[node.op]?.category||node.op.split('.')[0];
    ctx.fillStyle='#87b7b0';ctx.font='10px Segoe UI';ctx.fillText(category.toUpperCase(),b.x+12,b.y+14);
    ctx.fillStyle='#e4eee7';ctx.font='bold 13px Segoe UI';ctx.fillText(nodeTitle(node).slice(0,31),b.x+12,b.y+32);
    for(const output of [false,true])for(const [name,type] of Object.entries(portTypes(node,output))){
      const p=socket(node,b,name,output);ctx.beginPath();ctx.arc(p.x,p.y,5,0,Math.PI*2);ctx.fillStyle=colors[type]||colors.any;ctx.fill();
      const label=node.socket_labels?.[name]||name;ctx.font='11px Segoe UI';ctx.fillStyle='#bdcfc8';ctx.textAlign=output?'right':'left';ctx.fillText(label.length>16?label.slice(0,15)+'…':label,p.x+(output?-11:11),p.y+4);
    }ctx.textAlign='left';
  }
  ctx.restore();
  if(!visible.length){ctx.textAlign='center';ctx.fillStyle='#c3d8cd';ctx.font='15px Segoe UI';ctx.fillText('Drag objects here from the object list',w/2,h/2-8);ctx.fillStyle='#7e9c94';ctx.font='12px Segoe UI';ctx.fillText('Or press A to add programming nodes',w/2,h/2+16);ctx.textAlign='left';}
  $('nodeZoom').textContent=Math.round(nodes.zoom*100)+'%';
}

function resize(){if(!canvas)return;const dpr=window.devicePixelRatio||1;canvas.width=Math.round(canvas.clientWidth*dpr);canvas.height=Math.round(canvas.clientHeight*dpr);draw();}
function hitSocket(p){for(const [index,node] of visibleNodes().entries()){const box=layout(node,index);for(const output of [false,true])for(const name of Object.keys(portTypes(node,output))){const s=socket(node,box,name,output);if(Math.hypot(p.x-s.x,p.y-s.y)<10/nodes.zoom)return {node,name,output,type:portTypes(node,output)[name]};}}return null;}
function hitNode(p){return [...visibleNodes().entries()].reverse().find(([i,n])=>{const b=layout(n,i);return p.x>=b.x&&p.x<=b.x+b.w&&p.y>=b.y&&p.y<=b.y+b.h;})?.[1];}

function connectPort(target){
  const from=nodes.wire,source=byID().get(from[0]);if(!source||target.output)return;
  const a=portTypes(source,true)[from[1]],b=target.type;
  if(a!==b&&(a==='execution'||b==='execution'||!['any',a].includes(b)&&a!=='any'))throw Error(`Cannot connect ${a} to ${b}`);
  remember(!syntax()&&(graph().links||[]).some(link=>link.binding==='circuit'&&link.to[0]===target.node.id&&link.to[1]===target.name));
  if(syntax()){
    const parts=target.name.split('/');let field=target.node.fields;for(const part of parts.slice(0,-1))field=field[part];field[parts.at(-1)]={node:source.id};
  }else{
    const g=graph();g.links??=[];if(b!=='execution')for(const link of [...g.links])if(link.to[0]===target.node.id&&link.to[1]===target.name)disconnect(link);
    if(program()&&a==='execution')for(const link of [...g.links])if(link.from[0]===from[0]&&link.from[1]===from[1])disconnect(link);
    g.links.push({from:[...from],to:[target.node.id,target.name]});
  }
  nodes.wire=null;mark();renderInspector();draw();
}

function field(label,value,apply,type='any'){
  const wrap=el('label'),title=el('span',label),isJSON=typeof value==='object'&&value!==null;wrap.append(title);
  let input;if(type==='boolean'||typeof value==='boolean'){input=el('input');input.type='checkbox';input.checked=!!value;}
  else if(isJSON){input=el('textarea');input.value=JSON.stringify(value,null,2);input.rows=Math.min(9,input.value.split('\n').length+1);}
  else{input=el('input');input.type=type==='number'||typeof value==='number'?'number':'text';input.step='any';input.value=value??'';}
  input.addEventListener('change',()=>{try{let result=input.type==='checkbox'?input.checked:input.type==='number'?Number(input.value):isJSON?JSON.parse(input.value):input.value;remember();apply(result);mark();draw();drawWorld();}catch(error){notify(error.message,true);}});
  wrap.append(input);$('nodeFields').append(wrap);
}
function button(text,action){const item=el('button',text);item.onclick=()=>Promise.resolve().then(action).catch(error=>notify(error.message,true));$('nodeFields').append(item);return item;}
function renderInspector(){
  const panel=$('nodeFields');panel.replaceChildren();const node=byID().get([...nodes.selection][0]);
  if(!node){panel.append(el('h3','Graph properties'),el('p','Select a node to edit it. Drag from an output socket to an input socket.','muted'));const data=nodes.active.content;
    if(!syntax()){field('Variables',graph().variables||{},value=>graph().variables=value);field('Permitted globals',graph().globals||[],value=>graph().globals=value);button('+ Custom function',newFunction);}
    if(data.kind==='entity'){field('Exposed properties',data.properties||data.public?.properties||{},value=>data.properties=value);field('Children',data.children||[],value=>data.children=value);}
    return;
  }
  panel.append(el('h3',nodeTitle(node)),el('p',node.op,'muted'));
  if(node.op==='entity.instance'){
    button('Select in world',()=>{const index=S.doc.levels.findIndex(item=>item.id===nodes.active.id);if(index>=0){S.current=index;S.view='section';S.selection=new Set([node.entity||node.id]);refresh();}});
    button('Open shared definition',()=>openDefinition(node));button('Make instance unique',()=>makeUnique(node));return;
  }
  if(syntax()){
    if(node.op==='literal')field('Value',node.value,value=>node.value=value,node.output_type);
    else for(const [name,value] of Object.entries(node.fields||{}))field(name,value,value=>{node.fields[name]=value;if(name==='name')groups();});
    button('Open this group',()=>{nodes.root=node.id;nodes.selection.clear();nodes.pan={x:30,y:30};draw();renderInspector();});
    if(node.output_type==='execution')button('Append to current group',()=>{const parent=byID().get(nodes.root||graph().root);if(!Array.isArray(parent?.fields?.body))throw Error('Open a function, class or module group first.');remember();parent.fields.body.push({node:node.id});mark();draw();});
  }else{
    const inputs=portTypes(node,false);
    for(const [name,type] of Object.entries(inputs))if(type!=='execution'&&type!=='entity'){
      const fallback={number:0,boolean:false,string:'',vector:[0,0],color:[255,255,255],geometry:[],array:[],dictionary:{}}[type]??null;
      field(name,node.inputs?.[name]??nodes.active.operations[node.op]?.defaults?.[name]??fallback,value=>(node.inputs??={})[name]=value,type);
    }
    if(['entity.get','variable.get','function.parameter'].includes(node.op)){
      const wrap=el('label','Output type'),select=el('select');for(const type of Object.keys(colors)){const option=el('option',type);select.append(option);}select.value=node.output_type||'any';select.onchange=()=>{remember();node.output_type=select.value;mark();draw();};wrap.append(select);panel.append(wrap);
    }
    if(/^logic\.(greater|less)/.test(node.op))button('Edit threshold in world',()=>{remember();node.editor??={};node.editor.spatial={axis:'x',input:'b'};nodes.spatial=node;mark();drawWorld();notify('Drag the blue boundary in the world view to set this threshold.');});
  }
  const incoming=connections().filter(link=>link.to[0]===node.id);
  if(incoming.length)panel.append(el('h4','Connections'));
  for(const link of incoming)button('Disconnect '+link.to[1],()=>{remember(link.binding==='circuit');if(syntax())throw Error('Replace a syntax connection with a different node.');disconnect(link);mark();renderInspector();draw();});
  button('Delete node',removeSelected).classList.add('node-danger');
}

function disconnect(link){
  for(const id of [link.from[0],link.to[0]]){const node=graph().nodes.find(n=>n.id===id);if(node?.op==='entity.instance')(node.editor??={}).in_graph=true;}
  graph().links=graph().links.filter(item=>item!==link);
  if(link.binding==='circuit'){
    const section=S.doc.levels.find(item=>item.id===nodes.active.id),source=section?.objects.find(o=>o.id===link.from[0]),target=section?.objects.find(o=>o.id===link.to[0]);
    if(source&&target){target.inputs=(target.inputs||[target.source]).filter(name=>name!==source.name);if(target.type==='piston'&&target.source===source.name)target.source=target.inputs[0]||'';}
  }
}
function removeSelected(){const ids=nodes.selection;remember((graph().links||[]).some(link=>link.binding==='circuit'&&(ids.has(link.from[0])||ids.has(link.to[0]))));if(syntax()){
    const graphRoot=graph().root;if(ids.has(graphRoot))throw Error('Keep the root group.');
    for(const node of graph().nodes)for(const value of Object.values(node.fields||{}))if(value?.node&&ids.has(value.node))throw Error('Reconnect this node before deleting it.');
  }else{for(const link of [...(graph().links||[])])if(ids.has(link.from[0])||ids.has(link.to[0]))disconnect(link);}
  for(const node of graph().nodes)if(ids.has(node.id)&&node.op==='entity.instance')(node.editor??={}).in_graph=false;
  graph().nodes=graph().nodes.filter(node=>!ids.has(node.id)||node.op==='entity.instance');ids.clear();mark();renderInspector();draw();}
async function openDefinition(node){const object=S.doc.levels.flatMap(s=>s.objects).find(o=>o.id===(node.entity||node.id));const entry=S.catalog.find(e=>e.kind===object?.type);const name=object?.definition||object?.entity_class||entry?.class||node.definition;await openNodes('entity',name);}
async function makeUnique(node){const object=S.doc.levels.flatMap(s=>s.objects).find(o=>o.id===(node.entity||node.id));if(!object)throw Error('Select an entity instance.');const name=prompt('New reusable definition name',(object.entity_class||node.definition)+'Copy');if(!name)return;const source=object.definition||object.entity_class||S.catalog.find(e=>e.kind===object.type)?.class||node.definition;
  const result=await request('/api/node-entity',{method:'POST',body:JSON.stringify({name,copy_from:source})});if(object.type==='actor')object.entity_class=name;else object.definition=name;S.dirty=true;S.catalog=(await request('/api/meta')).catalog;drafts.set('entity:'+name,{...result,kind:'entity',id:name,dirty:false});await openNodes('entity',name);refresh();}
function newFunction(){const name=prompt('Function name','custom_function');if(!name||!/^[_a-zA-Z]\w*$/.test(name))return;remember();const data=nodes.active.content,host=data.kind==='entity'?data:data.graph;host.functions??={};host.functions[name]??={nodes:[{id:uid('entry'),op:'event.function',editor:{x:0,y:0}}],links:[]};nodes.group='function:'+name;nodes.root=null;nodes.selection.clear();groups();mark();renderInspector();draw();}

function showPalette(x=20,y=20){
  menu.hidden=false;menu.style.left=Math.max(5,Math.min(x,canvas.clientWidth-255))+'px';menu.style.top=Math.max(5,Math.min(y,canvas.clientHeight-290))+'px';$('nodeSearch').value='';palette();$('nodeSearch').focus();
}
function palette(){
  const container=$('nodeOperations');container.replaceChildren();const query=$('nodeSearch').value.toLowerCase();
  const entries=program()?Object.keys(nodes.active.program_templates).map(name=>[name,{category:'Programming'}]):syntax()?Object.keys(nodes.active.syntax_templates).map(name=>[name,{category:'Syntax groups'}]):Object.entries(nodes.active.operations).filter(([op])=>op!=='entity.instance');
  let category='';for(const [op,spec] of entries.sort((a,b)=>(a[1].category+a[0]).localeCompare(b[1].category+b[0]))){if(!(op+' '+spec.category).toLowerCase().includes(query))continue;if(category!==spec.category){category=spec.category;container.append(el('h4',category));}
    const item=el('button',op.replaceAll('.',' / '));item.onclick=()=>{add(op);menu.hidden=true;};container.append(item);}
}
function add(operation){remember();const p=point(canvas.clientWidth*.4,canvas.clientHeight*.35),g=graph();let node;
  if(program()){
    const template=copy(nodes.active.program_templates[operation]),scope=byID().get(nodes.root)?.body_scope||'',ids=new Map(template.nodes.map(n=>[n.id,uid('node')]));
    const first=template.links.find(l=>l.from[0]===template.root&&l.from[1]==='body')?.to[0];
    for(const item of template.nodes){if(item.id===template.root)continue;item.id=ids.get(item.id);item.scope=scope+(item.scope?'.'+item.scope:'');if(item.body_scope&&scope)item.body_scope=scope+'.'+item.body_scope;item.editor={x:p.x+(item.editor.x||0),y:p.y+(item.editor.y||0)};g.nodes.push(item);}
    for(const link of template.links)if(link.from[0]!==template.root)g.links.push({from:[ids.get(link.from[0]),link.from[1]],to:[ids.get(link.to[0]),link.to[1]]});
    for(const [name,id] of Object.entries(template.groups))(g.groups??={})[(scope?scope+'.':'')+name]=ids.get(id);
    node=g.nodes.find(n=>n.id===ids.get(first));
  }else if(syntax()){
    const template=copy(nodes.active.syntax_templates[operation]),ids=new Map(template.nodes.map(n=>[n.id,uid('syntax')]));
    function remap(value){if(Array.isArray(value))return value.map(remap);if(value&&typeof value==='object'){if(value.node&&ids.has(value.node))return {node:ids.get(value.node)};return Object.fromEntries(Object.entries(value).map(([key,item])=>[key,remap(item)]));}return value;}
    for(const item of template.nodes){item.id=ids.get(item.id);item.fields=remap(item.fields);item.editor={web_x:p.x,web_y:p.y};g.nodes.push(item);}
    node=g.nodes.find(n=>n.id===ids.get(template.root));for(const [name,id] of Object.entries(template.groups||{}))(g.groups??={})[name]=ids.get(id);
  }else{node={id:uid('node'),op:operation,inputs:copy(nodes.active.operations[operation]?.defaults||{}),editor:{x:p.x,y:p.y}};g.nodes.push(node);}
  nodes.selection=new Set([node.id]);mark();groups();renderInspector();draw();
}

export function nodeWorldOverlay(context,pane){
  const node=nodes.spatial;if(!nodes.open||!node)return;const axis=node.editor.spatial.axis,value=node.inputs?.b??0;if(!Number.isFinite(value))return;
  const [x,y]=screen(axis==='x'?value:0,axis==='y'?value:0,pane);context.save();context.strokeStyle='#75bafa';context.fillStyle='#a5d7ff';context.setLineDash([7,4]);context.lineWidth=2;context.beginPath();if(axis==='x'){context.moveTo(x,pane.y);context.lineTo(x,pane.y+pane.h);}else{context.moveTo(0,y);context.lineTo(pane.w,y);}context.stroke();context.font='12px Segoe UI';context.fillText(`${axis.toUpperCase()} threshold: ${value}`,Math.max(8,x+8),pane.y+44);context.restore();
}

export function initNodes(save){
  saveWorld=save;canvas=$('nodeCanvas');ctx=canvas.getContext('2d');menu=$('nodePalette');
  $('nodesView').onclick=()=>openNodes();$('nodeClose').onclick=()=>{nodes.open=false;$('nodePanel').hidden=true;document.querySelector('.stage').classList.remove('nodes-open');$('nodesView').classList.remove('active');drawWorld();};
  $('nodeSave').onclick=()=>saveWorld();$('nodeAdd').onclick=()=>showPalette();$('nodeSearch').oninput=palette;
  $('nodeUndo').onclick=()=>undo();$('nodeRedo').onclick=()=>undo(true);$('nodeFit').onclick=fitNodes;$('nodeArrange').onclick=()=>autoArrange(true);
  $('nodeLevel').onclick=()=>openNodes('level',level().id,false);$('nodeLibrary').onchange=()=>{if($('nodeLibrary').value)openNodes('library',$('nodeLibrary').value);};
  $('nodeNewEvent').onclick=()=>{if(nodes.active.content.kind!=='entity'){showPalette();$('nodeSearch').value='event.';palette();return;}const name=prompt('Entity entry point: initialize, update, draw, collision, death, time_travel or a custom event','update');if(!name||!/^[_a-zA-Z]\w*$/.test(name))return;remember();nodes.active.content.graphs??={};nodes.active.content.graphs[name]??={nodes:[{id:uid('entry'),op:nodes.active.operations['event.'+name]?'event.'+name:'event.custom',inputs:{name},editor:{x:0,y:0}}],links:[]};nodes.group=name;nodes.root=null;nodes.selection.clear();groups();mark();renderInspector();draw();};$('nodeNewEntity').onclick=async()=>{try{const name=prompt('New reusable entity name','CustomEntity');if(!name)return;const result=await request('/api/node-entity',{method:'POST',body:JSON.stringify({name})});drafts.set('entity:'+name,{...result,kind:'entity',id:name,dirty:false});S.catalog=(await request('/api/meta')).catalog;await openNodes('entity',name);}catch(error){notify(error.message,true);}};
  $('nodeGroup').onchange=()=>{const value=$('nodeGroup').value;if(value.startsWith('related:')){openRelated(nodes.related[Number(value.slice(8))]);return;}nodes.group=value.startsWith('syntax:')?'logic':value;nodes.root=value.startsWith('syntax:')?value.slice(7):null;nodes.selection.clear();nodes.pan={x:30,y:30};nodes.zoom=.8;autoArrange(false);renderInspector();draw();};
  canvas.addEventListener('contextmenu',event=>{event.preventDefault();showPalette(event.offsetX,event.offsetY);});
  canvas.addEventListener('pointerdown',event=>{
    canvas.focus();const p=point(event.offsetX,event.offsetY);menu.hidden=true;
    if(event.button===1||event.altKey){nodes.drag={mode:'pan',x:event.clientX,y:event.clientY};canvas.setPointerCapture(event.pointerId);return;}if(event.button!==0)return;
    const port=hitSocket(p);if(port){try{if(port.output){nodes.wire=[port.node.id,port.name];nodes.wirePoint=p;}else if(nodes.wire)connectPort(port);else if(!syntax()){remember((graph().links||[]).some(link=>link.binding==='circuit'&&link.to[0]===port.node.id&&link.to[1]===port.name));for(const link of [...(graph().links||[])])if(link.to[0]===port.node.id&&link.to[1]===port.name)disconnect(link);mark();draw();}}catch(error){notify(error.message,true);}return;}
    const node=hitNode(p);if(!node){nodes.selection.clear();nodes.wire=null;renderInspector();draw();return;}
    if(!event.shiftKey&&!nodes.selection.has(node.id))nodes.selection.clear();nodes.selection.add(node.id);if(node.op==='entity.instance'&&nodes.active.kind==='level'){S.selection=new Set([node.entity||node.id]);nodes.worldSelection=level().id+':'+[...S.selection].sort().join(',');refresh();}remember();const positions=new Map(visibleNodes().filter(n=>nodes.selection.has(n.id)).map(n=>[n.id,layout(n,visibleNodes().indexOf(n))]));nodes.drag={mode:'nodes',start:p,positions,moved:false};canvas.setPointerCapture(event.pointerId);renderInspector();draw();
  });
  canvas.addEventListener('pointermove',event=>{
    const p=point(event.offsetX,event.offsetY);if(nodes.wire){nodes.wirePoint=p;draw();}
    if(!nodes.drag)return;const d=nodes.drag;
    if(d.mode==='pan'){nodes.pan.x+=event.clientX-d.x;nodes.pan.y+=event.clientY-d.y;d.x=event.clientX;d.y=event.clientY;}
    else for(const [id,old] of d.positions){const n=byID().get(id);if(!n)continue;const dx=p.x-d.start.x,dy=p.y-d.start.y;n.editor??={};n.editor[syntax()?'web_x':'x']=old.x+dx;n.editor.web_y=old.y+dy;if(!syntax())n.editor.y=old.y+dy;d.moved=true;}
    draw();
  });
  canvas.addEventListener('pointerup',event=>{if(nodes.drag?.moved)mark();nodes.drag=null;if(nodes.wire){const target=hitSocket(point(event.offsetX,event.offsetY));if(target&&!target.output){try{connectPort(target);}catch(error){notify(error.message,true);}}}});
  canvas.addEventListener('dblclick',event=>{const node=hitNode(point(event.offsetX,event.offsetY));if(!node)return;if(node.op==='entity.instance')openDefinition(node);else if(syntax()||program()&&node.body_scope){nodes.root=node.id;nodes.selection.clear();nodes.pan={x:30,y:30};autoArrange(false);renderInspector();draw();}});
  canvas.addEventListener('wheel',event=>{event.preventDefault();const p=point(event.offsetX,event.offsetY);nodes.zoom=Math.max(.2,Math.min(1.8,nodes.zoom*Math.exp(-event.deltaY*.001)));nodes.pan={x:event.offsetX-p.x*nodes.zoom,y:event.offsetY-p.y*nodes.zoom};draw();},{passive:false});
  canvas.addEventListener('keydown',event=>{event.stopPropagation();if(['Delete','Backspace'].includes(event.key)){event.preventDefault();try{removeSelected();}catch(error){notify(error.message,true);}}if(event.key.toLowerCase()==='a'&&!event.ctrlKey)showPalette();if(event.key==='Escape'){nodes.wire=null;menu.hidden=true;draw();}if((event.ctrlKey||event.metaKey)&&event.key==='s'){event.preventDefault();saveWorld();}if((event.ctrlKey||event.metaKey)&&event.key==='z'){event.preventDefault();undo(event.shiftKey);}});
  // Spatial nodes share a draggable world boundary with their numeric socket.
  let movingBoundary=false;const world=$('canvas');
  world.addEventListener('pointerdown',event=>{if(!nodes.spatial||!nodes.open)return;const rect=world.getBoundingClientRect(),x=event.clientX-rect.left,y=event.clientY-rect.top,pane=panes().find(p=>y>=p.y&&y<=p.y+p.h);if(!pane)return;const [sx]=screen(nodes.spatial.inputs?.b??0,0,pane);if(Math.abs(sx-x)>10)return;event.stopImmediatePropagation();event.preventDefault();remember();movingBoundary=true;world.setPointerCapture(event.pointerId);},true);
  world.addEventListener('pointermove',event=>{if(!movingBoundary)return;event.stopImmediatePropagation();const rect=world.getBoundingClientRect();nodes.spatial.inputs??={};nodes.spatial.inputs.b=Math.round(((event.clientX-rect.left)/S.zoom+S.camera.x)*1000)/1000;mark();drawWorld();draw();},true);
  world.addEventListener('pointerup',event=>{if(movingBoundary){event.stopImmediatePropagation();movingBoundary=false;renderInspector();}},true);
  S.callbacks.selectionChanged=()=>syncWorldSelection();
  S.callbacks.nodeWorldOverlay=nodeWorldOverlay;S.callbacks.openEntityNodes=object=>{const entry=S.catalog.find(e=>e.kind===object.type);openNodes('entity',object.entity_class||entry?.class||object.type);};
  S.callbacks.levelChanged=id=>{
    if(!nodes.open)return;
    if(nodes.levelID!==id){nodes.levelID=id;nodes.spatial=null;openNodes('level',id);return;}
    if(nodes.active?.kind==='level'&&nodes.active.id===id&&nodes.worldSignature!==worldSignature()){
      synchronizeInstances();const section=level(),plates=new Map(section.objects.filter(object=>object.type==='plate').map(object=>[object.name,object.id]));
      const g=nodes.active.content.graph;g.links=(g.links||[]).filter(link=>link.binding!=='circuit');
      for(const target of section.objects.filter(object=>['door','piston'].includes(object.type)))for(const name of target.inputs||[target.source])if(plates.has(name))g.links.push({from:[plates.get(name),'pressed'],to:[target.id,target.type==='door'?'open':'signal'],binding:'circuit'});
      g.circuit_version=2;
      nodes.worldSignature=worldSignature();draw();
    }
  };
  initResize();
  canvas.addEventListener('dragover',event=>{if([...event.dataTransfer.types].includes('application/x-timecat-object')){event.preventDefault();event.dataTransfer.dropEffect='copy';canvas.classList.add('node-drop-target');}});
  canvas.addEventListener('dragleave',()=>canvas.classList.remove('node-drop-target'));
  canvas.addEventListener('drop',event=>{event.preventDefault();canvas.classList.remove('node-drop-target');try{const object=JSON.parse(event.dataTransfer.getData('application/x-timecat-object'));dropObject(object,point(event.offsetX,event.offsetY));}catch(error){notify(error.message,true);}});
  observer=new ResizeObserver(()=>{resize();drawWorld();});observer.observe(canvas);
}

export {draw as drawNodeGraph,visibleNodes as visibleGraphNodes,portTypes as nodePorts};

export function dropObject(payload,position){
  if(syntax())throw Error('Choose a gameplay graph before adding an object reference.');
  const section=S.doc.levels.find(section=>section.id===payload.level),object=section?.objects.find(object=>object.id===payload.id);
  if(!object)throw Error('This object is no longer in the level.');
  if(nodes.active.kind==='level'&&nodes.active.id!==section.id)throw Error('Switch to this object’s level first.');
  remember();let node=graph().nodes.find(node=>node.id===object.id);
  if(!node){node={id:object.id,op:'entity.instance',entity:object.id,definition:object.definition||object.entity_class||object.type};graph().nodes.push(node);}
  node.editor={...node.editor,x:position.x,y:position.y,web_y:position.y,in_graph:true,web_layout:true};
  nodes.selection=new Set([node.id]);mark();if(nodes.active.kind==='level'){S.selection=new Set([object.id]);refresh();}renderInspector();draw();
}

export function fitNodes(){
  const visible=visibleNodes();if(!visible.length){nodes.pan={x:30,y:30};nodes.zoom=1;draw();return;}
  const boxes=visible.map(layout),left=Math.min(...boxes.map(b=>b.x)),top=Math.min(...boxes.map(b=>b.y));
  const right=Math.max(...boxes.map(b=>b.x+b.w)),bottom=Math.max(...boxes.map(b=>b.y+b.h));
  nodes.zoom=Math.max(.12,Math.min(1,(canvas.clientWidth-70)/(right-left),(canvas.clientHeight-65)/(bottom-top)));
  nodes.pan={x:30-left*nodes.zoom,y:25-top*nodes.zoom};draw();
}

export function autoArrange(force=true,onlyOnce=false){
  const visible=visibleNodes();if(!visible.length)return;
  const g=graph();g.editor??={};
  if(onlyOnce&&g.editor.web_auto_arranged===1)return;
  if(force)remember();
  const records=new Map(visible.map(node=>[node.id,node])),edges=connections().filter(link=>records.has(link.from[0])&&records.has(link.to[0])&&records.get(link.to[0]).op!=='time.previous');
  const incoming=new Map(visible.map(node=>[node.id,[]])),outgoing=new Map(visible.map(node=>[node.id,[]]));
  for(const edge of edges){incoming.get(edge.to[0]).push(edge.from[0]);outgoing.get(edge.from[0]).push(edge.to[0]);}
  const count=new Map([...incoming].map(([id,items])=>[id,items.length])),rank=new Map(visible.map(node=>[node.id,0]));
  const queue=visible.filter(node=>!count.get(node.id)).map(node=>node.id),done=new Set();
  while(queue.length){const id=queue.shift();if(done.has(id))continue;done.add(id);for(const target of outgoing.get(id)){rank.set(target,Math.max(rank.get(target),rank.get(id)+1));count.set(target,count.get(target)-1);if(count.get(target)===0)queue.push(target);}}
  // Feedback loops retain a stable order while their wires return to the left.
  for(const node of visible)if(!done.has(node.id))rank.set(node.id,0);
  const columns=new Map();for(const node of visible){const column=rank.get(node.id);if(!columns.has(column))columns.set(column,[]);columns.get(column).push(node);}
  const centers=new Map();
  for(const [column,items] of [...columns].sort((a,b)=>a[0]-b[0])){
    const order=node=>{const values=incoming.get(node.id).map(id=>centers.get(id)).filter(Number.isFinite);return values.length?values.reduce((a,b)=>a+b,0)/values.length:0;};
    items.sort((a,b)=>order(a)-order(b)||nodeTitle(a).localeCompare(nodeTitle(b),undefined,{numeric:true}));
    let y=0;
    for(const node of items){const box=layout(node,visible.indexOf(node)),x=column*330;node.editor??={};
      if(syntax()){node.editor.web_x=x;node.editor.web_y=y;}else{node.editor.x=x;node.editor.y=y;node.editor.web_y=y;node.editor.web_layout=true;}
      centers.set(node.id,y+box.h/2);y+=box.h+45;
    }
  }
  g.editor.web_auto_arranged=1;mark();fitNodes();renderInspector();
}

function initResize(){
  const stage=document.querySelector('.stage'),handle=$('nodeResizeHandle');
  const apply=value=>{const height=stage.clientHeight;const minimum=Math.min(.7,180/height),maximum=Math.max(minimum,1-120/height);const ratio=Math.max(minimum,Math.min(maximum,value));stage.style.setProperty('--node-panel-height',(ratio*100)+'%');localStorage.setItem('timecat.nodePanelRatio',String(ratio));resize();drawWorld();};
  const saved=Number(localStorage.getItem('timecat.nodePanelRatio'));if(saved>.1&&saved<.95)apply(saved);
  let dragging=false;
  handle.addEventListener('pointerdown',event=>{dragging=true;handle.setPointerCapture(event.pointerId);event.preventDefault();});
  handle.addEventListener('pointermove',event=>{if(!dragging)return;const box=stage.getBoundingClientRect();apply((box.bottom-event.clientY)/box.height);});
  handle.addEventListener('pointerup',()=>dragging=false);
  handle.addEventListener('pointercancel',()=>dragging=false);
  handle.addEventListener('keydown',event=>{if(['ArrowUp','ArrowDown'].includes(event.key)){event.preventDefault();apply($('nodePanel').clientHeight/stage.clientHeight+(event.key==='ArrowUp'?.05:-.05));}});
}

function worldSignature(){return JSON.stringify(level().objects.map(object=>[object.id,object.type,object.name,object.definition||object.entity_class,object.inputs]));}
export function reloadNodeDrafts(){drafts.clear();nodes.active=null;nodes.spatial=null;nodes.selection.clear();if($('nodeFields'))$('nodeFields').replaceChildren(el('p','Loading graph?','muted'));if(nodes.open)openNodes('level',level().id);}

export function syncWorldSelection(force=false){
  if(!nodes.open||!nodes.active||nodes.active.kind!=='level'||syntax()||nodes.active.id!==level().id)return;
  const signature=level().id+':'+[...S.selection].sort().join(',');
  if(!force&&nodes.worldSelection===signature)return;
  nodes.worldSelection=signature;
  const visible=visibleNodes(),wanted=visible.filter(node=>node.op==='entity.instance'&&S.selection.has(node.entity||node.id));
  nodes.selection=new Set(wanted.map(node=>node.id));
  if(wanted.length){
    const box=layout(wanted[0],visible.indexOf(wanted[0])),x=box.x*nodes.zoom+nodes.pan.x,y=box.y*nodes.zoom+nodes.pan.y;
    if(x<5||y<5||x+box.w*nodes.zoom>canvas.clientWidth-5||y+box.h*nodes.zoom>canvas.clientHeight-5){
      nodes.pan={x:canvas.clientWidth/2-(box.x+box.w/2)*nodes.zoom,y:canvas.clientHeight/2-(box.y+box.h/2)*nodes.zoom};
    }
  }
  renderInspector();draw();
}

function circuitSnapshot(){const section=S.doc.levels.find(section=>section.id===(nodes.active.kind==='level'?nodes.active.id:level().id));return section?{id:section.id,targets:section.objects.filter(o=>['door','piston'].includes(o.type)).map(o=>({id:o.id,inputs:copy(o.inputs),source:o.source})),wires:copy(section.objects.filter(o=>o.type==='wire'))}:null;}
function restoreCircuits(snapshot){const section=S.doc.levels.find(section=>section.id===snapshot.id);if(!section)return;for(const value of snapshot.targets){const target=section.objects.find(o=>o.id===value.id);if(!target)continue;for(const key of ['inputs','source'])if(value[key]===undefined)delete target[key];else target[key]=copy(value[key]);}section.objects=section.objects.filter(o=>o.type!=='wire').concat(copy(snapshot.wires));nodes.worldSignature=worldSignature();drawWorld();}
