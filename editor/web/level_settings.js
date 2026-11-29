import {S,remember,changed,notify,copy} from './state.js';

export function levelFields(container,section,{bounds=true}={}){
  const properties=[['Name','name'],...(bounds?[['Left edge','left'],['Right edge','right'],['Floor Y','floor']]:[]),['Width','width'],['Checkpoint X','checkpoint_x'],['Checkpoint Y','checkpoint_y'],...Object.keys(section.refs||{}).map(key=>['Reference: '+key,'ref:'+key])];
  for(const [label,key] of properties){
    const wrap=document.createElement('label'),input=document.createElement('input');wrap.textContent=label;
    const value=key==='width'?section.right-section.left:key.startsWith('checkpoint_')?section.checkpoint[key.endsWith('x')?0:1]:key.startsWith('ref:')?section.refs[key.slice(4)]:section[key];
    input.type=typeof value==='number'?'number':'text';input.step='any';input.value=value;
    input.onchange=()=>{try{const v=input.type==='number'?Number(input.value):input.value;if(typeof v==='number'&&!Number.isFinite(v))throw Error('Enter a finite number.');
      const candidate=copy(section);if(key==='width'){if(v<=0)throw Error('Width must be positive.');candidate.right=candidate.left+v;}
      else if(key.startsWith('checkpoint_'))candidate.checkpoint[key.endsWith('x')?0:1]=v;
      else if(key.startsWith('ref:'))candidate.refs[key.slice(4)]=v;else candidate[key]=v;
      if(candidate.left>=candidate.right)throw Error('Left edge must be before right edge.');
      remember();Object.assign(section,candidate);changed();
    }catch(error){notify(error.message,true);}};
    wrap.append(input);container.append(wrap);
  }
}

export function showLevelSettings(section){
  const dialog=document.getElementById('settings'),container=document.getElementById('levelSettingsFields');
  container.replaceChildren();const draft=copy(section);
  // Reuse the typed controls while keeping modal edits local until Apply.
  const oldRemember=()=>{};
  const properties=[['Name','name'],['Left edge','left'],['Right edge','right'],['Floor Y','floor'],['Checkpoint X','checkpoint_x'],['Checkpoint Y','checkpoint_y'],...Object.keys(section.refs||{}).map(key=>['Reference: '+key,'ref:'+key])];
  const fields=[];
  for(const [label,key] of properties){const wrap=document.createElement('label'),input=document.createElement('input');wrap.textContent=label;
    let value=key.startsWith('checkpoint_')?draft.checkpoint[key.endsWith('x')?0:1]:key.startsWith('ref:')?draft.refs[key.slice(4)]:draft[key];input.type=typeof value==='number'?'number':'text';input.step='any';input.value=value;wrap.append(input);container.append(wrap);fields.push([key,input]);}
  document.getElementById('applySettings').onclick=()=>{try{for(const [key,input] of fields){const value=input.type==='number'?Number(input.value):input.value;if(typeof value==='number'&&!Number.isFinite(value))throw Error('Enter a finite number.');
      if(key.startsWith('checkpoint_'))draft.checkpoint[key.endsWith('x')?0:1]=value;else if(key.startsWith('ref:'))draft.refs[key.slice(4)]=value;else draft[key]=value;}
    if(draft.left>=draft.right)throw Error('Left edge must be before right edge.');remember();Object.assign(section,draft);dialog.close();changed();
  }catch(error){notify(error.message,true);}};dialog.showModal();
}
