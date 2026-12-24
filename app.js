const faviconSvg = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64"><rect width="64" height="64" rx="14" fill="#161718"/><g fill="none" stroke="#fff" stroke-width="5" stroke-linecap="round" stroke-linejoin="round"><path d="M9 43V21l10 13 10-13v22"/><path d="M54 23c-3-3-14-6-17 1-3 6 4 8 9 10 7 3 11 11 0 12-5 1-8-1-11-4"/></g></svg>';
const favicon = document.createElement('link');
favicon.rel='icon'; favicon.type='image/svg+xml';
favicon.href=URL.createObjectURL(new Blob([faviconSvg],{type:'image/svg+xml'}));
document.head.appendChild(favicon);

const $=id=>document.getElementById(id);
const token=document.querySelector('meta[name=local-token]').content;
const max=256*1024*1024, items=[];
let busy=false;
function el(tag,cls,text){const x=document.createElement(tag);if(cls)x.className=cls;if(text!==undefined)x.textContent=text;return x;}
function size(n){return n<1024?n+' B':n<1048576?(n/1024).toFixed(1)+' KiB':(n/1048576).toFixed(2)+' MiB';}
async function api(route,file){const r=await fetch('/'+route+'?name='+encodeURIComponent(file.name),{method:'POST',headers:{'X-Local-Token':token,'Content-Type':'application/octet-stream'},body:file});if(!r.ok){const j=await r.json().catch(()=>({error:'Local processing failed.'}));throw Error(j.error||'Processing failed.');}return r;}
function update(){const count=items.filter(i=>i.report&&!i.report.protected.length).length;$('summary').textContent=items.length?items.length+' file(s) · '+count+' eligible for cleanup':'Select media to inspect.';$('clear').disabled=busy||!items.length;}
function render(i){const card=i.card;card.replaceChildren();const top=el('div','card-top');top.append(el('div','file-icon',(i.file.name.split('.').pop()||'FILE').slice(0,5).toUpperCase()));const t=el('div','file-text');t.append(el('div','filename',i.file.name),el('div','subtext',size(i.file.size)));top.append(t);card.append(top);
if(i.error){card.append(el('div','warning',i.error));return;}
if(!i.report){card.append(el('div','status','Inspecting locally…'));return;}
const r=i.report;card.append(el('div',r.protected.length?'warning':'status',r.protected.length?'Protected or special media · unchanged':r.metadata.length+' metadata field/group(s) found'));
if(r.protected.length)card.append(el('div','warning',r.protected.join('; ')));
const details=el('details','details');details.append(el('summary','', 'View detected metadata'));const list=el('ul');for(const m of r.metadata){list.append(el('li','',m.kind+(m.detail?' · '+m.detail:'')+(m.ai_hint?' [generator-related hint]':'')));}if(!r.metadata.length)list.append(el('li','','No supported removable fields found. This is not proof of AI origin or absence.'));details.append(list);card.append(details,el('div','subtext',r.method));
if(i.result!==undefined){card.append(el('div','status','Clean copy downloaded · '+size(i.result)));}
if(i.after){
 const key=m=>JSON.stringify([m.kind,m.detail,m.bytes]);
 const remaining=i.after.metadata.map(key);
 const removed=[];
 for(const m of r.metadata){const j=remaining.indexOf(key(m));if(j===-1)removed.push(m);else remaining.splice(j,1);}
 const verify=el('details','details');verify.open=true;
 verify.append(el('summary','','Verified before / after'));
 verify.append(el('div','subtext',r.metadata.length+' detected before · '+i.after.metadata.length+' detected after · '+removed.length+' removed or changed groups'));
 const ul=el('ul');for(const m of removed)ul.append(el('li','','Removed/changed: '+m.kind+(m.detail?' · '+m.detail:'')));
 for(const m of i.after.metadata)ul.append(el('li','','Remaining: '+m.kind+(m.detail?' · '+m.detail:'')));
 if(!removed.length)ul.append(el('li','','No supported metadata changes were confirmed.'));
 verify.append(ul,el('div','subtext','Output re-inspected locally. Technical metadata can remain; not a verdict about AI origin.'));
 card.append(verify);
}const actions=el('div','actions');const btn=el('button','',i.running?'Cleaning…':'Clean & download');btn.disabled=!!(r.protected.length||i.running);btn.onclick=()=>clean(i);actions.append(btn);card.append(actions);}
async function clean(i){if(i.running||i.report?.protected.length)return;i.running=true;render(i);try{const res=await api('clean',i.file);const blob=await res.blob();const link=document.createElement('a');const url=URL.createObjectURL(blob);const header=res.headers.get('Content-Disposition')||'';const m=header.match(/filename\*=UTF-8''(.+)/);link.download=m?decodeURIComponent(m[1]):i.file.name+'_clean';const cleaned=new File([blob],link.download,{type:'application/octet-stream'});i.after=await (await api('inspect',cleaned)).json();link.href=url;document.body.append(link);link.click();link.remove();setTimeout(()=>URL.revokeObjectURL(url),60000);i.result=blob.size;}catch(e){i.error=e.message;}finally{i.running=false;render(i);update();}}
async function add(files){if(busy)return;busy=true;const remain=30-items.length;const newFiles=Array.from(files).slice(0,remain);for(const file of newFiles){const i={file,card:el('article','card')};items.push(i);$('list').append(i.card);if(file.size>max||!file.size){i.error='Maximum 256 MiB per file; empty files are not supported.';render(i);continue;}render(i);try{i.report=await (await api('inspect',file)).json();}catch(e){i.error=e.message;}render(i);update();}busy=false;update();if(files.length>remain)$('summary').textContent+=' · Queue limited to 30 files.';}
$('drop').onclick=()=>$('files').click();$('drop').onkeydown=e=>{if(e.key==='Enter'||e.key===' '){e.preventDefault();$('files').click();}};$('files').onchange=e=>{add(e.target.files);e.target.value='';};
$('drop').ondragover=e=>{e.preventDefault();$('drop').classList.add('drag');};$('drop').ondragleave=()=> $('drop').classList.remove('drag');$('drop').ondrop=e=>{e.preventDefault();$('drop').classList.remove('drag');add(e.dataTransfer.files);};
$('clear').onclick=()=>{if(items.some(i=>i.running))return;items.splice(0);$('list').replaceChildren();update();};
fetch('/health').then(r=>r.json()).then(j=>{$('video-status').textContent=j.video?'MP4 & MOV available':'MP4 & MOV require FFmpeg';}).catch(()=>{$('video-status').textContent='Local server unavailable';});

// Local interface preference only; never store or transmit media.
(function setupTheme(){
 const root=document.documentElement, button=document.getElementById('theme-toggle'), label=document.getElementById('theme-text');
 if(!button||!label)return;
 const glyph=button.querySelector('.theme-symbol');
 function apply(mode){root.dataset.theme=mode;const next=mode==='dark'?'light':'dark';label.textContent=next==='light'?'Light mode':'Dark mode';glyph.textContent=next==='light'?'☀':'☾';button.setAttribute('aria-label','Switch to '+next+' mode');}
 let saved='dark';try{const v=localStorage.getItem('metadata-studio-theme');if(v==='dark'||v==='light')saved=v;}catch(_){}
 apply(saved);
 button.addEventListener('click',()=>{const next=root.dataset.theme==='dark'?'light':'dark';apply(next);try{localStorage.setItem('metadata-studio-theme',next);}catch(_){}});
})();
