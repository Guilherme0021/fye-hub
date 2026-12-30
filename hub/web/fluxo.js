/* Workspace • mapa do FYE. O histórico reconstrói o painel, só o SSE move pacotes. */
(() => {
"use strict";
const ns="http://www.w3.org/2000/svg";
const reduz=matchMedia("(prefers-reduced-motion: reduce)");
const hora=new Intl.DateTimeFormat("pt-BR",{timeZone:"America/Sao_Paulo",dateStyle:"short",timeStyle:"medium"});
const fim=new Set(["concluida","erro","cancelada","revisao","descartada"]);
const rotulos={criada:"Criada",enviada:"Enviada",recebida:"Recebida",executando:"Executando",aguardando_dependencia:"Aguardando dependência",transferindo:"Transferindo",em_revisao:"Em revisão",corrigindo:"Corrigindo",concluida:"Concluída",falhou:"Falhou",pausada:"Pausada",cancelada:"Cancelada"};
const atividades={analisando:"Analisando",planejando:"Planejando",programando:"Programando",criando:"Criando arquivos",testando:"Testando",revisando:"Revisando",integrando:"Integrando"};
const icones={
  rede:"M3 3h6v6H3zM15 15h6v6h-6zM3 15h6v6H3zM6 9v6m0-3h12v3",
  ampliar:"M4 10V4h6m4 0h6v6m0 4v6h-6m-4 0H4v-6",
  reduzir:"M10 4v6H4m16 0h-6V4m0 16v-6h6M4 14h6v6",
  baixo:"m5 9 7 7 7-7",cima:"m5 15 7-7 7 7",fechar:"m5 5 14 14M5 19 19 5",
  arquivo:"M3 6h6l2 2h10v11H3z",codigo:"m7 7-5 5 5 5m10-10 5 5-5 5M14 4l-4 16",
  documento:"M5 3h9l5 5v13H5zM14 3v6h5M9 13h6m-6 4h5",
  historico:"M3 5v5h5M3 10a9 9 0 1 1 1 7M12 7v5l3 2"
};
function icone(id){
  const svg=document.createElementNS(ns,"svg"),path=document.createElementNS(ns,"path");
  svg.setAttribute("viewBox","0 0 24 24");svg.setAttribute("aria-hidden","true");
  path.setAttribute("d",icones[id]);svg.append(path);return svg;
}
function el(tag,classe,valor){
  const x=document.createElement(tag);
  if(classe)x.className=classe;
  if(valor!=null)x.textContent=String(valor);
  return x;
}
function nomeia(b,titulo){
  b.title=titulo;b.setAttribute("aria-label",titulo);
}
function botao(classe,texto,ico,acao){
  const b=el("button",classe);b.type="button";nomeia(b,texto);
  if(ico)b.append(icone(ico));b.onclick=acao;return b;
}
function data(em){return em>0&&em<8640000000000?hora.format(em*1000):"Horário indisponível"}
const nome=id=>id==="fye"?"FYE":contas.get(id)?.nome||"IA da tarefa";
const caminho=o=>nome(o.origem)+" → "+nome(o.destino);
const chave=o=>JSON.stringify([o.tarefa_id,o.id,o.estado,o.em,o.origem,o.destino]);
const alvo=o=>o.origem==="fye"?o.destino:o.origem;
const tipo=o=>o.arquivos?.length?"arquivo":o.checkpoint?"codigo":"documento";
const resumo=o=>o.origem==="fye"?o.descricao||"Instrução":o.arquivos?.length?
  o.arquivos.length+(o.arquivos.length===1?" arquivo":" arquivos"):o.resultado||o.descricao||"Relatório";
function ordem(e){
  if(e?.tipo!=="ordem")return;
  try{
    const o=JSON.parse(e.texto);
    if(o?.id&&o.tarefa_id&&typeof o.estado==="string")return o;
  }catch{/* Evento de versão incompatível. */}
}
function transferencia(o){
  return o?.origem&&o.destino&&((o.origem==="fye")!==(o.destino==="fye"));
}
let raiz,palco,fye,cabecalho,abrir,ampliar,lista,recente,modal,obs;
let contas=new Map(),nos=new Map(),vias=new Map(),historico=new Map(),atuais=new Map();
let tarefa,atividade,conversa,ultimo=0,modo,baixo,temporizador,ultimaTroca,inicioTroca;

function detalhe(o){
  if(modal?.open)modal.close();
  const d=modal=el("dialog","fx-detalhe");
  const h=el("header"),titulo=el("h2",null,caminho(o));
  titulo.id="fx-rota";d.setAttribute("aria-labelledby",titulo.id);
  h.append(titulo,botao("fx-acao","Fechar","fechar",()=>d.close()));
  const dl=el("dl");
  function campo(k,v){dl.append(el("dt",null,k),el("dd",null,v||"Não informado"))}
  const estado=atuais.get(o.id)?.estado;
  campo("Ordem",o.id);
  campo("Horário",data(o.em)+" · São Paulo");
  campo("Evento",rotulos[o.estado]||o.estado);
  campo("Recebimento",o.destino==="fye"?"Registrado pelo FYE":o.estado==="recebida"?"Confirmado pela IA":
    ["recebida","executando","transferindo","em_revisao","corrigindo","concluida"].includes(estado)?"Confirmado pela IA":"Sem confirmação");
  campo("Especialidade",o.especialidade);
  campo("Descrição",o.descricao);
  campo("Resumo técnico",o.resultado);
  campo("Arquivos",o.arquivos?.join("\n")||"Nenhuma referência");
  campo("Checkpoint",o.checkpoint);
  d.append(h,dl);d.onclose=()=>d.remove();document.body.append(d);d.showModal();
}

function cria(){
  raiz=document.getElementById("orquestra");
  if(!raiz)return;
  const h=el("div","fx-topo");
  cabecalho=el("span","fx-fase");cabecalho.setAttribute("role","status");
  abrir=botao("fx-acao","Recolher orquestrador","cima",()=>nivel(modo===0?1:0));
  ampliar=botao("fx-acao","Expandir orquestrador","ampliar",()=>nivel(modo===2?1:2));
  abrir.setAttribute("aria-controls","fx-palco");
  h.append(icone("rede"),el("strong",null,"FYE"),cabecalho,ampliar,abrir);
  palco=el("div","fx-palco");palco.id="fx-palco";
  const svg=document.createElementNS(ns,"svg");
  svg.setAttribute("aria-hidden","true");svg.setAttribute("class","fx-vias");
  const pc=el("div","fx-pc");
  fye=el("canvas","fye");fye.width=46;fye.height=26;fye.setAttribute("aria-hidden","true");
  pc.append(fye);palco.append(svg,pc,el("span","fx-vazio","Nenhuma IA disponível"));
  recente=botao("fx-recente","Última transferência",null,()=>detalhe(ultimaTroca));
  lista=el("div","fx-historico");
  lista.setAttribute("aria-label","Transferências recentes");lista.setAttribute("role","list");
  raiz.replaceChildren(h,palco,recente,lista);
  const compositor=raiz.parentElement.querySelector("#fCmd");
  obs=new ResizeObserver(()=>{
    const altura=raiz.parentElement.clientHeight;
    if(!altura)return;
    const livre=altura-(compositor?.offsetHeight||0);
    raiz.style.setProperty("--fx-livre",Math.max(72,livre-106)+"px");
    const curto=livre<235;
    if(curto!==baixo){baixo=curto;if(curto)nivel(0)}
    geometria();
  });
  obs.observe(raiz.parentElement);obs.observe(palco);
  if(compositor)obs.observe(compositor);
  nivel(matchMedia("(max-width: 760px), (max-height: 680px)").matches?0:1);
}
function nivel(n){
  modo=n;raiz.dataset.nivel=n;
  palco.hidden=!n;lista.hidden=n!==2;
  recente.hidden=!n||!ultimaTroca||n===2;
  abrir.replaceChildren(icone(n?"cima":"baixo"));abrir.setAttribute("aria-expanded",String(!!n));
  nomeia(abrir,(n?"Recolher":"Mostrar")+" orquestrador");
  ampliar.replaceChildren(icone(n===2?"reduzir":"ampliar"));
  ampliar.setAttribute("aria-pressed",String(n===2));nomeia(ampliar,(n===2?"Compactar":"Expandir")+" orquestrador");
  if(n===2)cronologia();
  geometria();
}
function cronologia(){
  if(modo!==2)return;
  const itens=[...historico.values()].reverse().slice(0,30);
  const assinatura=itens.map(chave).join(";");
  if(lista.dataset.atual===assinatura&&lista.childElementCount)return;
  const foco=lista.contains(document.activeElement)?document.activeElement.dataset.chave:null;
  lista.dataset.atual=assinatura;lista.replaceChildren();
  if(!itens.length)lista.append(el("p",null,"Ainda sem transferências nesta tarefa."));
  for(const o of itens){
    const b=botao("fx-evento",caminho(o)+" · "+resumo(o),tipo(o),()=>detalhe(o));
    b.dataset.chave=chave(o);
    b.append(el("b",null,caminho(o)),el("span",null,resumo(o)),el("time",null,data(o.em).slice(-8)));
    const item=el("div");item.setAttribute("role","listitem");item.append(b);lista.append(item);
    if(foco===b.dataset.chave)b.focus({preventScroll:true});
  }
}
function conexoes(agentes){
  const ativos=new Set(agentes.map(a=>a.id));
  for(const [id,no] of nos)if(!ativos.has(id)){no.remove();nos.delete(id);vias.get(id)?.remove();vias.delete(id)}
  palco.querySelector(".fx-vazio").hidden=!!ativos.size;
  for(const a of agentes){
    let no=nos.get(a.id);
    if(!no){
      no=el("div","fx-no");nos.set(a.id,no);palco.append(no);
      no.append(el("b"),el("small"));
      const linha=document.createElementNS(ns,"path");vias.set(a.id,linha);palco.querySelector("svg.fx-vias").append(linha);
    }
    const ag=atividade.find(x=>x.agente_id===a.id);
    const ord=[...atuais.values()].reverse().find(x=>x.agente_id===a.id);
    const ativa=ag||["executando","corrigindo","em_revisao"].includes(ord?.estado);
    const detalhe=a.status==="limite"?"Limite atingido":ag&&atividades[ag.atividade]||rotulos[ord?.estado]||
      ({trabalhando:"Ocupada",limite:"Limite atingido",disponivel:"Disponível"})[a.status];
    no.dataset.estado=a.status==="limite"?"limite":ativa?"ativa":"normal";
    no.firstChild.textContent=a.nome;no.lastChild.textContent=detalhe;
    no.title=[a.nome,ord?.especialidade,detalhe].filter(Boolean).join(" · ");
  }
  geometria();
}
// Os fios seguem o tamanho disponível, inclusive ao arrastar as divisórias.
function geometria(){
  if(!modo||!palco?.clientWidth)return;
  const w=palco.clientWidth,duas=nos.size>1&&w>=420;
  const linhas=Math.ceil(nos.size/(duas?2:1));
  palco.style.setProperty("--fx-linhas",Math.max(1,linhas));
  palco.dataset.lados=duas?"2":nos.size?"1":"0";
  const x0=fye.parentElement.offsetLeft;
  const h=palco.clientHeight;
  let i=0;
  for(const [id,no] of nos){
    const esq=duas&&i%2===0,coluna=duas?(esq?Math.ceil(nos.size/2):Math.floor(nos.size/2)):nos.size;
    const y=h*((duas?Math.floor(i/2):i)+.5)/coluna;
    no.dataset.lado=esq?"e":"d";
    no.style.top=y+"px";
    const x=esq?no.offsetLeft+no.offsetWidth:no.offsetLeft;
    const inicio=x0+(esq?0:fye.parentElement.offsetWidth),meio=(inicio+x)/2;
    vias.get(id).setAttribute("d",`M${inicio} ${h/2} C${meio} ${h/2} ${meio} ${y} ${x} ${y}`);
    i++;
  }
}
function pacote(o){
  const linha=vias.get(alvo(o));
  if(!linha||!modo||document.hidden||!palco.clientWidth||reduz.matches)return;
  const entra=o.destino==="fye";
  const b=botao("fx-pacote",caminho(o)+" · "+resumo(o),tipo(o),()=>detalhe(o));
  b.dataset.sentido=entra?"entrada":"saida";
  palco.append(b);
  const path=linha.getAttribute("d");
  b.style.offsetPath='path("'+path+'")';
  const anim=b.animate({offsetDistance:entra?["100%","0%"]:["0%","100%"]},{duration:1600,easing:"ease-in-out"});
  function retira(){
    if(document.activeElement===b)b.addEventListener("blur",()=>b.remove(),{once:true});
    else b.remove();
  }
  anim.onfinish=anim.oncancel=retira;
}

function fase(online,ordens){
  const s=tarefa?.status;
  if(!online)return ["cafe","Sem sinal do orquestrador"];
  if(s==="erro")return ["bug","Falha na execução"];
  if(s==="concluida"){
    const falta=6000+Number(tarefa.fim)*1000-Date.now();
    if(falta>0&&falta<=6000){temporizador=setTimeout(()=>pintaFase(online),falta+1);return ["confete","Entrega concluída"]}
  }
  if(!s||fim.has(s))return ["dormindo",s==="revisao"?"Aguardando sua revisão":"Aguardando tarefa"];
  if(s==="fila"){
    if(/limite|cota/i.test(tarefa.espera||""))return ["creditos","Aguardando renovação do limite"];
    if(tarefa.espera)return ["cafe",tarefa.espera];
    return ["pensando","Pedido recebido"];
  }
  if(s==="testando")return ["testando","Validando alterações"];
  if(s==="integrando")return ["digitando","Integrando resultados"];
  if(s==="publicando")return ["digitando","Conferindo publicação"];
  const atual=ordens.at(-1);
  if(atual?.estado==="pausada")return /limite|cota/i.test(atual.resultado||"")?
    ["creditos","Gerenciando limites"]:["cafe","Ordem pausada"];
  if(atual?.estado==="falhou")return ["bug","Falha na ordem"];
  if(inicioTroca){
    const falta=inicioTroca+1750-performance.now();
    if(falta>0){
      temporizador=setTimeout(()=>pintaFase(online),falta+1);
      if(ultimaTroca.origem==="fye")return ["digitando",ultimaTroca.especialidade==="Correção"?"Solicitando correções":"Distribuindo tarefas"];
      return ["digitando",ultimaTroca.arquivos?.length?"Recebendo arquivos":"Recebendo relatório"];
    }
  }
  if(s==="preparando")return ["pensando","Planejando"];
  if(atual?.estado==="criada"||atual?.estado==="enviada")return ["digitando","Preparando ordens"];
  if(atual?.estado==="aguardando_dependencia")return ["cafe","Aguardando dependência"];
  if(atual?.estado==="corrigindo")return ["corrigindo","Coordenando correções"];
  if(atual?.estado==="em_revisao"||atividade.some(a=>["testando","revisando"].includes(a.atividade)))return ["testando","Validando resultados"];
  if(atividade.some(a=>a.atividade==="planejando"))return ["pensando","Planejando"];
  if(!ordens.length&&!atividade.length)return ["pensando","Selecionando IAs"];
  return ["digitando","Monitorando execução"];
}
function pintaFase(online){
  clearTimeout(temporizador);
  const [pose,titulo]=fase(online,[...atuais.values()]);
  fye.dataset.fye=pose;raiz.dataset.pose=pose;
  if(cabecalho.textContent!==titulo)cabecalho.textContent=cabecalho.title=titulo;
}
function reinicia(){
  inicioTroca=0;ultimaTroca=null;ultimo=0;
  historico.clear();atuais.clear();
  palco.querySelectorAll(".fx-pacote").forEach(b=>b.remove());
  recente.replaceChildren();lista.replaceChildren();
  modal?.close();
}
function atualizar({eu,conv,centro=[],ordens=[],evento,online=true}){
  if(!eu)return;
  if(!raiz)cria();
  if(!raiz)return;
  const atual=conv?.tarefas?.at(-1);
  const vivo=atual&&centro.find(t=>t.id===atual.id);
  if(conversa!==conv?.id||tarefa?.id!==atual?.id)reinicia();
  conversa=conv?.id;tarefa=vivo||atual;
  atividade=vivo?.agentes||atual?.agora||[];
  contas=new Map(eu.agentes.map(a=>[a.id,a]));
  const ev=ordem(evento),novo=ev&&ev.tarefa_id===atual?.id&&evento.id>ultimo;
  const eventos=atual?.eventos||[];
  const seq=[...eventos.filter(e=>e.tipo==="ordem"&&e.id>ultimo).map(ordem),...(atual?.ordens||[]),...(Array.isArray(ordens)?ordens:[]),ev]
    .filter(o=>o&&o.tarefa_id===atual?.id).sort((a,b)=>a.em-b.em);
  for(const o of seq){
    if(!(atuais.get(o.id)?.em>o.em))atuais.set(o.id,o);
    if(transferencia(o))historico.set(chave(o),o);
  }
  for(const e of eventos)if(e.tipo==="ordem"&&e.id>ultimo)ultimo=e.id;
  if(novo)ultimo=Math.max(ultimo,evento.id);
  const pulso=novo&&transferencia(ev)&&Math.abs(Date.now()-ev.em*1000)<12000;
  if(pulso)inicioTroca=performance.now();
  ultimaTroca=[...historico.values()].at(-1);
  if(ultimaTroca){
    const o=ultimaTroca;
    nomeia(recente,caminho(o)+" · "+resumo(o));
    recente.replaceChildren(icone(tipo(o)),el("b",null,caminho(o)),el("span",null,resumo(o)),icone("historico"));
  }
  recente.hidden=!ultimaTroca||modo!==1;
  const usados=new Set([...atividade.map(a=>a.agente_id),...[...atuais.values()].map(o=>o.agente_id)].filter(Boolean));
  const participantes=eu.agentes.filter(a=>a.conectado&&["trabalhando","disponivel","limite"].includes(a.status)
    &&(!usados.size||fim.has(tarefa?.status)||usados.has(a.id)));
  conexoes(participantes);
  pintaFase(online);cronologia();
  if(pulso)pacote(ev);
}
function limpar(){
  if(!raiz)return;
  reinicia();clearTimeout(temporizador);
  obs.disconnect();nos.clear();vias.clear();contas.clear();raiz.replaceChildren();
  raiz=modal=atividade=tarefa=conversa=baixo=null;
}
window.FluxoFYE={atualizar,limpar};
})();
