/* FYE Browser Bridge, lado do HUB: escolhe a plataforma, adapta o prompt, copia e abre. Nunca gera nada sozinho nem marca cena como pronta. */
(()=>{
"use strict";
const FLOW="https://flow.google.com/";
/* assist: "flow" tem adaptador próprio na extensão; "campo" depende de o site ter um campo de prompt reconhecível. */
const CATALOG=[
 ["flow","Google Flow",FLOW,["video","image"],"flow","Usa os créditos da sua assinatura Google. Clipes de 4, 6 ou 8 s."],
 ["gemini","Google Gemini","https://gemini.google.com/app",["video","image"],"campo","Usa a cota da sua conta Google."],
 ["grok","Grok Imagine","https://grok.com/imagine",["video","image"],"campo","Usa a cota da sua conta."],
 ["kling","Kling AI","https://kling.ai/app/",["video"],"campo","Consome créditos da plataforma."],
 ["runway","Runway","https://app.runwayml.com/",["video"],"campo","Consome créditos da plataforma."],
 ["luma","Luma AI","https://dream-machine.lumalabs.ai/",["video"],"campo","Consome créditos da plataforma."],
 ["pika","Pika","https://pika.art/",["video"],"campo","Consome créditos da plataforma."],
 ["hailuo","Hailuo AI","https://hailuoai.video/",["video"],"campo","Consome créditos da plataforma."],
 ["chatgpt","ChatGPT","https://chatgpt.com/",["image"],"campo","Usa o limite de imagens do seu plano."],
 ["midjourney","Midjourney","https://www.midjourney.com/",["image"],"campo","Exige assinatura da plataforma."],
 ["leonardo","Leonardo AI","https://app.leonardo.ai/",["image"],"campo","Consome créditos da plataforma."],
 ["ideogram","Ideogram","https://ideogram.ai/",["image"],"campo","Consome créditos da plataforma."],
 ["elevenlabs","ElevenLabs","https://elevenlabs.io/app/speech-synthesis/text-to-speech",["voice"],"campo","Consome caracteres do seu plano."],
 ["elevensfx","ElevenLabs Efeitos","https://elevenlabs.io/app/sound-effects",["sound"],"campo","Consome créditos do seu plano."],
 ["aistudio","Google AI Studio","https://aistudio.google.com/generate-speech",["voice"],"campo","Usa a cota da sua conta Google."]
].map(([id,name,url,kinds,assist,note])=>({id,name,url,kinds,assist,note}));
const KINDS={video:"seu vídeo",image:"sua imagem",voice:"sua narração",sound:"seus efeitos sonoros"};
const KEY="ivc:bridge:v1", LIMIT=12000;
const esc=t=>String(t??"").replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const https=raw=>{try{const u=new URL(raw);return u.protocol==="https:"&&!u.username&&!u.password&&u.origin!==location.origin?u.href:""}catch{return ""}};
function prefs(){
 let p={};try{p=JSON.parse(localStorage.getItem(KEY))||{}}catch{}
 return {favorite:p.favorite||{},custom:Array.isArray(p.custom)?p.custom:[],hidden:Array.isArray(p.hidden)?p.hidden:[],edit:p.edit||{}};
}
const store=p=>localStorage.setItem(KEY,JSON.stringify(p));
function platforms(kind){
 const p=prefs();
 return [...CATALOG,...p.custom.map(c=>({...c,assist:"campo",note:"Plataforma adicionada por você.",custom:true}))]
  .filter(x=>x.kinds.includes(kind)&&!p.hidden.includes(x.id)).map(x=>({...x,...p.edit[x.id],id:x.id,kinds:x.kinds}));
}
function favorite(kind,list=platforms(kind)){const f=prefs().favorite[kind];return (list.find(x=>x.id===f)||list[0])?.id}

/* ---------- prompts */
const cast=(scene,production)=>{
 const names=(scene.character||"").split(",").map(s=>s.trim()).filter(Boolean);
 return names.map(n=>(production.characters||[]).find(c=>c.name.toLowerCase()===n.toLowerCase())||{name:n});
};
const spoken=scene=>(scene.dialogue||"").split("\n").map(l=>l.trim()).filter(Boolean).map(l=>{
 const names=(scene.character||"").split(",").map(s=>s.trim()).filter(Boolean),m=/^([^:]{1,60}):\s*(.+)$/.exec(l);
 if(m&&names.some(n=>n.toLowerCase()===m[1].toLowerCase()))return [m[1],m[2]];
 return [names[0]||"",l];
});
function prompt(scene,index,kind,production,platform){
 const id=platform?.id||favorite(kind)||"",who=cast(scene,production),lines=spoken(scene),prev=production.scenes?.[index-2];
 const look=production.look, extra=[platform?.instructions].filter(Boolean),join=a=>a.filter(Boolean).join("\n");
 if(kind==="voice"){
  const voices=who.filter(c=>c.voice).map(c=>`${c.name}: ${c.voice}`).join("; ");
  const text=lines.map(([n,t])=>new Set(lines.map(l=>l[0])).size>1&&n?`${n}: ${t}`:t).join("\n");
  if(!text)return "";
  return id==="aistudio"?join([`Read in Brazilian Portuguese, ${look?.voice||"natural acting"}.`+(voices?` Voices: ${voices}.`:""),...extra,"",text]):join([text,...extra]);
 }
 if(kind==="sound")return join([`Sound effects only, no speech and no music, ${scene.duration} seconds.`,`Scene: ${scene.visual||scene.setting}`,scene.setting&&`Ambience: ${scene.setting}`,...extra]);
 const people=who.map(c=>c.name+(c.description?` (${c.description})`:"")).join("; ");
 const base=scene.prompt||join([`Scene: ${scene.visual}`,scene.setting&&`Location and light: ${scene.setting}`]);
 const core=look&&!base.includes(look.look)?join([base,`Style: ${look.look}.`]):base;
 if(kind==="image"){
  const single=production.kind==="image";
  if(id==="midjourney")return [core.replace(/\n/g,", "),people&&`characters: ${people}`,production.style==="infantil"?"cinematic":"cinematic, photorealistic",...extra].filter(Boolean).join(", ")+" --ar 9:16";
  return join([single?core:`Create one vertical 9:16 cinematic still: the opening frame of scene ${index}.`,single?"Vertical 9:16.":core,people&&`Keep these characters identical in every image: ${people}`,!single&&(production.style==="infantil"?"":"Photorealistic, ")+"no captions, no watermark.",...extra]);
 }
 const narrated=look?.narrated&&lines.every(([n])=>!n||/^narra/i.test(n));   // a voz entra na montagem; no vídeo sairia dobrada
 const talk=narrated?"Nobody speaks on camera and there is no voice-over; narration is added later in editing.":lines.length?"Dialogue, spoken in Brazilian Portuguese with accurate lip sync:\n"+lines.map(([n,t])=>`${n||"Character"} says: "${t}"`).join("\n"):"No dialogue.";
 const move=scene.motion&&`Camera and movement: ${scene.motion}`;
 const keep=prev?`Continuity: same characters, wardrobe, location and light as the previous scene (${(prev.visual||"").slice(0,160)}).`:"";
 if(id==="runway")return join([move,core,people&&`Characters: ${people}`,keep,...extra]);
 if(id==="kling")return join([core,people&&`Characters: ${people}`,move,talk,`Vertical 9:16, ${scene.duration} seconds.`,...extra,"Negative prompt: subtitles, captions, watermark, distorted hands, extra people"]);
 const size=id==="flow"?[4,6,8].find(n=>n>=scene.duration)||8:scene.duration;
 return join([`Vertical 9:16 cinematic video, one continuous shot, ${size} seconds.`,core,people&&`Characters, keep identical across scenes: ${people}`,move,talk,"Audio: natural ambience matching the scene, no music.",keep,"No subtitles, no on-screen captions, no watermark.",...extra]);
}

/* ---------- copiar e abrir */
function copy(text){
 const a=document.createElement("textarea");a.value=text;a.setAttribute("readonly","");a.style.position="fixed";a.style.opacity="0";
 (document.querySelector(".ivcBridge")||document.body).append(a);a.select();
 let ok=false;try{ok=document.execCommand("copy")}catch{}
 a.remove();return ok;
}
let serial=0;
function extension(job,ready,later){
 const id=`fye-${Date.now()}-${++serial}`;let answered=false;
 const hear=e=>{
  if(e.source!==window||e.origin!==location.origin||e.data?.type!=="FYE_BRIDGE"||e.data.id!==id)return;
  if(!answered){answered=true;ready(e.data.status==="ready");if(e.data.status!=="ready")stop()}
  else{later(e.data.status);stop()}
 };
 const stop=()=>window.removeEventListener("message",hear);
 window.addEventListener("message",hear);
 window.postMessage({type:"FYE_PREPARE",id,prompt:job.prompt,url:job.url,scene:job.scene},location.origin);
 setTimeout(()=>{if(!answered){answered=true;ready(null);stop()}},500);
 setTimeout(stop,120000);
}

function open({scene,index,kind,production,onStatus=()=>{}}){
 const direct=kind==="flow";if(direct)kind="video";
 document.querySelector(".ivcBridge")?.remove();
 const before=document.activeElement,box=document.createElement("div");
 box.className="ivcBridge";(document.querySelector("#agency")||document.body).append(box);
 const q=s=>box.querySelector(s);let chosen=direct?"flow":favorite(kind),edited={};
 const close=()=>{box.remove();before?.focus?.()};
 const text=p=>edited[p.id]??prompt(scene,index,kind,production,p);
 const refs=()=>[["Quadro final da cena anterior",production.scenes?.[index-2]?.frame],[kind==="video"?"Imagem inicial":"Imagem da cena",kind==="image"?null:scene.image],["Imagem final",kind==="video"?scene.end:null],...cast(scene,production).map(c=>[c.name,c.image])].filter(r=>r[1]);
 function draw(focus){
  const list=platforms(kind);let p=list.find(x=>x.id===chosen)||list[0];chosen=p?.id;
  const value=p?text(p):"",late=kind==="video"&&p?.id==="flow"&&scene.duration>8;
  box.innerHTML=`<div class="brCard" role="dialog" aria-modal="true" aria-labelledby="brTitle"><header><div><small>CENA ${index} · ${esc(scene.duration)} S</small><h2 id="brTitle">Onde deseja criar ${KINDS[kind]}?</h2></div><button type="button" data-b="close" aria-label="Fechar">✕</button></header>
  <div class="brGrid" role="radiogroup" aria-label="Plataforma">${list.map(x=>`<button type="button" role="radio" aria-checked="${x.id===chosen}" data-p="${esc(x.id)}"><b>${esc(x.name)}</b><span>${x.assist==="flow"?"Preenche com a extensão":"Copiar e abrir"}</span>${prefs().favorite[kind]===x.id||(!prefs().favorite[kind]&&x===list[0])?"<em>Preferida</em>":""}</button>`).join("")}<button type="button" class="brAdd" data-b="add"><b>+ Outra</b><span>Adicionar site</span></button></div>
  ${p?`<p class="brNote">${esc(p.note)} O HUB não gera nem paga nada: quem confirma é você, na plataforma.${late?" <strong>O Flow faz até 8 s por clipe; reduza a duração desta cena.</strong>":""}</p>
  <label>Prompt para ${esc(p.name)}<textarea rows="9" maxlength="${LIMIT}">${esc(value)}</textarea></label>
  ${value?"":`<p role="alert">${kind==="voice"?"Esta cena não tem fala para narrar.":"Descreva a cena antes."}</p>`}
  ${refs().length?`<div class="brRefs"><small>REFERÊNCIAS PARA ENVIAR JUNTO</small>${refs().map(([n,u])=>`<a href="${esc(u)}" download><img src="${esc(u)}" alt="">${esc(n)}</a>`).join("")}</div>`:""}
  <div class="brActions"><button type="button" class="go" data-b="send" ${value?"":"disabled"}>${kind==="video"&&p.id==="flow"?"Enviar para o Google Flow":"Copiar e abrir "+esc(p.name)}</button><button type="button" data-b="copy" ${value?"":"disabled"}>Só copiar</button><button type="button" data-b="fav">Tornar preferida</button><button type="button" data-b="edit">Configurar</button></div>`:"<p>Nenhuma plataforma ativa para este tipo.</p>"}
  ${p?`<p class="brNote">${p.model?"Modelo: "+esc(p.model)+". Escolha-o na plataforma. ":""}${p.assist==="flow"?"Assistido: com a extensão, o texto entra no campo e você confirma. Imagens são anexadas por você.":"Somente cópia: cole o prompt na plataforma."}</p>`:""}<p class="brStatus" role="status"></p><div class="brForm" hidden></div>
  <details><summary>Extensão FYE Browser Bridge</summary><p>Com ela, o HUB entrega o prompt e você confirma o preenchimento na aba do Flow. Sem ela, o prompt vai copiado.</p><a href="/fyehub/web/FYE-Browser-Bridge.zip" download>Baixar extensão</a><ol><li>Extraia o ZIP em uma pasta fixa.</li><li>Abra chrome://extensions e ligue o Modo do desenvolvedor.</li><li>Clique em Carregar sem compactação e escolha a pasta.</li><li>Recarregue esta página.</li></ol></details></div>`;
  const say=t=>{const s=q(".brStatus");if(s)s.textContent=t};
  if(q("textarea"))q("textarea").oninput=e=>{edited[chosen]=e.target.value};
  box.querySelectorAll("[data-p]").forEach(b=>b.onclick=()=>{chosen=b.dataset.p;draw(`[data-p="${CSS.escape(chosen)}"]`)});
  const acts={
   close,
   copy(){say(copy(text(p))?"Prompt copiado.":"O navegador bloqueou a cópia. Selecione o texto e copie.")},
   fav(){const x=prefs();x.favorite[kind]=p.id;store(x);draw('[data-b=fav]');q(".brStatus").textContent=p.name+" é a preferida."},
   send(){
    const body=text(p),url=https(p.url);if(!url)return say("Endereço inválido. Ajuste em Configurar.");
    const ok=copy(body);
    const go=ready=>{
     const tab=window.open(url,"_blank");if(tab)tab.opener=null;
     if(!tab)return say("O navegador bloqueou a nova aba. Libere pop-ups para este site e tente de novo.");
     say(ready?"Aba aberta. Clique no ícone da extensão e confirme o preenchimento em até 90 segundos."+(ok?" O prompt também foi copiado.":""):ok?"Prompt copiado. Cole na plataforma para gerar.":"A aba abriu, mas a cópia foi bloqueada. Copie o texto acima.");
     onStatus(ready?"ready":ok?"copied":"opened",p.name);
    };
    extension({prompt:body.slice(0,LIMIT),url,scene:index},go,s=>{say(s==="filled"?"A extensão preencheu o prompt. Revise e confirme a geração na plataforma.":"A extensão não conseguiu preencher. Cole o prompt copiado.");onStatus(s,p.name)});
   },
   add(){form({name:"",url:"https://",kinds:[kind]},true)},
   edit(){form(p,false)}
  };
  box.querySelectorAll("[data-b]").forEach(b=>b.onclick=acts[b.dataset.b]);
  function form(x,fresh){
   const f=q(".brForm");f.hidden=false;
   f.innerHTML=`<form><label>Nome<input name="n" required maxlength="40" value="${esc(x.name)}"></label><label>Endereço HTTPS<input name="u" type="url" required maxlength="300" value="${esc(x.url)}"></label><label>Modelo (anotação)<input name="m" maxlength="60" value="${esc(x.model)}"></label><label>Instruções fixas no fim do prompt<textarea name="i" rows="2" maxlength="600">${esc(x.instructions)}</textarea></label><div class="brActions"><button class="go">Salvar</button>${fresh?"":`<button type="button" data-r>${x.custom?"Remover":"Ocultar"}</button>`}${prefs().hidden.length?'<button type="button" data-z>Mostrar ocultas</button>':""}</div></form>`;
   const el=f.firstChild;el.n.focus();
   el.onsubmit=e=>{e.preventDefault();const url=https(el.u.value);if(!el.n.value.trim()||!url)return say("Informe nome e um endereço HTTPS válido.");
    const s=prefs(),d={name:el.n.value.trim(),url,model:el.m.value.trim(),instructions:el.i.value.trim()};
    if(fresh){const id="p"+Date.now().toString(36);s.custom.push({id,kinds:[kind],...d});chosen=id}else s.edit[x.id]=d;
    store(s);draw(".go")};
   const r=f.querySelector("[data-r]"),z=f.querySelector("[data-z]");
   if(r)r.onclick=()=>{const s=prefs();if(x.custom)s.custom=s.custom.filter(c=>c.id!==x.id);else s.hidden.push(x.id);delete s.edit[x.id];for(const k in s.favorite)if(s.favorite[k]===x.id)delete s.favorite[k];store(s);chosen=favorite(kind);draw("[data-p]")};
   if(z)z.onclick=()=>{const s=prefs();s.hidden=[];store(s);draw("[data-p]")};
  }
  (q(focus||".go")||q("[data-b=close]")).focus();
 }
 box.onkeydown=e=>{
  if(e.key==="Escape"){e.stopPropagation();return close()}
  if(e.key!=="Tab")return;
  const f=[...box.querySelectorAll("button,a,input,textarea,summary")].filter(x=>!x.disabled&&x.getClientRects().length),a=f[0],z=f.at(-1);
  if(e.shiftKey&&document.activeElement===a){e.preventDefault();z.focus()}else if(!e.shiftKey&&document.activeElement===z){e.preventDefault();a.focus()}
 };
 box.onclick=e=>{if(e.target===box)close()};
 draw();return close;
}
window.Bridge={open,prompt,platforms,recommended:kind=>platforms(kind).find(x=>x.id===favorite(kind))?.name||"—"};
})();
