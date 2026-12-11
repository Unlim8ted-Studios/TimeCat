(() => {
  'use strict';
  const config=JSON.parse(document.getElementById('timecat-config').textContent);
  const $=id=>document.getElementById(id);
  const storage={get(k){try{return localStorage.getItem(k)}catch{return null}},set(k,v){try{localStorage.setItem(k,v);return true}catch{return false}}};
  const session=crypto.randomUUID?crypto.randomUUID():Date.now().toString(36)+Math.random().toString(36).slice(2);
  let events=[],queue=[],batch=0,auth=null,expires=0,refresh='',sending=false,nextUpload=0,backoff=15000;
  const state=window.timecat={config,started:false,editing:false,commands:[],consent:false,
    next_command(){return this.commands.shift()||''},
    diagnostics(){return JSON.stringify({format:'timecat-playtest',version:1,mode:config.mode,build:config.buildId,session,events})},
    ready(){ $('tc-status').textContent='Ready';for(const button of document.querySelectorAll('[data-ready]'))button.disabled=false;document.body.dataset.ready='true';},
    show_menu(){this.started=false;$('menu').hidden=false;this.audio.pause(true);},
    note(kind,message){this.push_event(JSON.stringify({event:kind,message:String(message).slice(0,1000)}));},
    push_event(raw){let event;try{event=JSON.parse(raw)}catch{return} event.wallTime=Date.now();events.push(event);if(events.length>10000)events.shift();if(this.consent&&config.mode==='playtest'){queue.push(event);if(queue.length>10000)queue.shift()}},
    download(name,base64,type='application/zip'){const bytes=Uint8Array.from(atob(base64),c=>c.charCodeAt(0));download(name,new Blob([bytes],{type}));},
    persist_edits(base64){if(!storage.set('timecat-edits:'+config.projectId,base64))this.note('storage_full','Download your edits to keep them.');},
    saved_edits(){return storage.get('timecat-edits:'+config.projectId)||''},
    status(text){$('tc-status').textContent=String(text).slice(0,240)},
    error(text){console.error(String(text));this.started=false;$('menu').hidden=false;this.audio.pause(true);this.note('runtime_error',text);$('tc-status').textContent=String(text).slice(0,240);$('runtime-error').hidden=false;$('runtime-error').textContent=String(text).slice(0,1800);},
    checkpoint(text){$('checkpoint').textContent=String(text).slice(0,80)}
  };
  function download(name,blob){const url=URL.createObjectURL(blob),a=document.createElement('a');a.href=url;a.download=name;a.click();setTimeout(()=>URL.revokeObjectURL(url),30000)}
  $('start').onclick=()=>{state.started=true;state.consent=$('consent').checked;$('menu').hidden=true;state.audio.unlock();state.audio.pause(false);$('canvas').focus()};
  $('edit').hidden=!config.dev;
  $('edit').onclick=()=>{state.started=true;state.commands.push('editor');$('menu').hidden=true;state.audio.unlock();$('canvas').focus()};
  $('export-edits').hidden=!config.dev;$('export-edits').onclick=()=>state.commands.push('export');
  $('menu-button').onclick=()=>{state.commands.push('menu');state.show_menu()};
  $('fullscreen').onclick=()=>document.documentElement.requestFullscreen?.().catch(()=>{});
  $('download-log').hidden=config.mode!=='playtest';
  $('download-log').onclick=()=>download('timecat-playtest-'+session+'.json',new Blob([JSON.stringify({format:'timecat-playtest',version:1,mode:config.mode,build:config.buildId,session,events},null,2)],{type:'application/json'}));
  $('telemetry').hidden=config.mode!=='playtest';
  $('consent').onchange=()=>{state.consent=$('consent').checked;if(!state.consent)queue=[]};
  $('mute').onclick=()=>{state.audio.muted=!state.audio.muted;state.audio.master?.gain.setValueAtTime(state.audio.muted?0:1,state.audio.context.currentTime);$('mute').textContent=state.audio.muted?'Unmute':'Mute'};
  document.addEventListener('visibilitychange',()=>{state.note('visibility',document.visibilityState);if(document.hidden){state.commands.push('pause');state.audio.pause(true)}});
  window.addEventListener('error',e=>state.note('browser_error',e.message));
  window.addEventListener('unhandledrejection',e=>state.note('browser_rejection',String(e.reason)));
  window.addEventListener('pagehide',()=>storage.set('timecat-last-playtest',JSON.stringify({session,build:config.buildId,events})));
  const audio=state.audio={context:null,master:null,muted:false,files:new Map(),buffers:new Map(),voices:new Set(),pending:[],music:null,generation:0,effectsGeneration:0,muffled:false,
    unlock(){try{if(!this.context){this.context=new (window.AudioContext||window.webkitAudioContext)();this.master=this.context.createGain();this.master.gain.value=this.muted?0:1;this.master.connect(this.context.destination)}this.context.resume().catch(()=>{});const pending=this.pending.splice(0);for(const args of pending)this.play(...args)}catch(e){state.note('audio_unavailable',String(e))}},
    register(name,data){this.files.set(name,data)},
    async buffer(name){if(!this.buffers.has(name)){const raw=this.files.get(name);if(!raw)throw new Error('Missing sound: '+name);const bytes=Uint8Array.from(atob(raw),c=>c.charCodeAt(0));this.buffers.set(name,this.context.decodeAudioData(bytes.buffer))}return this.buffers.get(name)},
    async play(name,loops,volume,pitch,music){if(!this.context){if(this.pending.length<32)this.pending.push([name,loops,volume,pitch,music]);return}const generation=music?++this.generation:this.generation,effectsGeneration=this.effectsGeneration;try{const buffer=await this.buffer(name);if(music&&generation!==this.generation||!music&&effectsGeneration!==this.effectsGeneration)return;
      if(!music&&this.voices.size>=32)return;
      const source=this.context.createBufferSource(),gain=this.context.createGain(),filter=this.context.createBiquadFilter();source.buffer=buffer;source.loop=loops!==0;source.playbackRate.value=pitch;gain.gain.value=music?0:volume;filter.type='lowpass';const weather=/rain|thunder|crumble|rocks-falling/.test(name);filter.frequency.value=weather&&this.muffled?650:22000;
      source.connect(filter);filter.connect(gain);gain.connect(this.master);const voice={source,gain,filter,name,weather,music,volume};this.voices.add(voice);source.onended=()=>{this.voices.delete(voice);source.disconnect();filter.disconnect();gain.disconnect()};
      if(music){if(this.music)this.fade(this.music,.6);this.music=voice;gain.gain.linearRampToValueAtTime(volume,this.context.currentTime+.6)}
      source.start();if(loops>0)source.stop(this.context.currentTime+buffer.duration*(loops+1)/pitch);
    }catch(e){this.buffers.delete(name);state.note('audio_decode_error',name+': '+String(e))}},
    fade(voice,seconds){try{voice.gain.gain.cancelScheduledValues(this.context.currentTime);voice.gain.gain.setValueAtTime(voice.gain.gain.value,this.context.currentTime);voice.gain.gain.linearRampToValueAtTime(0,this.context.currentTime+seconds);voice.source.stop(this.context.currentTime+seconds+.02)}catch{}},
    stop_music(){this.pending=this.pending.filter(args=>!args[4]);this.generation++;if(this.music)this.fade(this.music,.1);this.music=null},
    stop(){this.effectsGeneration++;this.pending=this.pending.filter(args=>args[4]);for(const v of this.voices)if(!v.music)this.fade(v,.05)},
    release(){this.stop();this.stop_music()},
    pause(value){if(!this.context)return;(value?this.context.suspend():this.context.resume()).catch(()=>{})},
    muffle(){this.muffled=true;if(this.context)for(const v of this.voices)if(v.weather){v.filter.frequency.linearRampToValueAtTime(650,this.context.currentTime+.5);v.gain.gain.linearRampToValueAtTime(v.volume*.22,this.context.currentTime+.5)}},
    fade_environment(ms){if(this.context)for(const v of this.voices)if(v.weather)this.fade(v,ms/1000)}
  };
  async function request(url,options){const controller=new AbortController(),timer=setTimeout(()=>controller.abort(),10000);try{const response=await fetch(url,{...options,signal:controller.signal});if(!response.ok)throw new Error('HTTP '+response.status);return await response.json()}finally{clearTimeout(timer)}}
  async function token(){const firebase=config.firebase;if(auth&&Date.now()<expires)return auth;
    let value;
    if(refresh){value=await request('https://securetoken.googleapis.com/v1/token?key='+encodeURIComponent(firebase.apiKey),{method:'POST',headers:{'Content-Type':'application/x-www-form-urlencoded'},body:new URLSearchParams({grant_type:'refresh_token',refresh_token:refresh})});auth={token:value.id_token,uid:value.user_id};refresh=value.refresh_token}
    else{value=await request('https://identitytoolkit.googleapis.com/v1/accounts:signUp?key='+encodeURIComponent(firebase.apiKey),{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({returnSecureToken:true})});auth={token:value.idToken,uid:value.localId};refresh=value.refreshToken}
    expires=Date.now()+(Number(value.expiresIn||value.expires_in||3600)-60)*1000;return auth;}
  async function flush(){if(sending||!state.consent||!queue.length||!config.firebase?.projectId||Date.now()<nextUpload)return;sending=true;
    const pending=queue.slice(0,50);try{const identity=await token(),firebase=config.firebase;const path='https://firestore.googleapis.com/v1/projects/'+encodeURIComponent(firebase.projectId)+'/databases/(default)/documents/playtests/'+identity.uid+'/sessions/'+session+'/batches/'+String(batch).padStart(8,'0');
      await request(path,{method:'PATCH',headers:{'Content-Type':'application/json',Authorization:'Bearer '+identity.token},body:JSON.stringify({fields:{buildId:{stringValue:config.buildId},sessionId:{stringValue:session},eventCount:{integerValue:String(pending.length)},createdAt:{timestampValue:new Date().toISOString()},eventsJson:{stringValue:JSON.stringify(pending)}}})});queue.splice(0,pending.length);batch++;backoff=15000;nextUpload=Date.now()+15000;
    }catch(e){nextUpload=Date.now()+backoff;backoff=Math.min(120000,backoff*2);state.note('upload_deferred',String(e))}finally{sending=false}}
  setInterval(flush,15000);
})();
