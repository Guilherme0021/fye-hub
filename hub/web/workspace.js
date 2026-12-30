/* FYE HUB 4.0. Só mantém projeções de dados recebidos do Hub. */
window.FYEWorkspace = function ({$,api,esc,ico,pref,avisa,janela,abreConv,nomeAg,AG,AT,fecha,dados}) {
  const el=$("#wPainel"),term=$("#term"),log=$("#tl"),lado=$("#lado");
  const relogio=new Intl.DateTimeFormat("pt-BR",{timeZone:"America/Sao_Paulo",day:"2-digit",month:"2-digit",hour:"2-digit",minute:"2-digit",second:"2-digit"});
  const hora=t=>t?relogio.format(new Date(t*1000)):"—";
  const n=x=>Number.isFinite(x)?x.toLocaleString("pt-BR",{maximumFractionDigits:1}):"—";
  const pct=x=>Number.isFinite(x)?n(x)+"%":"—";
  const segundos=t=>{
    if(!Number.isFinite(t))return "—";
    t=Math.floor(Math.max(0,t));
    return [Math.floor(t/3600),Math.floor(t%3600/60),t%60].map(x=>String(x).padStart(2,"0")).join(":")
  };
  let delta=0;
  const agora=()=>Date.now()/1000+delta;
  const timer=(t,tipo="inicio")=>t?`<time data-${tipo}="${Number(t)}"></time>`:"—";
  function tick(){
    el.querySelectorAll("[data-reset]").forEach(e=>{const falta=Number(e.dataset.reset)-agora();e.textContent=falta>0?segundos(Math.ceil(falta)):"Aguardando atualização"});
    el.querySelectorAll("[data-inicio]").forEach(e=>e.textContent=segundos(agora()-Number(e.dataset.inicio)))
  }
  const par=(nome,valor)=>`<div class="wPar"><span>${esc(nome)}</span><strong>${valor}</strong></div>`;
  const nota=t=>`<p class="wNota">${esc(t)}</p>`;
  const barra=x=>Number.isFinite(x)?`<meter min="0" max="100" value="${x}" aria-label="Percentual utilizado"></meter>`:"";
  const data=t=>t?hora(t)+(agora()-t>300?" · desatualizado":""):"Sem leitura";
  const doc=e=>{try{return JSON.parse(e.texto)||{}}catch{return {}}};
  const titulo=o=>[o.especialidade,o.estado?.replaceAll("_"," ")].filter(Boolean).join(" · ")||"Ordem";
  const tituloOrdem=e=>titulo(doc(e));
  const linhaOrdem=e=>`<div class="ev passo fye" data-e="${esc(e.id)}"><div>${esc(tituloOrdem(e))}</div></div>`;
  const todas=()=>dados()?.conv?.tarefas.flatMap(t=>t.ordens||[])||[];
  let aba="ias",filtro=null,met=null,estado=null,chave="",geracao=0,erro=false,primeira=true;
  const conectadas=d=>d.eu.agentes.filter(a=>a.conectado||["disponivel","trabalhando","limite"].includes(a.status));
  const ativo=(d,id)=>d.centro.find(t=>!t.fim&&t.agentes.some(a=>a.agente_id===id));
  function limites(m,a){
    const itens=m?.limites||[];
    if(!itens.length)return a.limite_ate?par("Próxima renovação",hora(a.limite_ate))+par("Restam",timer(a.limite_ate,"reset")):nota("O provedor não informou os limites.");
    return itens.map(l=>{
      const rotulo=l.minutos===300?"Janela de 5 horas":l.minutos===10080?"Limite semanal":l.minutos?n(l.minutos)+" min":"Janela de uso";
      return `<div class="wLimite">${par(rotulo,pct(l.restante)+" livre")}${barra(l.usado)}
        ${par(pct(l.usado)+" usado",timer(l.reset,"reset"))}
        ${nota(l.reset?"Renova em "+hora(l.reset):"Sem horário de renovação")}
        ${l.em?nota("Leitura "+data(l.em)):""}</div>`
    }).join("")
  }
  function tokens(m){
    return [["Tarefa",m?.tarefa],["Conversa",m?.conversa],["Sessão",m?.sessao],["Projeto",m?.projeto],["Hoje",m?.dia],["Semana",m?.semana],["Total",m?.total]]
      .map(([nome,valor])=>par(nome,n(valor?.total))+(valor?`<small>Entrada ${n(valor.entrada)} · cache ${n(valor.cache)} · saída ${n(valor.saida)}</small>`:"")).join("")
  }
  function conta(a,d){
    const m=met?.agentes?.[a.id],t=ativo(d,a.id),x=t?.agentes.find(x=>x.agente_id===a.id);
    const rec=todas().filter(o=>o.agente_id===a.id).sort((a,b)=>b.em-a.em)[0];
    const prov={openai:"openai",anthropic:"claude",google:"gemini"}[a.provedor]||"robo";
    const status=AG[a.status]||[a.status,""];
    return `<article class="wBloco">
      <header><i class="ico">${ico(prov)}</i><div><b>${esc(a.nome)}</b><small>${esc(m?.modelo||a.modelo||"Modelo não informado")}</small></div><span class="st ${status[1]}">${esc(status[0].replace(/^Agente /,""))}</span></header>
      ${x?nota((AT[x.atividade]||x.atividade)+" · "+t.projeto+" · "+t.comando):rec?nota("Última ordem · "+titulo(rec)):""}
      ${par("Tokens da tarefa",n(m?.tarefa?.total))}
      ${x?par("Em execução",timer(x.inicio)):""}
      ${limites(m,a)}
      <details data-k="ia-${esc(a.id)}"><summary>Consumo e contexto</summary>
        ${par("Tempo acumulado",segundos(m?.segundos))}
        ${par("Contexto",n(m?.contexto)+" / "+n(m?.janela_contexto))}
        ${tokens(m)}${nota("Última leitura · "+data(m?.em))}
      </details></article>`
  }
  function ficha(o){
    const ref=o.arquivos||[],deps=o.dependencias||[];
    const projeto=dados().eu.projetos.find(p=>p.id===o.projeto_id);
    return `<details class="wBloco" data-k="ord-${esc(o.id)}"><summary>${esc(nomeAg(o.agente_id))} · ${esc(titulo(o))}</summary>
      ${nota(o.descricao||"")}${par("ID",esc(o.id))}${par("Projeto",esc(projeto?.nome||o.projeto_id))}
      ${par("Prioridade",esc(o.prioridade))}${par("Dependências",esc(deps.join(", ")||"Nenhuma"))}
      ${par("Início",hora(o.inicio))}${par("Duração",o.fim&&o.inicio?segundos(o.fim-o.inicio):timer(o.inicio))}
      ${par("Tokens",n(o.tokens?.total??o.tokens))}${par("Checkpoint",esc(o.checkpoint||"—"))}
      ${ref.length?`<pre>${esc(ref.join("\n"))}</pre>`:""}${nota(o.resultado||"Sem resultado registrado")}</details>`
  }
  function conteudo(d){
    if(aba==="estado"){
      if(!estado)return nota(primeira?"Verificando servidor…":"Servidor indisponível.");
      return `<article class="wBloco">${par("Orquestrador",estado.online?"Online":"Sem sinal")}${par("Pulso",hora(estado.pulso))}
       ${par("Fila",n(estado.fila))}${par("Execuções",n(estado.executando))}
       ${[["CPU",estado.cpu],["RAM",estado.ram],["Disco",estado.disco]].map(([k,v])=>par(k,pct(v))+barra(v)).join("")}
       ${nota("Leitura · "+data(estado.em))}${nota("— indica uma métrica indisponível para esta conta.")}</article>`
    }
    if(aba==="ordens"){
      const ordens=todas().filter(o=>!filtro||o.tarefa_id===filtro).sort((a,b)=>b.em-a.em);
      return (filtro?'<button class="sec" id="wTodas">Ver toda a conversa</button>':"")+(ordens.map(ficha).join("")||nota("As ordens desta conversa aparecerão aqui."))
    }
    if(aba==="uso"){
      return `<article class="wBloco"><h3>Tokens registrados</h3>${tokens(met)}
        ${nota("Total inclui cache. A entrada é exibida sem o cache. Limites de assinatura são separados.")}
        ${nota("— indica dados indisponíveis.")}</article>`
    }
    return conectadas(d).map(a=>conta(a,d)).join("")||nota("Nenhuma IA conectada. Escolha um provedor para começar.")
  }
  let anterior="";
  function pintar(){
    const d=dados();if(!d)return;
    const h=conteudo(d)+(aba==="ordens"?"":nota(primeira?"Atualizando…":erro?"Falha na atualização. Dados desatualizados.":"Atualizado em "+data(aba==="estado"?estado?.em:met?.em)+" · Brasília"));
    if(h!==anterior){
      const abertos=new Set([...el.querySelectorAll("details[open]")].map(x=>x.dataset.k));
      const foco=document.activeElement?.closest("details[data-k]")?.dataset.k;
      el.innerHTML=h;anterior=h;
      el.querySelectorAll("details").forEach(x=>{
        x.open=abertos.has(x.dataset.k);
        if(x.dataset.k===foco)x.querySelector("summary").focus({preventScroll:true})
      });
      if($("#wTodas"))$("#wTodas").onclick=()=>abrir("ordens")
    }
    tick()
  }
  let pendente=0;
  async function consultar(){
    if(!dados()||pendente||document.hidden)return;
    const versao=++geracao;pendente=versao;
    try {
      const res=await Promise.allSettled([api("/metricas?"+chave),api("/estado")]);
      if(versao!==geracao||!dados())return;
      if(res[0].status==="fulfilled")met=res[0].value;
      if(res[1].status==="fulfilled"){estado=res[1].value;if(estado.em)delta=estado.em-Date.now()/1000}
      erro=res.some(r=>r.status==="rejected");primeira=false;pintar()
    }finally{if(pendente===versao)pendente=0}
  }
  function atualizar(evento){
    const d=dados();if(!d)return;
    const q=new URLSearchParams();
    if(d.projeto)q.set("projeto",d.projeto.id);
    if(d.conv)q.set("conversa",d.conv.id);
    const tarefa=d.conv?.tarefas.at(-1);
    if(tarefa)q.set("tarefa",tarefa.id);
    $("#wConsole").hidden=!tarefa||!d.eu.perms.terminal_interativo;
    if(chave!==q.toString()||!geracao){
      chave=q.toString();met=null;pendente=0;++geracao;primeira=true;filtro=null;consultar()
    }
    const l=conectadas(d),trabalho=l.filter(a=>ativo(d,a.id)).length;
    $("#wAtivas").textContent=n(l.length)+" IA"+(l.length===1?"":"s")+" · "+n(trabalho)+" trabalhando";
    pintar();window.FluxoFYE?.atualizar({...d,ordens:todas(),evento})
  }
  function ordem(e){
    const o=doc(e),t=dados()?.conv?.tarefas.find(t=>t.id===e.tarefa_id);
    if(!o.id)return;
    if(t){
      t.ordens??=[];
      const i=t.ordens.findIndex(x=>x.id===o.id);
      if(i<0)t.ordens.push(o);
      else if(t.ordens[i].em<=o.em)t.ordens[i]=o;
      atualizar(e)
    }
    evento({...e,texto:titulo(o)})
  }
  function abrir(tab,tid=null){
    aba=tab;filtro=tid;
    document.querySelectorAll("#wAbas button").forEach(b=>b.ariaPressed=b.dataset.w===tab);
    if($("#app").classList.contains("foco"))$("#amplia").click();
    if(movel.matches)$("#app").classList.add("ativ");
    pintar();lado.scrollTop=0
  }
  $("#wAbas").onclick=e=>{const tab=e.target.dataset.w;if(tab)abrir(tab)};
  $("#wAtivas").onclick=()=>abrir("ias");
  $("#wFecha").onclick=()=>{fecha();$("#ativ").focus()};
  document.addEventListener("visibilitychange",()=>{if(!document.hidden)consultar()});
  setInterval(consultar,10000);setInterval(tick,1000);

  // Terminal somente de eventos. ANSI aceita cores SGR, nunca comandos de controle.
  function ansi(raw){
    const texto=String(raw||"").replace(/\x1b\][^\x07\x1b]*(?:\x07|\x1b\\|$)/g,"");
    let html="",cor="",inicio=0;
    const escreve=x=>cor?`<span class="ansi${cor}">${esc(x)}</span>`:esc(x);
    for(const m of texto.matchAll(/\x1b\[([0-9;]*)[A-Za-z]/g)){
      html+=escreve(texto.slice(inicio,m.index));inicio=m.index+m[0].length;
      if(m[0].endsWith("m"))for(const cod of m[1].split(";").map(Number)){
        if(cod===0||cod===39)cor="";
        else if((cod>=30&&cod<=37)||(cod>=90&&cod<=97))cor=String(cod%10);
      }
    }
    return html+escreve(texto.slice(inicio))
  }
  let canal="geral",pausa=false,seguir=true,frame=0,confirmadas=0;
  const registros=new Map(),parciais=new Map(),alertas=new Set();
  function grupos(e){
    const lista=[e.agente_id?"ia:"+e.agente_id:"fye"];
    if(e.tipo==="teste")lista.push("testes");
    if(e.tipo==="deploy"||(e.tipo==="fye"&&/publica(ç|d|r|n)|deploy/i.test(e.texto)))lista.push("deploy");
    if(["erro","falhou"].includes(e.tipo)||(e.tipo==="teste"&&!/^Testes aprovados/.test(e.texto)))lista.push("erros");
    return lista
  }
  function desenharTerm(){
    if(!dados()||pausa)return;
    const linhas=[...registros.values(),...parciais.values()];
    const abas=new Map([["geral","Geral"]]);
    for(const e of linhas)for(const g of grupos(e))abas.set(g,({fye:"FYE",testes:"Testes",deploy:"Deploy",erros:"Erros"})[g]||nomeAg(e.agente_id));
    if(!abas.has(canal))canal="geral";
    const botoes=[...abas].map(([k,v])=>`<button data-canal="${esc(k)}" aria-pressed="${k===canal}">${esc(v)}</button>`).join("");
    if($("#wAbasTerm").dataset.abas!==botoes){$("#wAbasTerm").innerHTML=botoes;$("#wAbasTerm").dataset.abas=botoes}
    const busca=$("#wBuscaTerm").value.trim().toLocaleLowerCase("pt-BR");
    const filtradas=linhas.filter(e=>(canal==="geral"||grupos(e).includes(canal))&&(!busca||[e.texto,e.projeto,nomeAg(e.agente_id)].join(" ").toLocaleLowerCase("pt-BR").includes(busca)));
    const antes=log.scrollTop;
    const h=filtradas.map(e=>{
      const origem=nomeAg(e.agente_id),tipo=e.tipo;
      const cls=grupos(e).includes("erros")?"er":tipo==="aviso"?"av":["arquivo","teste"].includes(tipo)?"ok":"";
      return `<div class="li ${cls}"><time title="${esc(hora(e.em))}">${hora(e.em).slice(-8)}</time><span title="${esc(e.projeto)}">${esc(origem)}</span><div>${tipo==="comando"?"[$] ":""}${ansi(e.texto)}</div></div>`
    }).join("")||nota(busca?"Nenhum registro encontrado.":"Aguardando registros dos agentes.");
    log.innerHTML=h;
    log.scrollTop=seguir?log.scrollHeight:antes
  }
  function agendar(){
    if(!frame)frame=requestAnimationFrame(()=>{frame=0;desenharTerm()})
  }
  function evento(e){
    if(!dados()||registros.has(e.id))return;
    registros.set(e.id,e);
    if(["aviso","erro","falhou"].includes(e.tipo)){
      alertas.add(e.id);const n=$("#wSino span");n.hidden=false;n.textContent=alertas.size
    }
    while(registros.size>700){const id=registros.keys().next().value;registros.delete(id);alertas.delete(id)}
    agendar()
  }
  function historico(l){
    if(!dados())return;
    const novos=[...registros.values()].filter(e=>typeof e.id==="number"&&e.id>(l.at(-1)?.id??Infinity));
    registros.clear();alertas.clear();$("#wSino span").hidden=true;
    for(const e of [...l,...novos]){
      if(e.tipo==="ordem")evento({...e,texto:tituloOrdem(e)});
      else evento(e)
    }
    agendar()
  }
  function saida(s){
    const k=s.tarefa_id+" "+s.agente_id;
    if(s.texto)parciais.set(k,{...s,tipo:"saida"});else parciais.delete(k);
    agendar()
  }
  $("#wSino").onclick=()=>{
    const lista=[...registros.values()].filter(e=>["aviso","erro","falhou"].includes(e.tipo)).reverse();
    const d=janela("Notificações",lista.map(e=>`<button class="wAlerta" data-id="${esc(e.conversa_id||"")}"><b>${esc(nomeAg(e.agente_id))} · ${hora(e.em)}</b><span>${esc(e.texto.slice(0,480))}</span></button>`).join("")||nota("Sem avisos recentes no terminal."));
    d.querySelectorAll(".wAlerta").forEach(b=>b.onclick=()=>{d.close();if(b.dataset.id)abreConv(b.dataset.id).catch(e=>avisa(e.message))});
    alertas.clear();$("#wSino span").hidden=true
  };
  $("#wConsole").onsubmit=async e=>{
    e.preventDefault();
    const d=dados(),t=d?.conv?.tarefas.at(-1),comando=$("#wCmd").value.trim().toLowerCase();
    if(!d?.eu.perms.terminal_interativo||!t||!comando)return;
    const btn=$("#wConsole button");if(btn.disabled)return;btn.disabled=true;
    try{
      const r=await api("/tarefas/"+t.id+"/console",{comando});
      if(dados()?.conv?.id!==d.conv.id||dados()?.eu.usuario!==d.eu.usuario)return;
      evento({id:"local"+(++confirmadas),tipo:"consulta",em:agora(),projeto:d.projeto?.nome,texto:"› "+comando+"\n"+r.texto});
      canal="geral";$("#wBuscaTerm").value="";$("#wCmd").value="";
      if(pausa)$("#wPausa").click();
      if(!seguir)$("#wRolar").click()
    }catch(err){avisa(err.message)}finally{btn.disabled=false}
  };
  $("#wAbasTerm").onclick=e=>{if(e.target.dataset.canal){canal=e.target.dataset.canal;desenharTerm();$("#wAbasTerm [aria-pressed=true]")?.focus()}};
  $("#wBuscaTerm").oninput=agendar;
  $("#wPausa").onclick=()=>{
    pausa=!pausa;const b=$("#wPausa");b.ariaPressed=pausa;b.ariaLabel=b.title=pausa?"Retomar visualização":"Pausar visualização";
    b.firstChild.innerHTML=ico(pausa?"play":"pausa");term.classList.toggle("pausa",pausa);agendar()
  };
  $("#wRolar").onclick=()=>{seguir=!seguir;$("#wRolar").ariaPressed=seguir;agendar()};
  log.onscroll=()=>{if(log.scrollHeight-log.clientHeight-log.scrollTop>28&&seguir){seguir=false;$("#wRolar").ariaPressed=false}};

  // O mesmo terminal permanece conectado no drawer e na grade.
  const movel=matchMedia("(max-width:1080px)");
  function posicao(){if(movel.matches)$("#wTitulo").after(term);else lado.before(term)}
  movel.addEventListener("change",posicao);posicao();
  function tamanho(id,painel,nome,vertical){
    const h=$(id),alvo=$(painel);
    const medir=()=>alvo.getBoundingClientRect()[vertical?"width":"height"];
    function aplica(px){
      const min=vertical?270:160,max=vertical?Math.max(270,Math.min(innerWidth*.34,520)):Math.max(160,innerHeight*(movel.matches?.60:.38));
      const valor=Math.round(Math.min(max,Math.max(min,px)));
      $("#app").style.setProperty("--"+nome,valor+"px");
      h.setAttribute("aria-valuemin",Math.round(min));h.setAttribute("aria-valuemax",Math.round(max));h.setAttribute("aria-valuenow",valor)
    }
    let mouse=0,base=0;
    const eixo=e=>vertical?e.clientX:e.clientY;
    h.onpointerdown=e=>{base=medir();mouse=eixo(e);h.setPointerCapture(e.pointerId)};
    h.onpointermove=e=>{if(h.hasPointerCapture(e.pointerId))aplica(base+mouse-eixo(e))};
    h.onpointerup=()=>pref.set(nome,medir());
    h.onkeydown=e=>{
      if(!(vertical?["ArrowLeft","ArrowRight"]:["ArrowUp","ArrowDown"]).includes(e.key))return;
      e.preventDefault();aplica(medir()+(["ArrowUp","ArrowLeft"].includes(e.key)?20:-20));pref.set(nome,medir())
    };
    const padrao=()=>vertical?innerWidth*.24:innerHeight*.25;
    const inicia=()=>aplica(pref.v[nome]||padrao());inicia();addEventListener("resize",inicia)
  }
  tamanho("#wArrasta","#term","wAlt",false);tamanho("#wLargura","#lado","wLarg",true);
  function limpar(){
    ++geracao;pendente=0;chave="";met=null;estado=null;anterior="";aba="ias";filtro=null;
    if(pausa)$("#wPausa").click();if(!seguir)$("#wRolar").click();
    registros.clear();parciais.clear();alertas.clear();log.replaceChildren();el.replaceChildren();
    $("#wAbasTerm").replaceChildren();delete $("#wAbasTerm").dataset.abas;
    $("#wBuscaTerm").value="";$("#wCmd").value="";$("#wSino span").hidden=true;canal="geral";
    window.FluxoFYE?.limpar()
  }
  return {atualizar,limpar,evento,saida,historico,ordem,tituloOrdem,linhaOrdem,abrir}
};
