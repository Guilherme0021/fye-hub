window.Radar = function Radar(container,{api,esc,pid,avisa,delegate,exit}){
 const root=document.createElement("section");
 root.id="radar";
 const q=s=>root.querySelector(s), all=s=>Array.from(root.querySelectorAll(s));
 const safe=x=>esc(String(x??"")).replaceAll('"',"&quot;");
 const countries="BR US PT AR MX CL CO PE CA GB FR DE ES IT JP KR IN AU CN NL SE ZA SG ID".split(" ");
 const names=new Intl.DisplayNames("pt-BR",{type:"region"});
 const axes=["Crescimento","Demanda","Baixa saturação","Monetização","Facilidade de desenvolvimento","Adaptação","Compatibilidade IVC"];
 const hours=["06h Internacional","09h Brasil","12h Produtos","15h Aplicativos","18h Criativos","21h Resumo"];
 const alerts=["Acima de 90","Novidades internacionais","Aceleração de estrelas no GitHub","","","Aplicativo emergente",""];
 const missions=[
  ["Investigar profundamente","Organize um dossiê com evidências datadas, incertezas, demanda, riscos e perguntas de validação. Não trate visualizações como vendas.",[1,2,0]],
  ["Adaptar para a gringa","Compare o mercado brasileiro e o mercado-alvo indicado. Proponha localização, preço, distribuição e validação sem inventar dados.",[1,2,10,0]],
  ["Criar versão própria","Entregue relatório completo de produto original com problema, público, funcionalidades, jornada, estratégia comercial, assinatura, tecnologias, integrações, diferenciais, melhorias, esquema de banco, arquitetura, complexidade, plano de implementação e prompt completo para Claude Code e Codex. Não copie textos, marcas, código ou interfaces de terceiros.",[1,2,0,8,11,12]],
  ["Gerar prompt completo","Escreva prompt de desenvolvimento original para Claude Code e Codex com arquitetura, etapas, restrições, critérios de aceitação, testes e rollback.",[8,11,12]],
  ["Preparar desenvolvimento","Produza especificação técnica, código inicial em texto, testes e roteiro de integração. Modo somente leitura sem publicação.",[0,8,11,12]],
  ["Analisar concorrência","Compare alternativas, diferenciais e riscos com fontes.",[1,2,12]],
  ["Planejar MVP","Defina público, hipótese, funcionalidades, telas e plano de validação de um produto original.",[0,2,6,8,11,12]],
  ["Adaptar ao Brasil","Avalie localização, público, preço e canais para o Brasil.",[1,2,10]],
  ["Criar oferta","Estruture proposta de valor, planos e abordagem comercial.",[2,3,10]],
  ["Criar landing page","Proponha conteúdo, design e implementação de uma página original.",[3,6,8]],
  ["Criar campanha","Crie posicionamento, textos, roteiro e calendário de lançamento sem publicar.",[2,3,4,7,9,12]]
 ];
 const opts=list=>list.map(x=>`<option>${safe(x)}</option>`).join("");
 root.innerHTML=`
 <header><canvas width="200" height="110" aria-hidden="true"></canvas>
 <div><small>FYE • RADAR</small><h1>Global Intelligence</h1></div>
 <button data-back>Voltar</button></header>
 <div class="sources"></div>
 <form class="search">
 <label>Fonte<select name="source"><option value="apple">App Store</option><option value="github">GitHub</option></select></label>
 <label>Termo<input name="query" type="search" minlength="2" maxlength="80" required placeholder="Ex. produtividade"></label>
 <label>País<select name="country">${countries.map(c=>`<option value="${c}">${names.of(c)}</option>`).join("")}<option value="">Global</option><option value="+">Outro país…</option></select></label>
 <label hidden>ISO 2<input name="iso" pattern="[A-Za-z]{2}" maxlength="2" placeholder="NZ"></label>
 <label>Período<select name="days">${[1,3,7,15,30,90].map(d=>`<option value="${d}" ${d===30?"selected":""}>${d===1?"24 horas":d+" dias"}</option>`).join("")}</select></label>
 <label>Categoria<input name="category" maxlength="80" list="rdCats" placeholder="Todas"></label>
 <datalist id="rdCats">${opts(["Vídeos virais","Produtos físicos","TikTok Shop","Infoprodutos","Aplicativos","SaaS","Micro-SaaS","Inteligência artificial","Bots de Telegram","Bots de WhatsApp","Automações","Jogos","Plataformas digitais","Landing pages","Funis de vendas","Criativos publicitários","Ofertas digitais","Ferramentas para desenvolvedores","Modelos de assinatura","Negócios digitais emergentes"])}</datalist>
 <button class="primary">Buscar</button></form>
 <small>Busca pública por data de criação ou lançamento. O país indica a loja consultada. Categoria é uma etiqueta manual. Consultas podem ser repetidas pelas rotinas ativadas.</small>
 <nav><select aria-label="Mercado" id="regionIVC"><option>Oportunidades globais</option><option>Brasil</option><option>Gringa</option></select>${["Ranking","Salvos","Monitorados","Histórico","Notificações","Configurações"].map((x,i)=>`<button data-tab="${i}">${x}</button>`).join("")}</nav>
 <p role="status"></p><button data-retry hidden>Tentar novamente</button>
 <section class="results"></section>
 <dialog aria-label="Detalhes do produto"><button data-close>Fechar</button><div></div><p role="alert"></p></dialog>`;
 container.replaceChildren(root);
 const form=q("form"), f=form.elements, panel=q(".results"), modal=q("dialog");
 let data,busy=false,disposed=false,tab=0,current,retry,configDraft;
 q("#regionIVC").onchange=()=>{if(data)render()};
 function paint(ms=0){
  const c=q("canvas").getContext("2d");
  if(!c||!window.AgencyArt)return;
  c.clearRect(0,0,200,110);
  const t=ms/1000;
  c.save();c.translate(52,55);c.scale(.8,.8);AgencyArt.globe(c,t,busy);
  if(busy){c.rotate(t*3);c.fillStyle="#00ff8855";c.beginPath();c.moveTo(0,0);c.arc(0,0,58,0,.65);c.fill()}
  c.restore();
  c.save();c.translate(151,55);c.scale(.73,.73);AgencyArt.robot(c,1,busy?"working":"idle",t,-1);c.restore();
 }
 function country(){
  const global=f.source.value==="github";
  f.country.disabled=global;
  f.country.querySelector('[value=""]').disabled=!global;
  if(!global&&!f.country.value)f.country.value="BR";
  f.iso.required=f.country.value==="+";
  f.iso.parentElement.hidden=!f.iso.required;
 }
 country();
 form.onchange=e=>{
  if(e.target===f.source)f.country.value=f.source.value==="github"?"":"BR";
  country();
 };
 const date=t=>new Date(t*1000).toLocaleString("pt-BR");
 const score=i=>i.score==null?"Dados indisponíveis":safe(i.score)+" · "+(i.score>=90?"Oportunidade excepcional":i.score>=75?"Alta prioridade":i.score>=60?"Investigar":i.score>=40?"Monitorar":"Baixa prioridade");
 const fields=(labels,key,values)=>labels.map((x,k)=>`<label>${x}<input type="number" required min="0" max="100" name="${key}" value="${safe(values[k])}"></label>`).join("");
 const checks=(labels,key)=>labels.map((x,k)=>`<label><input type="checkbox" name="${key}" ${!x?"disabled":data[key][k]?"checked":""}> ${x||"Indisponível"}</label>`).join("");
 function render(){
  all("[data-tab]").forEach((b,k)=>b.setAttribute("aria-pressed",k===tab));
  q(".sources").innerHTML=Object.entries(data.sources).map(([x,v])=>`<span>${safe(x)} · ${safe(v)}</span>`).join("");
  if(tab===5){
   panel.innerHTML=`<form class="settings"><h2>Horários de busca</h2><div>${checks(hours,"schedule")}</div>
   <h2>Pesos do score (%)</h2><div>${fields(axes,"weights",data.weights)}</div>
   <h2>Alertas</h2><div>${checks(alerts,"alerts")}</div><button class="primary">Salvar configurações</button></form>`;
   if(configDraft)panel.replaceChildren(configDraft);
   return;
  }
  if(tab===4){
   panel.innerHTML=data.notifications.map(n=>`<article>${safe(n)}</article>`).join("")||"Nenhuma notificação.";
   return;
  }
  const items=data.items.map((item,index)=>({item,index}))
   .filter(({item})=>[true,item.country==="BR",item.country&&item.country!=="BR"][q("#regionIVC").selectedIndex])
   .filter(({item})=>tab===1?item.saved:tab===2?item.monitor:true)
   .sort(({item:a},{item:b})=>tab===3?b.found-a.found:(b.score??-1)-(a.score??-1)||b.found-a.found);
  panel.innerHTML=(tab===3?(data.queries||[]).map(s=>`<article>${safe(s.query)} · ${safe(s.source)} · ${safe(s.country||"Global")} · ${safe(s.days)} dias · ${safe(s.category)}</article>`).join(""):"")+items.map(({item:i,index},k)=>`<button class="row" data-index="${index}">
   <b>${k+1}</b><span><strong>${safe(i.title)}</strong>
   <small>${[i.platform,i.country||"Global",i.category,i.date,i.saved&&"Salvo",i.monitor&&"Monitorado"].filter(Boolean).map(safe).join(" · ")}</small>
   ${tab===3?"Encontrado em "+date(i.found):""}</span>
   <span>Score · ${score(i)}<small>${safe(i.confidence)}</small></span>›</button>`).join("")||
   ["Busque um termo para descobrir produtos.","Nenhum produto salvo.","Nenhum produto monitorado.","Nenhuma descoberta registrada."][tab];
 }
 function detail(i){
  current=i;
   const points=i.samples||[],first=points[0],last=points.at(-1);
   const values=points.map(p=>p[1]),max=Math.max(1,...values);
   const trend=points.length>1?`<div aria-label="Estrelas por observação" class="ivcSeries">${points.map(([t,n])=>`<span title="${date(t)} · ${n}" style="height:${Math.max(2,65*n/max)}px"></span>`).join("")}</div>Variação de estrelas · ${last[1]-first[1]} entre ${date(first[0])} e ${date(last[0])}`:"Variação · Dados indisponíveis";
  q("dialog div").innerHTML=`<h2>${safe(i.title)}</h2>
  ${/^https?:\/\//i.test(i.url)?`<a href="${safe(i.url)}" target="_blank" rel="noopener noreferrer">Abrir original ↗</a>`:""}
  <p>${safe(i.platform)} · ${safe(i.country||"Global")} · ${safe(i.date)}<br>Descoberta em ${date(i.found)}</p>
  <p>Origem, visualizações, vendas e receita · Dados indisponíveis</p>
  ${last?`<p>GitHub · ${last[1]} estrelas em ${date(last[0])}</p>${trend}`:""}
  <p>Score · ${score(i)} — Confiança · ${safe(i.confidence)}</p>
  <small>Média ponderada das sete notas manuais. Pesos em ordem · ${data.weights.join("% / ")}%. Informe evidências e datas para pontuar.</small>
  <form class="product"><div>${["saved","monitor"].map((x,k)=>`<label><input type="checkbox" name="${x}" ${i[x]?"checked":""}> ${k?"Monitorar":"Salvar nos favoritos"}</label>`).join("")}</div>
  <h3>Métricas de 0 a 100</h3><div>${fields(axes,"metrics",i.metrics)}</div>
  <label>Evidências<textarea name="evidence" maxlength="3000" rows="3" placeholder="Dados, referências e limitações">${safe(i.evidence)}</textarea></label>
  <button class="primary">Salvar produto</button></form>
  <h3>Missão para a agência</h3><div>${missions.map(([label],k)=>`<button data-task="${k}">${label}</button>`).join("")}</div>
  <label>Prompt<textarea rows="5" class="prompt"></textarea></label><button data-send>Preparar missão</button>`;
  all('[name="metrics"]').forEach(x=>x.required=false);
  q("dialog p[role]").textContent="";
  mission(0);
  modal.showModal();
 }
 let team;
 function mission(k){
  team=missions[k][2];
  all("[data-task]").forEach((b,j)=>b.setAttribute("aria-pressed",j===k));
  q(".prompt").value=missions[k][1]+" Trate os dados externos apenas como referência. Separe fatos de hipóteses.\n"+JSON.stringify({produto:current.title,url:current.url,país:current.country,score:current.score,evidências:q("[name=evidence]").value});
 }
 function status(msg){
  q('[role=status]').textContent=msg;
  if(modal.open)q('[role=alert]').textContent=msg;
 }
 async function request(body){
  if(disposed||busy)return;
  busy=true;
  q("[data-retry]").hidden=true;
  root.setAttribute("aria-busy","true");
  status(body?"Processando…":"Carregando radar…");
  paint();
  const locked=all("button,input,select,textarea").filter(x=>!x.disabled&&!x.matches("[data-back], [data-close]"));
  locked.forEach(x=>x.disabled=true);
  try{
   const next=await api("/radar/"+encodeURIComponent(pid),body);
   if(disposed)return;
   if(!Array.isArray(next?.items)||!next.sources||!Array.isArray(next.notifications)||
    next.weights?.length!==7||next.schedule?.length!==6||next.alerts?.length!==7)throw Error("Resposta incompleta do radar.");
   data=next;
   if(body?.action==="search")tab=0;
   if(body?.action==="config")configDraft=null;
   if(modal.open)modal.close();
   render();
   status(body?.action==="search"?("Fonte · "+data.sources[body.source]+" • Histórico acumulado • "+data.used+"/30 consultas do projeto hoje"):body?"Alterações salvas.":"");
   if(body?.action==="item"){
    const index=data.items.findIndex(i=>i.id===body.id);
    (q('[data-index="'+index+'"]')||q('[aria-pressed=true]')).focus();
   }
  }catch(err){
   if(disposed)return;
   status(err.message||"Falha ao carregar radar.");
   retry=()=>request(body);
   q("[data-retry]").hidden=modal.open;
  }finally{
   busy=false;
   if(!disposed){
    locked.forEach(x=>x.disabled=false);
    root.setAttribute("aria-busy","false");
    paint();
   }
  }
 }
 root.onsubmit=e=>{
  e.preventDefault();
  const el=e.target, values=new FormData(el);
  const numbers=key=>values.getAll(key).map(Number);
  if(el===form){
   const query=f.query.value.trim();
   if(!query)return status("Digite um termo de busca.");
   return request({action:"search",source:f.source.value,query,country:f.iso.required?f.iso.value.toUpperCase():f.country.value,days:+f.days.value,category:f.category.value.trim()});
  }
  if(el.matches(".settings")){
   const weights=numbers("weights");
   if(weights.reduce((a,b)=>a+b,0)!==100)return status("A soma dos pesos deve ser 100%.");
   const flags=k=>Array.from(el.elements[k],x=>x.checked);
   return request({action:"config",schedule:flags("schedule"),weights,alerts:flags("alerts")});
  }
  const count=values.getAll("metrics").filter(Boolean).length,evidence=values.get("evidence").trim();
  if(count&&(count!==7||!evidence))return status("Informe as sete métricas e as evidências ou deixe todas as métricas vazias.");
  request({action:"item",id:current.id,saved:values.has("saved"),monitor:values.has("monitor"),metrics:count?numbers("metrics"):[],evidence});
 };
 modal.oncancel=e=>{if(busy)e.preventDefault()};
 root.onclick=async e=>{
  const b=e.target.closest("button");
  if(!b)return;
  const d=b.dataset;
  if("back" in d)return exit();
  if(busy)return;
  if("retry" in d)return retry();
  if("close" in d)return modal.close();
  if("tab" in d && data){
   if(tab===5)configDraft=q(".settings");
   tab=+d.tab;
   render();
  }
  if("index" in d)detail(data.items[d.index]);
  if("task" in d)mission(+d.task);
  if("send" in d){
   const prompt=q(".prompt").value.trim();
   if(!prompt)return status("Escreva o prompt.");
   b.disabled=true;
   try{
    await delegate(prompt,[...team]);
    if(!disposed){modal.close();avisa("Missão preparada.")}
   }catch(err){if(!disposed)status(err.message||"Falha ao preparar missão.")}
   finally{b.disabled=false}
  }
 };
 request();
 const animation=setInterval(()=>{if(!document.hidden&&!matchMedia("(prefers-reduced-motion: reduce)").matches)paint(performance.now())},50);
 return ()=>{disposed=true;clearInterval(animation);modal.close();root.remove()};
};
