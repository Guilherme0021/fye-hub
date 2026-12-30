(() => {
"use strict";
const titles=["Diretor Geral","Espião","Estrategista","Copywriter","Motion Designer","Editor de vídeos","Designer","Social Media","Web Developer","Gestor de tráfego","Comercial","Engenheiro TI","Supervisor","Roteirista","Gerador de vídeos","Diretor de voz"];
const jobs=["Planeje, distribua e consolide a missão","Analise referências fornecidas e concorrentes, cite evidências","Defina público, funil e calendário","Escreva roteiros, anúncios e chamadas","Crie storyboard e transições","Planeje montagem, cortes e legendas","Defina composição e identidade visual","Planeje publicações e canais","Proponha interfaces e código responsivo","Planeje segmentação e métricas sem gastos","Prepare abordagem, proposta e respostas","Revise integrações, infraestrutura e testes","Revise requisitos, registre problemas e consolide a entrega","Escreva o roteiro com falas curtas e divida em cenas com tempo","Prepare os prompts de cada cena, câmera e continuidade","Defina vozes, sotaques, emoção e efeitos sonoros"];
const faces=i=>[3,4,7][i-13]??i, BASE=13;
const labels={idle:"Disponível",receiving:"Recebendo",thinking:"Planejando",working:"Em execução",sending:"Enviando",success:"Etapa encerrada",error:"Falha",waiting:"Aguardando",sleeping:"Inativo",reviewing:"Revisando"};
const types=["DOC","PDF","PLN","TXT","FX","MP4","IMG","CAL","</>","KPI","CRM","API","REV","ZIP"];
const clamp=(n,a,b)=>Math.min(b,Math.max(a,n)), core=-1;
function demo(){
 const events=[];
 function send(at,from,to,text,state="working",kind=types[to]||"ZIP"){
   events.push({at,from,to,text,state,kind});
 }
 send(0,core,0,"Envio Certo • Lançamento no WhatsApp e Telegram","thinking","DOC");
 send(6,0,1,"Investigar campanhas de lançamento");
 send(12,1,2,"Relatório de referências • canais e público");
 send(19,2,3,"Plano • apresentar benefícios e convidar para a lista");
 [4,5,6,7,8].forEach((i,k)=>send(29+k*.12,3,i,["Storyboard em três cenas","Roteiro para cortes","Briefing visual","Calendário de mensagens","Conteúdo da landing page"][k]));
 send(37,7,9,"Segmentação • sem veiculação");
 send(37,3,10,"Respostas e proposta");
 send(38,8,11,"Revisar integração da página");
 for(const i of [4,5,6,9,10,11])send(46,i,12,"Revisão • "+titles[i],"reviewing",types[i]);
 send(53,12,6,"Revisão rejeitada • elevar contraste do botão","error","REV");
 events.push({at:56,to:6,state:"working",text:"Ajustando contraste"});
 send(61,6,12,"Arte corrigida para aprovação","reviewing","IMG");
 send(68,12,0,"Aprovado • consolidar campanha","working","ZIP");
 send(74,0,core,"Entrega final • campanha de lançamento","success","ZIP");
 return events;
}
function scene(canvas,s,open,save){
 const c=canvas.getContext("2d"), pointers=new Map(), reduced=matchMedia("(prefers-reduced-motion: reduce)");
 let portrait=false,positions,drag,pinch,scale=1,x=0,y=0,hold=0,prev=0,frame,packets=[],fit=1,h=0,w=0;
 function reset(){
   positions=[[0,-262],[-218,-245],[218,-245],[-422,-95],[-227,-74],[230,-74],[422,-95],[-422,98],[-223,115],[223,115],[422,98],[-105,265],[105,265]];
   if(portrait)positions=[[0,-380],[-185,-320],[185,-320],[0,-195],[-185,-110],[185,-110],[-185,70],[0,165],[185,70],[-185,250],[185,250],[-95,408],[95,408]];
   s.people.slice(13).forEach((_,i)=>positions.push([(i%5-2)*200,560+180*Math.floor(i/5)]));
   if(s.active){
     positions=[];
     const n=s.active.length;
     s.active.forEach((id,k)=>{
       const angle=2*Math.PI*k/n-(n===2&&!portrait?0:Math.PI/2);
       if(n===1){positions[id]=[0,-235];return}
       positions[id]=[(portrait?190:395)*Math.cos(angle),(portrait?394:250)*Math.sin(angle)];
     });
   }
   positions[-1]=[0,0];
 }
 reset();
 function restore(){reset();s.people.forEach((p,i)=>{if(positions[i]&&p.xy)positions[i]=p.xy});home()}
 function home(){x=y=0;scale=1;s.cam.value="Visão geral";hold=0}
 restore();
 function zoom(f,a=w/2,b=h/2){
   const z=clamp(scale*f,.45,9);
   x+=(a-w/2)/fit*(1/scale-1/z);y+=(b-h/2)/fit*(1/scale-1/z);scale=z;hold=performance.now()+6000;
 }
 const world=([a,b])=>[x+(a-w/2)/(fit*scale),y+(b-h/2)/(fit*scale)];
 const point=e=>[e.offsetX,e.offsetY],dist=()=>{const [a,b]=pointers.values();return Math.hypot(a[0]-b[0],a[1]-b[1])};
 canvas.onwheel=e=>{e.preventDefault();zoom(Math.exp(-e.deltaY*.0015),...point(e))};
 canvas.onpointerdown=e=>{
   canvas.setPointerCapture(e.pointerId);pointers.set(e.pointerId,point(e));hold=performance.now()+6000;
   if(pointers.size>1){drag=null;pinch=dist();return}
   const [a,b]=world(point(e)),packet=packets.find(p=>Math.hypot(p.a-a,p.b-b)<32);
   drag={p:point(e),i:positions.findIndex(pos=>pos&&Math.abs(pos[0]-a)<73&&Math.abs(pos[1]-b)<70),packet};
 };
 canvas.onpointermove=e=>{
   if(!pointers.has(e.pointerId))return;
   pointers.set(e.pointerId,point(e));
   if(pointers.size>1){const d=dist();if(pinch)zoom(d/pinch);pinch=d;return}
   if(!drag)return;
   const [a,b]=point(e),[u,v]=drag.p;
   if(!drag.moved&&Math.hypot(a-u,b-v)<5)return;
   drag.moved=true;drag.p=[a,b];
   if(drag.i>=0)positions[drag.i]=world([a,b]);
   else{x-=(a-u)/(fit*scale);y-=(b-v)/(fit*scale)}
 };
 canvas.onpointercancel=e=>{pointers.delete(e.pointerId);drag=null};
 canvas.onpointerup=e=>{
   pointers.delete(e.pointerId);
   if(!drag)return;
   if(!drag.moved&&drag.packet)open(-1,drag.packet.e);
   else if(drag.i>=0){
     if(drag.moved){s.people[drag.i].xy=positions[drag.i];save()}
     else open(drag.i);
   }
   drag=null;
 };
 function curve(i,j,t){
   const [a,b]=positions[i],[u,v]=positions[j],k=t*(1-t)*.44;
   return [a+(u-a)*t+(b-v)*k,b+(v-b)*t+(u-a)*k];
 }
 function path(i,j,color,width){
   c.beginPath();for(let k=0;k<=24;k++)c.lineTo(...curve(i,j,k/24));
   c.strokeStyle=color;c.lineWidth=width;c.stroke();
 }
 function draw(ms){
   frame=requestAnimationFrame(draw);
   if(document.hidden){prev=0;return}
   if(ms-prev<(reduced.matches?100:15))return;
   s.tick(prev?Math.min(.25,(ms-prev)/1000):0);prev=ms;
   w=canvas.clientWidth;h=canvas.clientHeight;if(!w||!h)return;
   const d=Math.min(devicePixelRatio,2);
   if(canvas.width!==Math.round(w*d)||canvas.height!==Math.round(h*d)){canvas.width=Math.round(w*d);canvas.height=Math.round(h*d)}
   c.setTransform(d,0,0,d,0,0);c.clearRect(0,0,w,h);
   if(portrait!==(h>w*1.2)){portrait=!portrait;const m=s.cam.selectedIndex;restore();s.cam.selectedIndex=m}
   fit=portrait?Math.min(w/570,h/1000):Math.min(w/1040,h/720);
   if(s.active){
     const n=s.active.length;
     if(!n)fit=Math.min(w,h)/315;
     else if(n===1)fit=Math.min(w/300,h/690);
     else if(n===2)fit=portrait?Math.min(w/300,h/980):Math.min(w/1000,h/260);
   }
   const now=s.time,t=reduced.matches?0:s.clock,seen=s.events.filter(e=>e.at<=now),last=seen.at(-1);
   packets=[];const state=s.people.map(p=>p.off?"sleeping":"idle"),dirs=[];
   for(const e of seen){
     const age=now-e.at;
     if(e.from!=null&&positions[e.from]&&positions[e.to]){
       if(e.from>=0)state[e.from]=age<.65?"sending":"success";
       const dir=positions[e.to][0]>=positions[e.from][0]?1:-1;
       dirs[e.from]=dir;dirs[e.to]=-dir;
       if(age<2.3){
         const f=clamp(age/2,0,1),[a,b]=curve(e.from,e.to,reduced.matches?.5:f);
         packets.push({a,b,e,f});
         if(e.to>=0)state[e.to]="receiving";
         continue;
       }
     }
     if(e.to>=0)state[e.to]=e.state;
   }
   s.states=state;
   const mode=s.cam.selectedIndex;
   if(!reduced.matches&&mode>0&&ms>hold&&!pointers.size){
     const target=mode===2?positions[s.focus]:packets.length>1?null:packets.length?[packets[0].a,packets[0].b]:positions[last?.to];
     const z=!target||last?.to===core&&!packets.length?1:Math.min(4,Math.max(1.45,Math.min(w,h)/fit/330));
     if(!target&&packets.length>1){x=0;y=0;scale=1}
     x+=((target?.[0]||0)-x)*.065;y+=((target?.[1]||0)-y)*.065;scale+=(z-scale)*.055;
   }
   c.save();c.translate(w/2,h/2);c.scale(fit*scale,fit*scale);c.translate(-x,-y);
   c.textAlign="center";c.font="bold 16px system-ui";
   c.fillStyle="#00ff8844";
   for(let i=0;i<(w<500?24:88);i++)c.fillRect(Math.sin(77*i)*520,((i*57+t*7)%720)-360,2,2);
   c.setLineDash([4,7]);
   for(const [i,j] of s.active?s.active.map(i=>[core,i]):[[-1,0],[0,1],[0,2],[1,3],[2,5],[3,4],[3,7],[4,8],[5,6],[6,10],[8,11],[10,9],[9,12],[11,12],[7,8],[12,-1]])path(i,j,"#00c96b65",1.6);
   c.setLineDash([]);
   for(const p of packets)path(p.e.from,p.e.to,"#00ffaa",2);
   c.save();AgencyArt.globe(c,t,packets.length>0||state.includes("working"));c.restore();
   c.fillStyle="#00ff88";c.fillText("I V C   D I G I T A L",0,84);
   positions.forEach(([a,b],i)=>{
     c.save();c.translate(a,b);const st=state[i];
     AgencyArt.robot(c,s.people[i].avatar,st,t+i*.68,dirs[i]||1);
     c.restore();c.fillStyle=st==="error"?"#ff5252":st==="idle"?"#f5fff9":"#00ffaa";
     c.fillText(s.people[i].name,a,b+74,183);
   });
   for(const {a,b,e,f} of packets){
     c.save();c.translate(a,b);c.shadowBlur=16;c.shadowColor="#00ff88";c.fillStyle="#00ffaa";
     c.beginPath();c.moveTo(-22,-20);c.lineTo(12,-20);c.lineTo(22,-10);c.lineTo(22,19);c.lineTo(-22,19);c.closePath();c.fill();
     c.fillStyle="#153d2b";c.fillRect(11,-18,2,10);c.fillRect(11,-9,10,2);c.fillStyle="#030706";c.fillText(e.kind||"DOC",0,9,38);c.restore();
     if(f===1){c.strokeStyle="#00ff88";c.beginPath();c.arc(a,b,35+(now-e.at-2)*120,0,7);c.stroke()}
   }
   c.restore();
   if(scale>1.1){
     c.save();c.translate(w-61,h-43);c.fillStyle="#07110dee";c.fillRect(-56,-40,112,80);c.fillStyle="#00ff88";
     positions.forEach(([a,b])=>c.fillRect(a/10,b/10,3,3));c.strokeStyle="#829e91";c.strokeRect((x-w/fit/scale/2)/10,(y-h/fit/scale/2)/10,w/fit/scale/10,h/fit/scale/10);c.restore();
   }
   s.preview?.(t);
 }
 frame=requestAnimationFrame(draw);
 return {home,restore,zoom,stop:()=>cancelAnimationFrame(frame)};
}
window.Agency=function(root,{api,esc,avisa,confirma,para,vai,user,project,available,live,connected}){
 root.innerHTML=`<section id="agency">
 <div class="row brand"><strong>AI <span class="green">AGENCY</span></strong><small>IVC DIGITAL</small>
 <button id="demoIVC" class="push">Demo IVC Digital</button><button id="listIVC">Lista</button><button id="activity">Eventos</button></div>
 <div class="flag" hidden></div>
 <div class="row"><select aria-label="Câmera" id="camera"><option>Visão geral</option><option>Live Cinematic</option><option>Seguir agente</option><option>Seguir tarefa</option></select>
 <button id="minus" aria-label="Reduzir">−</button><button id="plus" aria-label="Ampliar">+</button><button id="centerMap">Centralizar</button>
 <button id="resetMap">Restaurar</button><button id="fullIVC">Tela cheia</button><span class="push muted" id="signal"></span></div>
 <div class="stage"><div class="field"><canvas aria-label="Mapa da agência. Use Lista para selecionar com teclado."></canvas><div class="roster" hidden></div></div>
 <div class="rail"><strong class="green">LIVE ACTIVITY</strong><div id="feed"></div></div></div>
 <div class="dock">
 <div class="row" id="transport" hidden><button id="playIVC">Pausa</button><button id="backIVC">−5</button><input type="range" min="0" step=".1" id="seekIVC" aria-label="Linha do tempo"><button id="nextIVC">+5</button><select id="speed" aria-label="Velocidade">${[.5,1,1.5,2,4].map(n=>`<option value="${n}" ${n===1?"selected":""}>${n}×</option>`).join("")}</select><button id="exitIVC">Sair</button></div>
 <form id="mission"><div class="row"><input aria-label="Comando da missão" name="command" required minlength="2" maxlength="20000" type="text" placeholder="O que você deseja criar hoje?"><button class="go">Iniciar missão</button></div>
 <div class="row"><select id="runIVC" aria-label="Modo"><option value="planejar">Planejar</option><option selected value="executar">Executar</option><option value="autonomo">Autônomo</option></select>
 <select id="pickIVC" aria-label="Seleção da equipe"><option>Automático</option><option>Manual</option></select>
 <select id="countIVC" aria-label="Quantidade de agentes"><option value="auto" selected>Só os necessários</option>${[1,2,3,5,10].map(n=>`<option value="${n}">${n} agente${n===1?"":"s"}</option>`).join("")}</select>
 <button type="button" id="team">Equipe</button><button type="button" id="attachIVC">Anexar</button><input hidden multiple type="file" id="filesIVC">
 <button type="button" id="studioIVC">AI Studio</button><button type="button" id="radarIVC">Radar</button><select id="motor" aria-label="Motor"></select>
 <button type="button" id="createIVC">+ Criar agente</button><button type="button" id="memory">Memória</button><button type="button" id="historyIVC">Missões</button></div><div id="chipsIVC" aria-live="polite"></div><button hidden type="button" id="retryIVC">Recarregar configuração</button></form>
 </div><div class="sheet" hidden></div></section>`;
 const q=sel=>root.querySelector(sel),on=(id,fn)=>q("#"+id).onclick=fn,ui=q("#agency"),rail=q(".rail"),sheet=q(".sheet"),roster=q(".roster"),form=q("#mission"),seek=q("#seekIVC"),cam=q("#camera"),motor=q("#motor");
 const defaults=()=>titles.map((name,i)=>({name,job:jobs[i],avatar:faces(i),dept:i<3?"Direção":i<9||i>12?"Criação":i<11?"Negócios":"Operações"}));
 // equipes salvas antes do AI Studio ganham as três especialidades de vídeo, se couberem e o nome estiver livre
 const complete=list=>list.length>BASE?list:[...list,...defaults().slice(BASE).filter(n=>!list.some(p=>p.name.trim().toLowerCase()===n.name.toLowerCase()))];
 let pid="self",memory="",history=[],task,chosen=[0,12],generation=0,timer,closed=false,pending=false,revision=0,ready=false;
 const s={people:defaults(),focus:0,cam,time:0,clock:0,events:[],states:[],mode:"live",playing:false,tick};
 const storage=()=>"ivc:"+JSON.stringify([user().usuario,pid,s.mode==="demo"]);
 const save=()=>localStorage.setItem(storage(),JSON.stringify(s.people.map(p=>p.xy)));
 function positions(){
   const list=JSON.parse(localStorage.getItem(storage())||"[]");
   s.people.forEach((p,i)=>{if(Array.isArray(list[i])&&list[i].length===2&&list[i].every(Number.isFinite))p.xy=list[i]});
   map.restore();
 }
 const map=scene(q("canvas"),s,details,save);
 roster.setAttribute("role","list");
 const small=()=>ui.clientWidth<840;
 rail.hidden=small();
 const options=list=>list.map(a=>`<option value="${esc(a.id)}">${esc(a.nome)}${a.status?" · "+esc(a.status):""}</option>`).join("");

 function engines(){
   const id=motor.value,html=options(user().agentes)||"<option value=''>Sem motor</option>";
   if(motor.innerHTML!==html){motor.innerHTML=html;if(user().agentes.some(a=>a.id===id))motor.value=id}
 }
 let opener;
 const close=()=>{if(!sheet.hidden)opener?.focus();sheet.hidden=true;s.preview=null;sheet.replaceChildren()};
 function panel(title,html){
   close();opener=document.activeElement;sheet.hidden=false;sheet.innerHTML=`<button id="closeSheet">Fechar</button><h3>${esc(title)}</h3>${html}`;on("closeSheet",close);q("#closeSheet").focus();
 }
 sheet.onkeydown=e=>{if(e.key==="Escape")close()};
 let stopRadar;
 function radar(){
   if(!ready)return avisa("Aguarde a configuração da agência.");
   close();
   const box=document.createElement("div");box.className="ivcRadar";ui.append(box);
   const exit=()=>{stopRadar?.();stopRadar=null;box.remove()};
   stopRadar=window.Radar(box,{api,esc,pid,avisa,exit,delegate(prompt,indices){
     if(indices.some(i=>!s.people[i]||s.people[i].off))return avisa("Ative os perfis selecionados.");
     exit();pick.selectedIndex=1;chosen=indices;teamLabel();form.command.value=prompt;form.command.focus();roster.hidden=true;
   }});
 }
 function details(i,e){
   if(e)return panel(e.kind||"Documento",(window.markdownSafe||esc)(e.content||e.text));
   const p=s.people[i];if(!p)return;
   s.focus=i;
   panel(p.name,`<canvas width="300" height="140"></canvas><strong class="green" id="stateIVC"></strong> · ${esc(p.dept)}<p>${esc(p.job)}</p><button id="followIVC">Acompanhar</button>
${s.mode==="live"?'<button id="assignIVC">Delegar</button> <button id="editIVC">Editar</button> <button id="cloneIVC">Duplicar</button>':""}
${task?esc([task.projeto,task.principal,task.comando,task.tokens?task.tokens+" tokens registrados":"Consumo · Dados indisponíveis"].join("\n")):""}
${s.events.filter(v=>v.to===i&&v.at<=s.time).map(v=>esc(v.text)).join("\n")}`);
   const ctx=q(".sheet canvas").getContext("2d");
   s.preview=t=>{ctx.clearRect(0,0,300,140);ctx.save();ctx.translate(150,70);AgencyArt.robot(ctx,p.avatar,s.states[i]||"idle",t,1);ctx.restore();q("#stateIVC").textContent=labels[s.states[i]]};
   on("followIVC",()=>{cam.selectedIndex=2;close();rail.hidden=true;roster.hidden=true});
   if(s.mode==="live"){
     if(i===1){
       const b=document.createElement("button");b.className="go";b.textContent="Global Intelligence";b.onclick=radar;
       q(".sheet h3").after(b);
     }
     on("assignIVC",()=>{if(p.off)return avisa("Agente desativado");pick.selectedIndex=1;chosen=[i];teamLabel();close();form.command.focus()});
     on("editIVC",()=>edit(i));on("cloneIVC",()=>edit(s.people.length,{...p,name:p.name+" 2",memory:""}));
   }
 }
 async function persist(people,mem){
   if(!ready)return avisa("Configuração indisponível.");
   const g=generation;
   try{
     const r=await api("/agency/"+pid,{people,memory:mem});if(g!==generation)return;
     s.people=r.people;memory=r.memory;chosen=chosen.filter(i=>s.people[i]&&!s.people[i].off);positions();automatic();close();render();
   }catch(err){avisa(err.message)}
 }
 function edit(i,p=s.people[i]||{name:"",job:"",dept:"",avatar:0}){
   panel("Especialidade",`<form id="profile">Nome<input name="titleIVC" required maxlength="48" value="${esc(p.name)}">Departamento<input required name="dept" maxlength="64" value="${esc(p.dept)}">Avatar<select name="avatar">${titles.slice(0,BASE).map((n,j)=>`<option value="${j}" ${j===p.avatar?"selected":""}>${n}</option>`).join("")}</select>Instruções e objetivos<textarea required name="job" maxlength="1500">${esc(p.job)}</textarea>Memória individual<textarea name="memo" maxlength="1500">${esc(p.memory)}</textarea><label><input type="checkbox" name="shared" ${p.shared?"checked":""}> Usar memória da agência</label><label><input type="checkbox" name="off" ${p.off?"checked":""}> Desativar para novas missões</label><button class="go">Salvar</button></form>`);
   q("#profile").onsubmit=e=>{e.preventDefault();const f=e.target,l=s.people.slice();l[i]={name:f.titleIVC.value.trim(),job:f.job.value,avatar:+f.avatar.value,dept:f.dept.value,off:f.off.checked,memory:f.memo.value,shared:f.shared.checked};persist(l,memory)};
 }
 on("memory",()=>{panel("Memória da agência",`Privada para seu usuário. Compartilhada com os perfis autorizados. Não inclua credenciais.<textarea rows="10" maxlength="4000">${esc(memory)}</textarea><button id="saveMemo">Salvar</button>`);on("saveMemo",()=>persist(s.people,q(".sheet textarea").value))});
 on("createIVC",()=>edit(s.people.length));
 const pick=q("#pickIVC"),count=q("#countIVC"),run=q("#runIVC");
 const video=/\b(videos?|reels?|motion|animacao|filme|novela|mininovela)\b/, builds=/\b(landing|site|website|pagina|sistema|aplicativo|app|api|software|bot|pesquis\w+|relatorio|roteiro)\b/;
 const image=/\b(imagem|imagens|fotos?|logos?|logotipo|banner|ilustracao|artes?|poster|thumbnail|cartaz)\b/;
 const normalize=text=>text.toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g,"");
 function teamLabel(){
   count.disabled=!!pick.selectedIndex;
   q("#team").textContent="Equipe"+(chosen.length?" · "+chosen.length:"");
   q("#team").title=chosen.map(i=>s.people[i]?.name).join(" → ");
 }
 // o que aparece primeiro no pedido define a equipe inteira: "vídeo para o meu site" é vídeo; "site com vídeo" é site
 const TEAMS=[[/\b(landing|site|website|pagina)\b/,["Copywriter","Designer","Web Developer","Engenheiro TI","Supervisor"]],
  [/\b(sistema|aplicativo|app|api|software|codigo|bot|programa)\b/,["Web Developer","Engenheiro TI","Supervisor"]],
  [/\b(videos?|reels?|filme|novela|mininovela|animacao|motion)\b/,["Roteirista","Designer","Motion Designer","Gerador de vídeos","Diretor de voz","Editor de vídeos","Supervisor"]],
  [/\b(pesquis\w+|concorr\w+|vira(l|is)|tendencias?|referencias?)\b/,["Espião"]],
  [image,["Designer"]],[/\b(trafego|anuncios?|campanhas?)\b/,["Estrategista","Copywriter","Gestor de tráfego"]],
  [/\b(posts?|social|instagram|tiktok|calendario)\b/,["Copywriter","Social Media"]],[/\b(vendas?|proposta|clientes?)\b/,["Comercial"]],
  [/\b(roteiro|historia)\b/,["Roteirista"]],[/\b(texto|copy|legendas?|email)\b/,["Copywriter"]],[/./,["Estrategista","Supervisor"]]];
 const media=text=>{const at=[video,image].map(r=>text.search(r)).filter(i=>i>=0),other=text.search(builds);return at.length>0&&(other<0||Math.min(...at)<other)};
 function needed(text){
   const found=TEAMS.slice(0,-1).map(([rule,team])=>[text.search(rule),team]).filter(x=>x[0]>=0).sort((a,b)=>a[0]-b[0])[0], names=found?found[1]:text?TEAMS.at(-1)[1]:[];
   return names.map(n=>s.people.findIndex(p=>p.name===n)).map((i,k)=>i>=0?i:s.people.findIndex(p=>p.avatar===faces(titles.indexOf(names[k])))).filter((i,k,a)=>i>=0&&!s.people[i].off&&a.indexOf(i)===k);
 }
 function automatic(){
   if(!pick.selectedIndex){
     const text=normalize(form.command.value),priority=[];
     if(count.value==="auto"){chosen=needed(text);return teamLabel()}
     for(const [rule,ids] of [[video,[5,4,3]],[image,[6,4]],[/site|web|codigo|api/,[8,11]],[/venda|proposta/,[10,3]],[/concorr|pesquis/,[1,2]],[/trafego|campanha|anuncio/,[9,2,3]],[/post|social|instagram/,[7,3,6]],[/texto|roteiro|copy/,[3]]]){
       if(rule.test(text))priority.push(...ids);
     }
     priority.push(0,12);
     const rank=i=>priority.indexOf(s.people[i].avatar)===-1?100:priority.indexOf(s.people[i].avatar);
     chosen=s.people.map((_,i)=>i).filter(i=>!s.people[i].off).sort((a,b)=>rank(a)-rank(b)).slice(0,+count.value);
   }
   teamLabel();
 }
 form.command.oninput=count.onchange=automatic;
 pick.onchange=()=>{automatic();if(pick.selectedIndex)q("#team").click()};
 on("team",()=>{
   if(!ready)return avisa("Aguarde a configuração da agência.");
   pick.selectedIndex=1;
   panel("Equipe manual","Marque de 1 a 10 agentes na ordem de execução."+
     s.people.map((p,i)=>`<label class="member"><input type="checkbox" value="${i}" ${chosen.includes(i)?"checked":""} ${p.off?"disabled":""}><canvas width="160" height="140" aria-hidden="true"></canvas>${esc(p.name)}</label>`).join("")+'<p id="orderIVC"></p>');
   const order=()=>{teamLabel();q("#orderIVC").textContent=q("#team").title};order();
   sheet.querySelectorAll("input").forEach((el,i)=>{
     const ctx=el.nextElementSibling.getContext("2d");ctx.translate(80,70);AgencyArt.robot(ctx,s.people[i].avatar,"idle",0,1);
     el.onchange=()=>{
       if(el.checked&&chosen.length>=10){el.checked=false;return avisa("Máximo de 10 agentes.")}
       chosen=chosen.filter(j=>j!==i);if(el.checked)chosen.push(i);order();
     };
   });
 });
 function layout(indices){
   s.active=indices;map.restore();
   q(".field canvas").dataset.agents=indices?.length??s.people.length;
 }
 function files(t){
   if(!Array.isArray(t.delivery?.files))return [];
   return t.delivery.files.filter(f=>{
     try{return f?.name&&typeof f.url==="string"&&f.url.trim()&&new URL(f.url,location.href).origin===location.origin&&/^https?:$/.test(new URL(f.url,location.href).protocol)}
     catch{return false}
   });
 }
 function preview(t){
   const path=t.delivery?.preview;
   if(typeof path!=="string"||!/^\/fyehub\/previa\/[a-zA-Z0-9_-]+\/[a-zA-Z0-9_-]+\/.+/.test(path))return "";
   try{
     const url=new URL(path,location.origin);
     if(url.origin!==location.origin||url.pathname!==path||/%(?:25|2f|5c|2e)/i.test(path))return "";
     return `<p><a href="${esc(url.pathname)}" target="_blank" rel="noopener noreferrer">Abrir prévia</a></p>`;
   }catch{return ""}
 }
 function status(t){
   if(t.status!=="concluida")return t.status;
   if(t.agency_mode==="planejar")return "Planejamento";
   if(!t.delivery)return "Sem entrega confirmada";
   return files(t).length||preview(t)?t.delivery.status||"Arquivos disponíveis":"Sem entrega confirmada";
 }
 function render(){
   ui.classList.toggle("idle",s.mode==="live"&&!task&&!s.active?.length&&roster.hidden&&rail.hidden);
   const active=s.events.filter(e=>e.at<=s.time).reverse();
   q("#feed").innerHTML=(task?`<div class="entry">${esc(task.comando)}<br>${esc(status(task))} · ${esc(task.principal)}<br>${task.fim?'<button id="resultIVC">Resultado</button>':s.mode==="live"?'<button id="cancelIVC">Cancelar missão</button>':""}</div>`:"")+
     active.slice(0,45).map(e=>`<div class="entry"><small>${Math.floor(e.at)}s · ${esc(e.kind||labels[e.state])}</small><b>${esc(s.people[e.to]?.name||"IVC DIGITAL")}</b>${esc(e.text)}</div>`).join("")+
     (!task&&!active.length?"<p>Nenhuma missão selecionada.</p><small>Escolha um motor e uma equipe.</small>":"");
   if(q("#cancelIVC")){
     const paused=task.eventos?.filter(v=>v.tipo==="agency_control").at(-1)?.texto==="pause";
     q("#cancelIVC").insertAdjacentHTML("beforebegin",'<button id="pauseIVC">'+(paused?"Continuar":"Pausar após etapa")+'</button>');
     on("pauseIVC",async()=>{try{await api("/tarefas/"+task.id+"/agency/"+(paused?"resume":"pause"),{});sync()}catch(e){avisa(e.message)}});
   }
   q("#feed").querySelectorAll(".entry").forEach((node,i)=>{
     const item=active[i-(task?1:0)];
     if(!item?.content)return;
     const b=document.createElement("button");b.textContent="Ver documento";node.append(document.createElement("br"),b);b.onclick=()=>details(-1,item);
   });
   if(q("#resultIVC"))on("resultIVC",()=>panel(status(task),(window.markdownSafe||esc)(task.erro||task.resumo||"Dados indisponíveis")+preview(task)+files(task).map(f=>`<p><a href="${esc(f.url)}" target="_blank" rel="noopener noreferrer">${esc(f.name)}</a></p>`).join("")));
   if(q("#cancelIVC"))on("cancelIVC",async()=>{const id=task.id;if(await confirma("Cancelar missão?",task.comando,"Interromper",true))try{await para(id)}catch(e){avisa(e.message)}});
   if(!roster.hidden)roster.innerHTML=s.people.map((p,i)=>`<button data-index="${i}"><span>${labels[s.states[i]]||"—"}</span>${esc(p.name)} · ${esc(p.dept)}</button>`).join("");
 }
 roster.onclick=e=>{const b=e.target.closest("button");if(b)details(+b.dataset.index)};
 let signature="";
 function tick(dt){
   const speed=s.mode==="live"?1:+q("#speed").value;
   if(s.mode==="live"||s.playing){s.clock+=dt*speed;s.time+=dt*speed}
   if(s.mode!=="live"){
     s.time=Math.min(s.time,+seek.max);seek.value=s.time;
     if(s.time>=+seek.max)s.playing=false;
     q("#playIVC").textContent=s.playing?"Pausa":"Play";
   }
   const key=[s.states.join(),s.events.filter(e=>e.at<=s.time).length,connected()].join("/");
   if(key!==signature){
     signature=key;render();q("#signal").textContent=s.mode==="live"?(connected()?"SSE conectado":"Sem sinal"):s.mode==="demo"?"Demo local":"Histórico";
   }
 }
 function mode(m){
   endStudio();generation++;revision++;clearTimeout(timer);close();s.mode=m;s.time=0;s.events=[];s.focus=0;task=null;layout(m==="demo"?null:[]);
   const liveMode=m==="live";ui.classList.remove("idle");form.hidden=!liveMode;q("#transport").hidden=liveMode;q(".flag").hidden=liveMode;
   q(".flag").textContent=m==="demo"?"MODO DEMONSTRAÇÃO":"REPLAY • SEM EXECUÇÃO";
   q("#demoIVC").textContent=liveMode?"Demo IVC Digital":"Ao vivo";
   seek.value=0;s.playing=!liveMode;roster.hidden=true;q("#listIVC").textContent="Lista";rail.hidden=small();map.home();cam.selectedIndex=liveMode?0:1;
 }
 on("demoIVC",()=>{if(s.mode!=="live")return init();mode("demo");s.people=defaults().slice(0,BASE);layout(null);positions();cam.selectedIndex=1;seek.max=78;s.events=demo();render()});
 on("exitIVC",init);on("playIVC",()=>{if(s.time>=+seek.max)s.time=0;s.playing=!s.playing});
 seek.oninput=()=>{s.time=+seek.value;render()};
 on("backIVC",()=>s.time=Math.max(0,s.time-5));on("nextIVC",()=>s.time=Math.min(+seek.max,s.time+5));
 on("activity",()=>{rail.hidden=!rail.hidden;render()});
 on("listIVC",()=>{roster.hidden=!roster.hidden;q("#listIVC").textContent=roster.hidden?"Lista":"Mapa";if(small())rail.hidden=true;render()});
 on("plus",()=>map.zoom(1.3));on("minus",()=>map.zoom(.77));on("centerMap",map.home);
 on("resetMap",()=>{s.people.forEach(p=>delete p.xy);save();map.restore()});
 cam.onchange=()=>{if(!cam.selectedIndex)map.home()};
 on("fullIVC",async()=>{try{if(document.fullscreenElement)await document.exitFullscreen();else await ui.requestFullscreen()}catch{ui.classList.toggle("expanded")}});
 function populate(t,replay){
   const events=[],old=new Map(s.events.map(e=>[e.id,e.at]));
   let previous=core,at=0,stamp=t.criado;
   function record(id,em,data){
     at=replay?at+clamp(em-stamp,2.5,8):old.get(id)??(task?.id===t.id?s.time:s.time+em-Date.now()/1000);
     stamp=em;events.push({...data,at,id});
   }
   record("created",t.criado,{text:t.comando,to:core,state:"waiting"});
   for(const v of t.eventos||[]){
     if(v.tipo==="agency_control"){
       record(v.id,v.em,{to:core,state:"waiting",text:v.texto==="pause"?"Pausa solicitada entre etapas":"Continuação autorizada"});continue;
     }
     if(v.tipo!=="agency")continue;
     const a=JSON.parse(v.texto),to=s.people.findIndex(p=>p.name===a.name);
     const item={to,state:a.state,text:a.name+" • "+(a.state==="success"?"Etapa encerrada":labels[a.state])};
     if(a.state==="success")item.content=t.steps?.[a.i];
     if(a.state==="working")item.content=a.i?t.steps?.[a.i-1]:t.comando;
     if(a.state==="working"&&to>=0&&previous!==to)Object.assign(item,{from:previous,kind:types[s.people[to].avatar]});
     if(a.state==="success")previous=to;
     record(v.id,v.em,item);
   }
   if(t.fim)record("end",t.fim,{to:core,from:previous>=0?previous:undefined,state:"idle",kind:"DOC",text:t.erro||status(t)});
   const names=Array.isArray(t.agency)?t.agency.map(line=>s.people.findIndex(p=>p.name===line.split("\n")[0])):[];
   const ids=[...new Set([...names,...events.map(e=>e.to)].filter(i=>i>=0))];
   if(ids.join()!==s.active?.join())layout(ids);
   task=t;s.events=events;if(replay)seek.max=at+3;render();
 }
 async function load(t,replay=false){
   const r=++revision;
   const data=await api("/conversas/"+t.conversa_id);
   if(r!==revision||closed)return;
   const detail=data.tarefas.find(v=>v.id===t.id);
   if(!detail)throw Error("Missão indisponível.");
   if(replay)mode("replay");
   const local=task?.id===t.id?task:{};
   populate({...local,...t,...detail,agency:Array.isArray(detail.agency)?detail.agency:local.agency||t.agency},replay);
 }
 function sync(){
   if(closed||s.mode!=="live"||!ready)return;
   engines();if(timer)return;
   const g=generation;
   timer=setTimeout(async()=>{
     timer=0;
     try{
       const rows=await api("/historico");if(g!==generation)return;
       history=rows.filter(t=>t.agency);
       const t=history.find(v=>v.id===task?.id)||history.find(v=>!v.fim);
       if(t&&(!task||task.id===t.id)&&!stopStudio)await load(t);
     }catch(e){if(g===generation)avisa(e.message)}
   },250);
 }
 async function init(){
   mode("live");timer=0;ready=false;q("#retryIVC").hidden=true;q("#team").textContent="Carregando…";memory="";history=[];s.people=defaults();chosen=[];positions();engines();render();teamLabel();
   const g=generation;
   rail.hidden=true;
   try{
     const d=await api("/agency/"+pid);if(g!==generation)return;
     s.people=complete(d.people||defaults());memory=d.memory||"";ready=true;pick.selectedIndex=0;automatic();positions();render();sync();
   }catch(e){if(g===generation){q("#retryIVC").hidden=false;avisa(e.message)}}
   finally{if(g===generation)teamLabel()}
 }
 on("retryIVC",init);on("radarIVC",radar);
 on("historyIVC",()=>{
   panel("Missões",history.map((t,i)=>`<div class="entry">${esc(t.comando)} · ${esc(status(t))}<br><button data-m="${i}">${t.fim?"Reproduzir missão":"Acompanhar"}</button></div>`).join("")||"Nenhuma missão registrada.");
   const rows=history;sheet.querySelectorAll("[data-m]").forEach(b=>b.onclick=async()=>{
     const t=rows[+b.dataset.m];endStudio();close();rail.hidden=small();try{await load(t,!!t.fim)}catch(e){avisa(e.message)}
   });
 });
 let attachments=[],uploading=false,stopStudio,studioSession=0;
 function chips(){
   q("#chipsIVC").innerHTML=attachments.map((a,i)=>`<button type="button" data-file="${i}">${esc(a.nome)} ×</button>`).join("");
 }
 q("#chipsIVC").onclick=e=>{
   if(!pending&&e.target.dataset.file!=null){attachments.splice(+e.target.dataset.file,1);chips()}
 };
 on("attachIVC",()=>q("#filesIVC").click());
 q("#filesIVC").onchange=async e=>{
   const list=[...e.target.files];e.target.value="";
   uploading=true;q("#attachIVC").disabled=true;q("#attachIVC").textContent="Enviando…";
   try{
     for(const f of list){
       const data=new FormData();data.append("arquivo",f);
       const a=await api("/anexos",data);
       if(closed)return;
       if(a?.id==null)throw Error("Anexo sem identificador.");
       attachments.push({id:a.id,nome:a.nome||f.name});chips();
     }
   }catch(err){avisa(err.message)}
   finally{uploading=false;q("#attachIVC").disabled=false;q("#attachIVC").textContent="Anexar"}
 };
 function endStudio(){
   studioSession++;stopStudio?.();stopStudio=null;
 }
 function studio(options,indices){
   if(typeof window.Studio!=="function")return avisa("AI Studio indisponível.");
   endStudio();
   const session=studioSession;
   function flow(events=[],activeIndices=indices.map((_,i)=>i)){
     if(session!==studioSession||closed)return;
     const id=i=>i===core?core:indices[i];
     const active=[...new Set(activeIndices.map(id).filter(i=>i>=0))];
     task=null;revision++;s.time=0;layout(active);
     s.events=events.map((e,k)=>({...e,at:e.at??k*2.4,from:id(e.from),to:id(e.to),state:e.state||"working",text:e.text||""}))
       .filter(e=>[e.from,e.to].every(i=>i===core||active.includes(i)));
     render();
   }
   stopStudio=window.Studio(ui,{api,esc,avisa,confirma,...options,flow,exit(){endStudio();if(!task&&s.mode==="live"){s.events=[];layout([]);render()}}});
 }
 on("studioIVC",()=>submit(true));
 form.onsubmit=e=>{e.preventDefault();submit(false)};
 async function submit(openStudio){
   if(pending||s.mode!=="live")return;
   if(uploading)return avisa("Aguarde o envio dos anexos.");
   if(ready)automatic();
   const g=generation,indices=ready?chosen.slice():[],command=form.command.value.trim();
   if(!openStudio&&command.length<2)return avisa("Descreva a missão.");
   const agency=indices.map(i=>{
     const p=s.people[i];return [p.name,p.job,p.memory,p.shared?memory:""].filter(Boolean).join("\n");
   });
   const options={team:agency,mode:run.value,motor:motor.value,ready:user().agentes.some(a=>a.id===motor.value&&available.includes(a.status)),attachments:attachments.map(a=>a.id)};
   const body={modo:"individual",principal:motor.value,comando:command,projeto_id:pid,agency,agency_mode:run.value,anexos:options.attachments};
   try{
     if(openStudio)return studio(options,indices);
     if(run.value!=="planejar"&&media(normalize(command)))return studio({...options,command},indices);
     if(!pick.selectedIndex&&chosen.length<+count.value)return avisa("Ative mais agentes ou reduza a equipe.");
     if(!ready||!chosen.length||chosen.length>10||!user().agentes.some(a=>a.id===motor.value&&available.includes(a.status)))return avisa("Selecione equipe e motor disponível.");
     endStudio();pending=true;form.inert=true;form.querySelector(".go").textContent="Enviando…";
     const r=await api("/tarefas",body);if(g!==generation)return;
     revision++;attachments=[];chips();form.command.value="";automatic();rail.hidden=small();roster.hidden=true;
     s.events=[];task={...r,...body,status:"fila"};layout(indices);render();sync();
   }catch(err){avisa(err.message)}
   finally{pending=false;form.inert=false;form.querySelector(".go").textContent="Iniciar missão"}
 }
 const interval=setInterval(()=>{if(!document.hidden&&s.mode==="live"&&(task&&!task.fim||live().some(t=>t.agency&&!t.fim)))sync()},5000);
 init();
 return {sync,dispose(){closed=true;generation++;endStudio();stopRadar?.();clearInterval(interval);clearTimeout(timer);map.stop();ui.remove()}};
};
})();

