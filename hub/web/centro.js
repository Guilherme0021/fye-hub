/* FYE CENTER: mapa vivo projetos → FYE → agentes. Só desenha o que recebe; os dados vêm do backend. */
(() => {
"use strict";
const NS="http://www.w3.org/2000/svg",quieto=matchMedia("(prefers-reduced-motion:reduce)"),lim=(v,a,b)=>Math.max(a,Math.min(b,v));
let raiz,svg,nos,fios,obs,quadro,cb,estreito,ultT="";

function monta(el,acao){obs?.disconnect();cancelAnimationFrame(quadro);raiz=el;cb=acao;nos=new Map();fios=new Map();ultT="";
  svg=document.createElementNS(NS,"svg");svg.setAttribute("class","fios");svg.setAttribute("aria-hidden","true");raiz.replaceChildren(svg);
  raiz.onclick=e=>{const b=e.target.closest("button");if(b)cb(b.closest(".no").dataset.k,b.dataset.f||"abre")};
  obs=new ResizeObserver(()=>nos.size&&arruma());obs.observe(raiz)}

/* itens: [{k,tipo:"projeto"|"fye"|"agente",html,classe,cor,fio}] na ordem em que aparecem */
function pinta(itens){const vivos=new Set(itens.map(i=>i.k)),estreia=!nos.size,centro=nos.get("fye");
  itens.forEach((i,ordem)=>{let n=nos.get(i.k);
    if(n?.sai){clearTimeout(n.sai);n.sai=0}
    if(!n){const el=document.createElement("div");el.dataset.k=i.k;raiz.append(el);n={el,x:centro?.x,y:centro?.y,novo:!estreia};nos.set(i.k,n)}
    if(n.html!==i.html){const foco=n.el.contains(document.activeElement)?document.activeElement.dataset.f||"abre":null;
      const tela=n.el.querySelector("canvas");n.el.innerHTML=n.html=i.html;const nova=n.el.querySelector("canvas");if(tela&&nova)nova.replaceWith(tela);   // o mascote não pisca
      if(foco)[...n.el.querySelectorAll("button")].find(b=>(b.dataset.f||"abre")===foco)?.focus({preventScroll:true})}
    n.el.className=`no ${i.tipo} ${i.classe||""}${n.novo?" chega":""}`;n.el.style.setProperty("--ic",i.cor||"");n.tipo=i.tipo;n.ordem=ordem;
    if(n.novo){n.novo=false;requestAnimationFrame(()=>requestAnimationFrame(()=>n.el.classList.remove("chega")))}
    if(i.tipo!=="fye")fio(i.k,i.fio)});
  for(const [k,n] of nos)if(!vivos.has(k)&&!n.sai){n.el.classList.add("sai");n.el.inert=true;fios.get(k)?.g.classList.add("sai");
    n.sai=setTimeout(()=>{n.el.remove();nos.delete(k);fios.get(k)?.g.remove();fios.delete(k)},380)}
  arruma()}

function fio(k,estado){let f=fios.get(k);if(!f){const g=document.createElementNS(NS,"g"),p=["halo","linha","rastro","luz"].map(c=>{const e=document.createElementNS(NS,"path");e.setAttribute("class",c);g.append(e);return e}),
    c=[0,1].map(()=>{const e=document.createElementNS(NS,"circle");e.setAttribute("r","2.5");g.append(e);return e});svg.append(g);f={g,p,c};fios.set(k,f)}
  const cl="fio "+(estado||"parado");if(f.g.getAttribute("class")!==cl)f.g.setAttribute("class",cl)}

const grupo=t=>[...nos.values()].filter(n=>n.tipo===t&&!n.sai).sort((a,b)=>a.ordem-b.ordem);
function arruma(){const W=raiz.clientWidth;if(!W)return;const F=nos.get("fye"),P=grupo("projeto"),A=grupo("agente"),so=!P.length&&!A.length,antes=estreito;estreito=W<640;
  const poe=(n,w)=>{n.el.style.width=w+"px";n.w=w;n.h=n.el.offsetHeight};let need;
  if(!estreito){const C=Math.min(W-32,1180),pw=lim(W*.27,168,264);poe(F,so?300:lim(W*.3,206,296));[...P,...A].forEach(n=>poe(n,pw));
    const soma=l=>l.reduce((s,n)=>s+n.h,0),alt=l=>l.length?soma(l)+16*(l.length-1):0;need=Math.max(F.h,alt(P),alt(A))+56;raiz.style.minHeight=need+"px";const H=raiz.clientHeight,cy=H/2;F.tx=W/2;F.ty=cy;
    const coluna=(l,x)=>{if(!l.length)return;const g=l.length>1?lim((H*.86-soma(l))/l.length,16,84):0;let y=cy-(soma(l)+g*(l.length-1))/2;for(const n of l){n.tx=x;n.ty=y+n.h/2;y+=n.h+g}};
    coluna(P,(W-C)/2+pw/2);coluna(A,(W+C)/2-pw/2)}
  else{const m=16,vao=28,cw=Math.min((W-2*m-vao)/2,250),FW=Math.min(W-2*m,300);poe(F,FW);[P,A].forEach(l=>l.forEach((n,i)=>poe(n,l.length%2&&i===(l===P?0:l.length-1)?Math.min(FW,240):cw)));
    const bloco=(l,y,topo)=>{const impar=l.length%2,q=topo&&impar?[l.slice(0,1)]:[];for(let i=q.length;i<l.length;i+=2)q.push(l.slice(i,i+2));for(const r of q){const h=Math.max(...r.map(n=>n.h));r.forEach((n,j)=>{n.tx=r.length>1?W/2+(j?1:-1)*(vao+cw)/2:W/2;n.ty=y+h/2});y+=h+16}return l.length?y-16:y};
    // a caixa sem par fica nas pontas, para o fio central nunca passar atrás dela
    let y=bloco(P,0,true);y+=P.length?52:0;F.tx=W/2;F.ty=y+F.h/2;y=bloco(A,y+F.h+(A.length?52:0));need=y+40;raiz.style.minHeight=need+"px";const d=Math.max(20,(raiz.clientHeight-y)/2);[F,...P,...A].forEach(n=>n.ty+=d)}
  const alvo=[F,...P,...A],t=JSON.stringify([W,alvo.map(n=>[n.tx,n.ty,n.w,n.h])]);if(t===ultT&&alvo.every(n=>n.x===n.tx&&n.y===n.ty))return desenha();
  const salta=!ultT||quieto.matches||antes!==estreito;if(t===ultT&&!salta)return;ultT=t;cancelAnimationFrame(quadro);
  for(const n of alvo){if(n.x==null||salta){n.x=n.tx;n.y=n.ty}n.x0=n.x;n.y0=n.y}
  if(salta)return desenha();let ini=0;const passo=ms=>{ini||=ms;const k=lim((ms-ini)/560,0,1),e=1-(1-k)**3;for(const n of alvo){n.x=k<1?n.x0+(n.tx-n.x0)*e:n.tx;n.y=k<1?n.y0+(n.ty-n.y0)*e:n.ty}desenha();if(k<1)quadro=requestAnimationFrame(passo)};quadro=requestAnimationFrame(passo)}

function desenha(){const F=nos.get("fye");for(const [k,n] of nos){if(n.x==null)continue;n.el.style.transform=`translate(${(n.x-n.w/2).toFixed(1)}px,${(n.y-n.h/2).toFixed(1)}px)`;const f=fios.get(k);if(!f)continue;
    const dir=n.tipo==="agente"?1:-1;let a,b,d;   // a: borda do FYE, b: borda da caixa
    if(!estreito){a=[F.x+dir*F.w/2,F.y];b=[n.x-dir*n.w/2,n.y];const m=(a[0]+b[0])/2;d=dir>0?`M${a}C${m},${a[1]} ${m},${b[1]} ${b}`:`M${b}C${m},${b[1]} ${m},${a[1]} ${a}`}
    else{a=[F.x,F.y+dir*F.h/2];const l=n.x-F.x;
      if(Math.abs(l)<20){b=[n.x,n.y-dir*n.h/2];d=dir>0?`M${a}L${b}`:`M${b}L${a}`}
      else{const s=Math.sign(l);b=[n.x-s*n.w/2,n.y];const q=[F.x,n.y-dir*14];d=dir>0?`M${a}L${q}Q${F.x},${n.y} ${b}`:`M${b}Q${F.x},${n.y} ${q}L${a}`}}
    if(f.d!==d){f.d=d;f.p.forEach(p=>p.setAttribute("d",d));f.c.forEach((c,i)=>{const p=i?b:a;c.setAttribute("cx",p[0]);c.setAttribute("cy",p[1])})}}}
window.CENTRO={monta,pinta};
})();
