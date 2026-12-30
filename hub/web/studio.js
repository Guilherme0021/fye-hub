/* IVC DIGITAL AI Studio: storyboard, fila de cenas, importação e montagem. Só mostra pronto o que o servidor conferiu. */
window.Studio = function Studio(ui, {api, esc, avisa, confirma, command, team=[], motor="", ready=false, attachments=[], flow, exit}) {
  const root = document.createElement("div"), previous = document.activeElement;
  root.className = "ivcStudio";
  root.setAttribute("role","dialog");
  root.setAttribute("aria-label","AI Studio");
  ui.append(root);
  const q = s => root.querySelector(s), PART = 8*2**20;
  const kinds = {video:"vídeo", image:"imagem inicial", end:"imagem final", voice:"narração", sound:"efeitos"};
  const formats = {video:".mp4", image:".png,.jpg,.jpeg", end:".png,.jpg,.jpeg", voice:".wav,.mp3,.m4a", sound:".wav,.mp3,.m4a", ref:".png,.jpg,.jpeg"};
  const plain = t => (t||"").toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g,"");
  const text = command ?? ui.querySelector("#mission [name=command]")?.value ?? "";
  const onlyImage = /\b(imagem|imagens|fotos?|logo\w*|banner|ilustrac\w+|artes?|poster|thumbnail|cartaz)\b/.test(plain(text)) && !/\b(videos?|reels?|filme|animac\w+|novela|mininovela|motion)\b/.test(plain(text));
  const draft = {command:text, duration:30, clip:6, count:1, budget:0, source:"", style:"", plan:ready, origin:onlyImage?"image":"brief"};
  let catalog, p, index=1, step="video", dirty=false, closed=false, busy="", timer, queue=false, seen=0, playing=null;
  const path = () => "/studio/"+encodeURIComponent(p.id);
  const active = () => ["Renderizando","Planejando"].includes(p?.status);
  const done = () => p?.status==="Concluído";
  const scene = () => p.scenes[index-1];
  const main = () => p.kind;                                   // arquivo que a cena precisa ter
  const num = n => String(n).padStart(2,"0");
  const money = n => Number(n||0).toLocaleString("pt-BR",{maximumFractionDigits:2});
  const button = (id,label,disabled=false,cls="") => `<button type="button" data-do="${id}" ${disabled||busy?"disabled":""} class="${cls}">${label}</button>`;
  const local = url => typeof url==="string" && url.startsWith("/fyehub/api/studio/") ? esc(url) : "";
  const link = (url,label,cls="") => local(url) ? `<a class="stLink ${cls}" href="${local(url)}" download>${label}</a>` : "";
  const field = (label,key,value,type="text",attrs="") => `<label>${label}${type==="area" ? `<textarea rows="3" data-key="${key}" ${attrs}>${esc(value)}</textarea>` : `<input data-key="${key}" type="${type}" value="${esc(value)}" ${attrs}>`}</label>`;
  const open = c => !c.approved;
  const waits = (c,k) => k==="voice" ? !c.voice&&!!c.dialogue : !c[k];
  const pending = () => p.scenes.findIndex(c=>open(c)&&waits(c,step))+1 || (step===main() ? p.scenes.findIndex(open)+1 : 0);
  const over = () => p.budget>0 && p.spent>=p.budget;

  const styleOf = id => catalog?.styles?.find(x=>x.id===id);
  const styles = () => `<div><small id="stStyles">CATEGORIA</small><div class="stStyles" role="group" aria-labelledby="stStyles">${[{id:"",name:"Livre",hint:"Você define tudo na descrição"},...catalog.styles].map(x=>`<button type="button" data-do="style-${x.id}" aria-pressed="${draft.style===x.id}"><strong>${esc(x.name)}</strong><span>${esc(x.hint)}</span></button>`).join("")}</div></div>`;
  function home(){
    if (!catalog) return "<p>Consultando produções…</p>";
    const o=draft.origin, video=o==="brief"||o==="mission";
    return `<div class="stHome"><form class="stCard"><small>NOVA PRODUÇÃO</small><h2>O que você deseja criar hoje?</h2>
      <div class="stBar">${[["brief","Vídeo"],["image","Imagens"],["mission","Missão anterior"],["test","Teste técnico"]].map(([id,l])=>`<button type="button" aria-pressed="${o===id}" data-do="origin-${id}">${l}</button>`).join("")}</div>
      ${video?styles():""}
      ${o==="test"?"<p>Monta barras de teste com som e legenda para conferir o FFmpeg do servidor. Não usa IA nem gasta nada.</p>":
        (o==="mission"?`<label>Missão<select data-key="source" required><option value="">${catalog.plans.length?"Selecione uma missão":"Nenhuma missão concluída"}</option>${catalog.plans.map(m=>`<option value="${esc(m.id)}" ${m.id===draft.source?"selected":""}>${esc(m.title)}</option>`).join("")}</select></label>`:"")+
        field(o==="mission"?"Orientações adicionais (opcional)":"Descrição","command",draft.command,"area",'maxlength="6000" '+(o==="mission"?"":"required minlength=2 ")+(o==="brief"&&styleOf(draft.style)?`placeholder="Ex.: ${esc(styleOf(draft.style).example)}"`:""))}
      <div class="stGrid">${o==="image"?field("Quantidade","count",draft.count,"number","required min=1 max=20"):field("Duração (s)","duration",draft.duration,"number",`required min=1 max=${o==="test"?30:300}`)+field("Até por clipe (s)","clip",draft.clip,"number","required min=1 max=120")}
      ${o==="test"?"":field("Orçamento em créditos (0 = sem teto)","budget",draft.budget,"number","min=0 step=0.01")}</div>
      ${o==="brief"?(ready?`<label class="stCheck"><input type="checkbox" data-key="plan" ${draft.plan?"checked":""}> Os agentes escrevem o roteiro (usa sua assinatura conectada)</label>`:"<p>Nenhum motor disponível agora: o storyboard nasce em branco para você escrever.</p>"):""}
      <button class="go" type="submit" ${busy||(o==="mission"&&!catalog.plans.length)?"disabled":""}>${busy||(o==="test"?"Criar teste técnico":"Iniciar produção")}</button></form>
      <div class="stCard"><small>PRODUÇÕES · ${catalog.items.length}</small>${catalog.items.map((x,i)=>`<div class="stItem">${button("open-"+i,`<strong>${esc(x.title)}</strong><span>${x.technical?"Teste · ":""}${esc(x.status)}${x.kind==="image"?"":` · ${esc(x.duration)} s`}</span>`)}${button("del-"+i,"Excluir")}</div>`).join("")||"<p>Nenhuma produção ainda.</p>"}
      <p class="stTools">${[["ffmpeg","FFmpeg"],["ffprobe","FFprobe"]].map(([k,n])=>`<span class="${catalog.tools[k]?"on":"off"}">${n} ${catalog.tools[k]?"disponível":"ausente"}</span>`).join("")}<span class="${catalog.tools.burn?"on":"off"}">${catalog.tools.burn?"Legenda no vídeo":"Legenda só em SRT"}</span></p></div></div>`;
  }

  function hero(){
    const n=p.scenes.length, have=p.scenes.filter(c=>c[main()]).length, approved=p.scenes.filter(c=>c.approved).length, img=p.kind==="image";
    if (done()) return `<section class="stHero"><small>${p.technical?"TESTE TÉCNICO · MATERIAL SINTÉTICO":"ENTREGA CONFERIDA"}</small><h2>${esc(p.title)}</h2>
      ${img?`<div class="stGallery">${p.scenes.map(c=>`<img src="${local(c.image)}" alt="${esc(c.title)}">`).join("")}</div>`:`<video class="stFinal" src="${local(p.final)}" controls playsinline preload="metadata"></video>`}
      <div class="stBar stCenter">${img?"":link(p.final,"Baixar MP4","go")}${link("/fyehub/api"+path()+"/package","Baixar projeto")}</div></section>`;
    if (p.status==="Planejando"){
      const last={}; (p.agents||[]).forEach(a=>last[a.i]=a);
      return `<section class="stHero"><small>PLANEJANDO</small><h2>Os agentes estão escrevendo o roteiro</h2><ul class="stAgents">${Object.values(last).map(a=>`<li class="${esc(a.state)}">${esc(a.name)} <em>${{working:"trabalhando",success:"entregou os arquivos",error:"falhou"}[a.state]||""}</em></li>`).join("")||"<li>Na fila do motor</li>"}</ul><div class="stBar stCenter">${button("map","Ver no mapa")}${button("cancel","Cancelar")}</div></section>`;
    }
    if (p.status==="Renderizando") return `<section class="stHero"><small>${p.paused?"MONTAGEM EM PAUSA":"MONTANDO O VÍDEO"}</small><h2>${p.progress} de ${n} clipes prontos</h2><progress value="${p.progress}" max="${n}"></progress><div class="stBar stCenter">${button(p.paused?"resume":"pause",p.paused?"Continuar produção":"Pausar",false,p.paused?"go":"")}${button("cancel","Cancelar")}</div></section>`;
    const facts=[[img?"Imagens":"Cenas",n],...(img?[]:[["Duração",p.duration+" s"]]),["Personagens",p.characters.length||"—"],["Formato","9:16"+(img?"":" · 1080×1920")],["Plataforma",window.Bridge?.recommended(main())||"—"],["Prontas",`${approved}/${n}`],["Gasto informado",money(p.spent)+(p.budget?" de "+money(p.budget):"")]];
    const all=approved===n, ready=p.status.startsWith("Preparação");
    return `<section class="stHero"><small>${esc(p.status)}</small><h2>${p.technical?"Teste técnico pronto para montar":!ready&&p.status!=="Falhou"?"Falta descrever as cenas":all?"Todas as cenas aprovadas":ready?"SEU CONTEÚDO ESTÁ PRONTO PARA PRODUÇÃO":"A produção precisa de atenção"}</h2><p class="stName">${esc(p.title)}</p>
      <dl>${facts.map(([k,v])=>`<div><dt>${k}</dt><dd>${esc(v)}</dd></div>`).join("")}</dl><progress value="${approved}" max="${n}"></progress>
      <div class="stBar stCenter">${all?button("render",img?"Concluir entrega":"Montar vídeo final",dirty,"go stBig"):button("queue-"+main(),queue?"Pausar fila":have?"Continuar de onde parou":img?"Criar imagens agora":"Criar vídeo agora",dirty||!ready,"go stBig")}
</div>${p.technical?"":`<div class="stBar stCenter">${button("platform","Escolher plataforma",dirty||!ready)}${button("board","Visualizar storyboard")}${button("content","Editar conteúdo")}</div>
      <div class="stBar stCenter">${img?"":button("queue-image","Criar imagens",dirty||!ready)+button("queue-voice","Gerar narração",dirty||!ready||!p.scenes.some(c=>c.dialogue))+button("queue-sound","Gerar efeitos sonoros",dirty||!ready)}${button("edit","Editar prompts")}${button("prompts","Baixar todos os prompts",dirty)}${button("many","Importar arquivos",dirty)}${have&&!img?button("play","Pré-visualizar"):""}</div>`}
      ${over()?'<p class="stWarn">O gasto informado chegou ao orçamento. Aumente o teto para enviar novas cenas.</p>':""}</section>`;
  }

  function storyboard(){
    const s=scene(), count=p.scenes.length, img=p.kind==="image", locked=active(), fixed=locked||s.approved, block=fixed||dirty;
    const media = (k,tag) => local(s[k]) ? `<${tag} src="${local(s[k])}" ${tag==="img"?'alt="Imagem da cena"':'controls playsinline preload="metadata"'}></${tag}>`:"";
    const chars=(s.dialogue||"").length, fast=!img&&chars/s.duration>19, short=s.info?.seconds&&s.info.seconds-(s.trim||0)<s.duration-.3;
    const uses=img?["image"]:["video","image","end","voice","sound"];
    return `${hero()}${p.error?`<p class="stWarn" role="alert">${esc(p.error)}</p>`:""}
      ${p.technical?"":`<div class="stBar">${button("save",dirty?"Salvar alterações":"Salvo",!dirty||locked,dirty?"go":"")}${ready&&!img&&!p.scenes.some(c=>c.approved||c.video||c.image||c.voice||c.sound)?button("plan","Planejar com os agentes",dirty||locked):""}${img?"":`<label class="stStyle">Categoria <select data-top="style" ${locked?"disabled":""}><option value="">Livre</option>${(catalog?.styles||[]).map(x=>`<option value="${x.id}" ${x.id===p.style?"selected":""}>${esc(x.name)}</option>`).join("")}</select></label>`}${button("prepare","Preparar todas as cenas",dirty||locked)}${link("/fyehub/api"+path()+"/package","Baixar pacote completo")}${img?"":`<label class="stCheck"><input type="checkbox" data-top="subtitles" ${p.subtitles?"checked":""} ${locked?"disabled":""}> Legenda no vídeo</label>`}</div>`}
      <div class="stBoard"><nav aria-label="Cenas">${p.scenes.map((c,i)=>`<button type="button" data-do="scene-${i+1}" aria-current="${i+1===index}">${local(c.frame||c.image)?`<img src="${local(c.frame||c.image)}" loading="lazy" alt="">`:`<i>${num(i+1)}</i>`}<span><strong>${num(i+1)}${img?"":` · ${esc(c.duration)} s`}</strong>${esc(c.title||c.character||"Cena")}<em class="${c.approved?"ok":""}">${c.approved?"✓ ":""}${esc(c.status)}</em></span></button>`).join("")}</nav>
      <div class="stEditor"><div class="stBar"><h2>${img?"Imagem":"Cena"} ${num(index)}${s.title?" · "+esc(s.title):""}</h2>${button("prev","Anterior",index===1)}${button("next","Próxima",index===count)}${p.technical?"":s.approved?button("reopen",img?"Refazer imagem":"Regenerar cena",locked||dirty):button("approve","Aprovar",block||!s[main()],"go")}</div>
      <div class="stColumns"><div><div class="stScreen">${media("video","video")||media("image","img")||`<p>${esc(s.visual||"Sem mídia")}</p>`}</div>
      ${short?`<p class="stWarn">O vídeo tem ${money(s.info.seconds)} s; a cena pede ${s.duration} s.</p>`:""}
      <p class="stFeedback" role="status">${s.platform?"Enviado para "+esc(s.platform):""}${s.attempts?` · ${s.attempts} ${s.attempts>1?"tentativas":"tentativa"}`:""}</p>
      ${p.technical?"":`${img?"":button("send-flow","Enviar para o Google Flow",block||over(),"stWide")}${button("copy","Copiar prompt",dirty,"stWide")}${uses.map(k=>`<div class="stAsset"><b>${kinds[k][0].toUpperCase()+kinds[k].slice(1)}</b>${k==="end"?"":button("send-"+k,k==="voice"&&!s.dialogue?"Sem fala":"Gerar",block||over()||(k==="voice"&&!s.dialogue))}${button("file-"+k,s[k]?"Trocar":"Importar",block)}${link(s[k],"Baixar")}${k==="voice"||k==="sound"?media(k,"audio"):""}</div>`).join("")}${img?"":`<label class="stCheck"><input type="checkbox" data-key="mute" ${s.mute?"checked":""} ${fixed?"disabled":""}> Cena sem som</label>`}`}</div>
      <fieldset ${fixed||p.technical?"disabled":""}><div class="stGrid">${field("Título","title",s.title)}${img?"":field("Personagens","character",s.character)+field("Segundos","duration",s.duration,"number","required min=1 max=120")}${field("Créditos gastos","cost",s.cost,"number","min=0 step=0.01")}</div>
      ${field("Descrição visual","visual",s.visual,"area")}${img?"":field("Diálogo (uma fala por linha)","dialogue",s.dialogue,"area")+(fast?'<p class="stWarn">Fala longa para o tempo desta cena.</p>':"")+field("Cenário","setting",s.setting)+field("Câmera e movimento","motion",s.motion)}${field("Prompt em inglês (opcional)","prompt",s.prompt,"area")}
      ${img?"":`<div class="stGrid"><label>Transição<select data-key="transition"><option value="cut">Corte seco</option><option value="fade" ${s.transition==="fade"?"selected":""}>Escurecer</option></select></label>${field("Cortar no início (s)","trim",s.trim||0,"number","min=0 max=60 step=0.1")}${[["original_volume","Volume do vídeo"],["voice_volume","Volume da narração"],["effects_volume","Volume dos efeitos"]].map(([k,l])=>field(l+" (%)",k,s[k]==null||s[k]===""?"":Math.round(s[k]*100),"number",'min=0 max=200 step=5 placeholder="auto"')).join("")}</div>`}</fieldset></div></div></div>
      ${p.technical?"":`<details class="stCard" ${p.characters.length?"":""}><summary>Personagens · ${p.characters.length}</summary><fieldset ${locked?"disabled":""}>${p.characters.map((c,i)=>`<div class="stPerson">${local(c.image)?`<img src="${local(c.image)}" alt="">`:"<i>?</i>"}<div class="stGrid">${field("Nome",i+".name",c.name)}${field("Voz",i+".voice",c.voice)}${field("Aparência fixa",i+".description",c.description,"area")}</div>${button("ref-"+(i+1),c.image?"Trocar foto":"Importar referência",dirty||locked)}</div>`).join("")}${button("add","+ Personagem",locked||p.characters.length>19)}</fieldset></details>`}
      ${p.plan||p.command?`<details class="stCard"><summary>Roteiro e briefing</summary><div class="stDoc">${(window.markdownSafe||esc)(p.plan||p.command)}</div></details>`:""}
      <details class="stCard"><summary>Histórico</summary>${(p.history||[]).map(h=>`<p>${esc(h)}</p>`).join("")}</details>`;
  }

  function draw(){
    if (closed) return;
    const at=root.querySelector(".stBody")?.scrollTop||0, nav=q("nav")?.scrollLeft||0, focus=document.activeElement?.dataset?.do;
    root.innerHTML=`<header class="stTop"><div><strong class="green">IVC DIGITAL</strong> <small>AI STUDIO</small></div>${p?button("back","‹ Produções"):""}<span class="stBusy" role="status">${esc(busy)}</span><button type="button" data-do="close" aria-label="Fechar AI Studio">✕</button></header><div class="stBody">${p?storyboard():home()}</div>`;
    q(".stBody").scrollTop=at; if(q("nav"))q("nav").scrollLeft=nav;
    if (focus) root.querySelector(`[data-do="${CSS.escape(focus)}"]`)?.focus({preventScroll:true});
  }
  const fail = e => { busy=""; avisa(e.message); draw(); };
  function adopt(next){
    const was=p?.status; p=next; p.look=catalog?.styles?.find(x=>x.id===p.style); index=Math.min(index,p.scenes.length); dirty=false;
    if (p.status==="Planejando"||was==="Planejando") agents(was==="Planejando"&&p.status!=="Planejando"&&p.status!=="Falhou");
    clearTimeout(timer); if (active()&&!closed) timer=setTimeout(poll,2500);
  }
  /* mostra no mapa as transferências que o servidor registrou */
  function agents(finished){
    const list=p.agents||[]; if(!flow||(!finished&&list.length===seen))return; seen=list.length;
    const ids=[...new Set(list.map(a=>a.i))], events=list.map(a=>a.state==="working"?{from:a.i?a.i-1:-1,to:a.i,text:a.name+" • em execução",kind:"DOC"}:{to:a.i,state:a.state,text:a.name+(a.state==="success"?" • arquivos entregues":" • falhou")});
    if(finished&&ids.length)events.push({from:Math.max(...ids),to:-1,kind:"ZIP",text:"Storyboard entregue",content:(p.scenes||[]).map((c,i)=>`**Cena ${i+1}** ${c.visual}`).join("\n\n")});
    flow(events,ids);
  }
  async function poll(){
    if (closed||!p) return;
    const id=p.id;
    try { const next=await api("/studio/"+id); if(closed||p?.id!==id)return; const was=p.status; adopt(next); if(was!==p.status&&p.status==="Concluído")avisa("Vídeo final conferido e pronto."); draw(); }
    catch(e){ if(!closed)timer=setTimeout(poll,8000); }
  }
  async function act(action,extra={}){
    try { const r=await api(path(),{action,version:p.version,index,...extra}); if(closed)return; adopt(r); draw(); return true; } catch(e){ fail(e); return false; }
  }
  const save = () => act("save",{title:p.title,scenes:p.scenes.map(({title,character,dialogue,setting,visual,motion,prompt,duration,mute,cost,trim,transition,original_volume,voice_volume,effects_volume})=>({trim:Number(trim)||0,transition,original_volume,voice_volume,effects_volume,title,character,dialogue,setting,visual,motion,prompt,duration:Number(duration),mute,cost:Number(cost)||0})),characters:p.characters.map(({name,description,voice})=>({name,description,voice})),subtitles:p.subtitles,style:p.style||""});
  async function load(){ try{ catalog=await api("/studio"); draw(); }catch(e){ fail(e); } }

  async function upload(file,kind,at){
    const key=[...crypto.getRandomValues(new Uint8Array(8))].map(b=>b.toString(16).padStart(2,"0")).join(""), parts=Math.max(1,Math.ceil(file.size/PART)); let r;
    for (let i=0;i<parts;i++){
      busy=`Enviando ${file.name} · ${Math.round(i/parts*100)}%`; const b=q(".stBusy"); if(b)b.textContent=busy;
      const d=new FormData(); d.append("arquivo",file.slice(i*PART,(i+1)*PART),"parte");
      r=await api(`${path()}/import/${at}/${kind}?key=${key}&part=${i}&parts=${parts}`,d); if(closed)return;
    }
    adopt(r);
  }
  function choose(accept,multiple,fn){
    const el=document.createElement("input"); el.type="file"; el.accept=accept; el.multiple=multiple;
    el.onchange=async()=>{ if(!el.files.length)return; try{ busy="Enviando…"; draw(); await fn([...el.files]); busy=""; draw(); }catch(e){ fail(e); } }; el.click();
  }
  /* cena_007.mp4 vai para a cena 7; sem número, entra na próxima cena vazia, em ordem de nome */
  async function many(files){
    const k=main(), late=[], used=new Set(); let n=0;
    for (const f of files.sort((a,b)=>a.name.localeCompare(b.name,"pt",{numeric:true}))){
      const m=/(?:cena|scene|imagem)[\s_-]*0*(\d{1,2})(?!\d)/i.exec(f.name), at=m&&+m[1];
      if(at&&p.scenes[at-1]&&open(p.scenes[at-1])&&!used.has(at)){ used.add(at); await upload(f,k,at); n++; } else late.push(f);
    }
    for (const f of late){ const at=p.scenes.findIndex((c,i)=>open(c)&&!c[k]&&!used.has(i+1))+1; if(!at)break; used.add(at); await upload(f,k,at); n++; }
    avisa(`${n} de ${files.length} arquivos importados. Confira e aprove cada cena.`);
  }
  async function send(kind){
    const c=scene();   // reenviar pode gastar a franquia da plataforma de novo
    if((c.sent>0&&(kind==="flow"||kind===main()))&&!await confirma("Enviar esta cena de novo?",`O prompt da cena ${index} já foi levado para ${c.platform||"uma plataforma"}. Gerar outra vez pode gastar créditos em dobro.`,"Enviar de novo"))return;
    window.Bridge.open({scene:scene(),index,kind,production:p,onStatus:async(status,platform)=>{
      if(["ready","copied","opened"].includes(status)&&(kind==="flow"||kind===main())&&!closed&&!dirty&&!active())await act("sent",{platform});
    }});
  }
  function prompts(){
    const ks=p.kind==="image"?["image"]:["video","image","voice","sound"], out=[p.title,""];
    p.scenes.forEach((c,i)=>ks.forEach(k=>{const t=window.Bridge.prompt(c,i+1,k,p);if(t)out.push(`=== ${p.kind==="image"?"IMAGEM":"CENA"} ${num(i+1)} · ${kinds[k].toUpperCase()} ===`,t,"")}));
    const a=document.createElement("a"); a.href=URL.createObjectURL(new Blob([out.join("\n")],{type:"text/plain;charset=utf-8"})); a.download="prompts.txt"; a.click(); setTimeout(()=>URL.revokeObjectURL(a.href),5000);
  }
  function play(){   // prévia: toca os clipes importados em sequência, sem montar
    const list=p.scenes.map((c,i)=>[i+1,local(c.video)?c.video:""]).filter(x=>x[1]); if(!list.length)return;
    playing=document.createElement("div"); playing.className="stPlayer"; playing.innerHTML='<div><p></p><video controls playsinline autoplay></video><button type="button">Fechar</button></div>'; root.append(playing);
    const v=playing.querySelector("video"), t=playing.querySelector("p"); let i=-1;
    const next=()=>{ if(++i>=list.length)return; t.textContent=`Prévia sem montagem · cena ${list[i][0]} · ${list.length} de ${p.scenes.length} com vídeo`; v.src=list[i][1]; v.play().catch(()=>{}); };
    v.onended=next; next(); const b=playing.querySelector("button"); b.onclick=()=>{ playing.remove(); playing=null; }; b.focus();
  }
  function advance(){ const n=pending(); if(!n){ queue=false; draw(); return avisa(step===main()?"Todas as cenas foram aprovadas.":"Nenhuma cena aberta precisa disso agora."); } index=n; draw(); if(waits(scene(),step))send(step); else avisa("Confira e aprove esta cena para continuar."); }
  const leave = async () => !dirty || await confirma("Sair sem salvar?","As alterações desta produção serão perdidas.","Sair",true);

  const acts={
    async close(){ if(await leave())(exit||cleanup)(); },
    async back(){ if(!await leave())return; clearTimeout(timer); p=null; dirty=false; queue=false; seen=0; draw(); load(); },
    map(){ root.classList.add("mini"); root.innerHTML=button("full","Voltar ao AI Studio",false,"go"); },
    full(){ root.classList.remove("mini"); draw(); },
    save, cancel:()=>act("cancel"), pause:()=>act("pause"), resume:()=>act("resume"), render:()=>act("render"), play, prompts,
    async approve(){ if(await act("approve")&&queue)advance(); },
    reopen:()=>act("reopen"),
    plan:()=>act("plan",{motor,team,attachments}),
    platform(){ index=pending()||index; draw(); send(main()); },
    content(){ q(".stEditor").scrollIntoView({behavior:"smooth"}); q("[data-key=visual]")?.focus({preventScroll:true}); },
    edit(){ q("[data-key=prompt]").scrollIntoView({behavior:"smooth",block:"center"}); q("[data-key=prompt]").focus({preventScroll:true}); },
    async copy(){ const t=window.Bridge.prompt(scene(),index,main(),p); try{ await navigator.clipboard.writeText(t); avisa("Prompt copiado."); }catch{ avisa("O navegador bloqueou a cópia."); } },
    prepare(){   // confere o que impediria cada cena de ser gerada; nada é enviado
      const bad=[]; p.scenes.forEach((c,i)=>{const w=[]; if(!c.visual)w.push("sem descrição"); if(p.kind!=="image"){ if((c.dialogue||"").length/c.duration>19)w.push("fala longa"); if(c.duration>8)w.push("mais de 8 s para o Flow"); const no=(c.character||"").split(",").map(x=>x.trim()).filter(x=>x&&!p.characters.some(k=>k.name.toLowerCase()===x.toLowerCase()&&k.description)); if(no.length)w.push("sem aparência definida: "+no.join(", ")); } if(w.length)bad.push([i+1,w.join("; ")]);});
      const box=document.createElement("div"); box.className="stPlayer"; box.innerHTML=`<div class="stCard"><h2>${bad.length?`${p.scenes.length-bad.length} de ${p.scenes.length} cenas sem pendência`:"Todas as cenas estão preparadas"}</h2>${bad.map(([n,w])=>`<p><b>Cena ${num(n)}</b> ${esc(w)}</p>`).join("")}<button type="button">Fechar</button></div>`; root.append(box); playing=box; const b=box.querySelector("button"); b.onclick=()=>{box.remove();playing=null}; b.focus();
    },
    board(){ q(".stBoard").scrollIntoView({behavior:"smooth"}); },
    many:()=>choose(formats[main()],true,many),
    prev(){ index--; draw(); }, next(){ index++; draw(); },
    add(){ p.characters.push({name:"",description:"",voice:""}); dirty=true; draw(); }
  };
  root.onclick = async e => {
    const b=e.target.closest("[data-do]"); if(!b||b.disabled)return;
    const [id,arg]=b.dataset.do.split("-");
    if(id==="origin"){ if(arg!==draft.origin){ const x=arg==="brief"&&styleOf(draft.style); [draft.duration,draft.clip]=x?[x.duration,x.clip]:{mission:[180,6],test:[6,3]}[arg]||[30,6]; } draft.origin=arg; return draw(); }
    if(id==="style"){ draft.style=arg; const x=styleOf(arg); if(draft.origin==="brief")[draft.duration,draft.clip]=x?[x.duration,x.clip]:[30,6]; draw(); return q(`[data-do="style-${arg}"]`)?.focus({preventScroll:true}); }
    if(id==="scene"){ index=+arg; return draw(); }
    if(id==="queue"){ if(queue&&arg===step){queue=false;return draw()} queue=true; step=arg; return advance(); }
    if(id==="send")return send(arg);
    if(id==="file"){ const at=index; return choose(formats[arg],false,([f])=>upload(f,arg,at)); }
    if(id==="ref")return choose(formats.ref,false,([f])=>upload(f,"ref",+arg));
    if(id==="open"){ try{ index=1; adopt(await api("/studio/"+catalog.items[arg].id)); draw(); }catch(x){ fail(x); } return; }
    if(id==="del"){ const x=catalog.items[arg]; if(!await confirma("Excluir produção?",`“${x.title}” e todos os arquivos importados nela serão apagados.`,"Excluir",true))return; try{ const cur=await api("/studio/"+x.id); await api("/studio/"+x.id,{action:"delete",version:cur.version}); load(); }catch(y){ fail(y); } return; }
    acts[b.dataset.do]?.();
  };
  root.oninput = e => {
    const el=e.target, key=el.dataset.key, value=el.type==="checkbox"?el.checked:el.value;
    if(el.dataset.top){ p[el.dataset.top]=value; }
    else if(!key)return;
    else if(!p){ draft[key]=value; return; }
    else if(/^\d+\./.test(key)){ const [i,k]=key.split("."); p.characters[i][k]=value; }
    else scene()[key]=/_volume$/.test(key)?(value===""?null:Number(value)/100):value;
    if(!dirty){ dirty=true; const b=q("[data-do=save]"); if(b){b.disabled=false;b.className="go";b.textContent="Salvar alterações"} root.querySelectorAll('[data-do^="send-"],[data-do^="file-"],[data-do^="ref-"],[data-do=approve],[data-do=reopen],[data-do^="queue-"],[data-do=platform],[data-do=prepare],[data-do=copy],[data-do=render],[data-do=many],[data-do=plan],[data-do=prompts]').forEach(b=>b.disabled=true); }
  };
  root.onsubmit = async e => {
    e.preventDefault(); if(busy)return; const o=draft.origin, planned=o==="brief"&&ready&&draft.plan;
    busy="Criando…"; draw();
    try{
      const r=await api("/studio",{command:o==="test"?"":draft.command,team,motor,attachments,duration:Number(draft.duration),clip:Number(draft.clip),count:Number(draft.count),budget:Number(draft.budget)||0,source:o==="mission"?draft.source:null,technical:o==="test",style:o==="brief"||o==="mission"?draft.style:"",kind:o==="image"?"image":"video"});
      if(closed)return; busy=""; index=1; adopt(r); draw(); if(planned)await acts.plan();
    }catch(x){ fail(x); }
  };
  root.onkeydown = e => { if(e.key==="Escape"){ e.stopPropagation(); if(playing){playing.remove();playing=null}else acts.close(); } };
  function cleanup(){ if(closed)return; closed=true; clearTimeout(timer); document.querySelector(".ivcBridge")?.remove(); root.remove(); previous?.focus?.(); }
  draw(); load(); q("[data-do=close]").focus();
  return cleanup;
};
