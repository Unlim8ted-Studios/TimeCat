import {request,notify} from './state.js';

export function initDocs(){
  const dialog=document.createElement('dialog');dialog.className='docs-dialog';dialog.setAttribute('aria-label','TimeCat editor documentation');
  dialog.innerHTML='<header><strong>TimeCat documentation</strong><button data-close>Close · Esc</button></header><div class="docs-layout"><aside><input type="search" placeholder="Search documentation…" aria-label="Search documentation"><nav></nav></aside><article tabindex="0"></article></div>';
  document.body.append(dialog);const list=dialog.querySelector('nav'),article=dialog.querySelector('article'),search=dialog.querySelector('input');
  let current='README.md',token=0,searchToken=0,history=[],future=[];
  async function open(path,push=true){
    try{const sequence=++token,[file,anchor]=path.split('#');const result=await request('/api/docs?path='+encodeURIComponent(file||current));if(sequence!==token)return;
      if(push&&current!==result.path){history.push(current);future=[];}current=result.path;article.innerHTML=result.html;
      for(const button of list.querySelectorAll('button'))button.classList.toggle('active',button.dataset.path===current);
      article.scrollTop=0;if(anchor)article.querySelector('#'+CSS.escape(anchor))?.scrollIntoView();
    }catch(error){notify(error.message,true);}
  }
  async function contents(){const sequence=++searchToken;try{const result=await request('/api/docs?q='+encodeURIComponent(search.value));if(sequence!==searchToken)return;list.replaceChildren();for(const page of result.pages){const button=document.createElement('button');button.textContent=page.title;button.dataset.path=page.path;button.classList.toggle('active',page.path===current);if(page.excerpt)button.title=page.excerpt;button.onclick=()=>open(page.path);list.append(button);}}catch(error){notify(error.message,true);}}
  dialog.querySelector('[data-close]').onclick=()=>dialog.close();search.oninput=contents;
  article.onclick=event=>{const link=event.target.closest('a');if(!link)return;event.preventDefault();const path=link.getAttribute('href');if(/^https?:/.test(path)){window.open(path,'_blank','noopener,noreferrer');return;}open(path);};
  dialog.addEventListener('keydown',event=>{event.stopPropagation();if(event.altKey&&event.key==='ArrowLeft'&&history.length){future.push(current);open(history.pop(),false);}if(event.altKey&&event.key==='ArrowRight'&&future.length){history.push(current);open(future.pop(),false);}});
  function show(){if(!dialog.open)dialog.showModal();contents();open(current,false);}
  document.getElementById('docsView').onclick=show;
  window.addEventListener('keydown',event=>{if(event.key==='F1'){event.preventDefault();show();}});
}
