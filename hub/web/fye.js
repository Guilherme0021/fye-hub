/* Mascote FYE: porte fiel da arte em pixels do FIRE LIVE CENTER (46×26). */
(() => {
"use strict";
const PAL={R:"#ff0000",O:"#ff8700",Y:"#ffd700",L:"#ffffaf",W:"#ffffff",K:"#000",P:"#ff87af",M:"#5f0000",G:"#00ff00",S:"#8a8a8a",s:"#444",D:"#1c1c1c",B:"#875f00",C:"#eee",c:"#af5f00",Z:"#00ffff",V:"#d70000",H:"#ff5f00",Q:"#ff00ff",U:"#00afff",E:"#87ff00",T:"#bcbcbc"};
const LG=46,AL=26,sin=Math.sin,int=Math.trunc,mod=(a,b)=>((a%b)+b)%b;
const rnd=s=>()=>{s=(s*1664525+1013904223)>>>0;return s/4294967296};
const GL={Z:["ZZZ","..Z",".Z.","Z..","ZZZ"],z:["ZZ",".Z","Z.","ZZ"],"?":["YYY","..Y",".Y.","...",".Y."],"!":["V","V","V",".","V"]};
function desenha(ctx,estado,t,an,corte){
  const w=ctx.canvas.width;ctx.clearRect(0,0,w,AL);
  const px=(x,y,c)=>{if(c&&x>=0&&x<w&&y>=0&&y<AL){ctx.fillStyle=PAL[c];ctx.fillRect(x,y,1,1)}};
  let ox=5,oy=corte?6:5,pose=estado,pc="codigo",olho="normal",boca="sorriso",olhar=1,raiva=false,oculos=false;
  if(["pulando","confete","oculos"].includes(estado)){oy-=an?Math.abs(int(sin(t*7)*3)):1;boca="aberta";olhar=0;pc="ok";oculos=estado==="oculos"}
  else if(estado==="bug"){raiva=true;olho="bravo";boca="grito";pc="bug";if(an)ox+=int(sin(t*40))}
  else if(estado==="pensando"||estado==="corrigindo"){pose="pensando";boca=estado==="pensando"?"o":"reta";olhar=estado==="pensando"?-1:1;if(estado==="corrigindo")pc=int(t)%2?"bug":"codigo"}
  else if(estado==="cafe"){olho=t%4<1.2?"fechado":"normal"}
  else if(estado==="dormindo"){olho="fechado";boca="o";pc="desligado"}
  else if(estado==="creditos"){boca="reta";olhar=0;pc="creditos"}
  else if(estado==="turbo"){ox=an&&!corte?3+int((sin(t*2.2)+1)*4):5;boca="aberta"}
  else if(estado==="testando"){pc="jogo";pose="digitando"}
  // computador
  if(!corte){const X=25,Y=5,T=t*(estado==="turbo"?3:1);
    for(let x=X;x<X+18;x++){px(x,Y,"S");px(x,Y+11,"S")}for(let y=Y;y<Y+12;y++){px(X,y,"S");px(X+17,y,"S")}
    for(let y=Y+1;y<Y+11;y++)for(let x=X+1;x<X+17;x++)px(x,y,"D");
    if(pc==="codigo"){const r=an?int(T*4):0;for(let i=0;i<9;i++){const q=rnd((i+r)*7919+1);q();const ind=[0,0,2,4][int(q()*4)],n=3+int(q()*(11-ind));for(let x=0;x<n;x++)px(X+2+ind+x,Y+1+i,(x+i)%5?"G":"E")}if(an&&int(T*3)%2)px(X+15,Y+9,"W")}
    else if(pc==="jogo"){for(let x=X+1;x<X+17;x++){for(let y=Y+1;y<Y+7;y++)px(x,y,"U");px(x,Y+8,"E");px(x,Y+9,"B");px(x,Y+10,"B")}px(X+3,Y+7,"Y");px(X+4,Y+7,"O");const k=an?(T*.8)%1:.5;px(X+4+int(k*10),Y+7-int(sin(k*Math.PI)*5),"W");px(X+14,Y+7,"V");if(k>.9){px(X+14,Y+6,"Y");px(X+13,Y+7,"Y");px(X+15,Y+7,"Y")}}
    else if(pc==="bug"){for(let x=X+1;x<X+17;x++)for(let y=Y+1;y<Y+11;y++)if((x+y+int(T*6))%7===0)px(x,y,"V");const a=X+7,b=Y+4;for(const [i,j] of [[0,0],[1,0],[2,0],[0,1],[1,1],[2,1],[1,-1]])px(a+i,b+j,"R");for(const i of [-1,3]){px(a+i,b+int(T*8)%2,"K");px(a+i,b+2,"K")}}
    else if(pc==="ok")for(const [i,j] of [[5,6],[6,7],[7,8],[8,7],[9,6],[10,5],[11,4]])px(X+i,Y+j,"E");
    else if(pc==="desligado"){px(X+8,Y+5,"s");px(X+9,Y+5,"s")}
    else if(pc==="creditos"){for(let x=X+3;x<X+15;x++)px(x,Y+5,"s");const n=an?int((T*2)%12):4;for(let x=X+3;x<X+3+n;x++)px(x,Y+5,"Y");px(X+8,Y+2,"Y");px(X+9,Y+3,"Y");px(X+8,Y+3,"Y")}
    for(const y of [Y+12,Y+13]){px(X+8,y,"s");px(X+9,y,"s")}for(let x=X+4;x<X+14;x++)px(x,Y+14,"s");
    for(let x=X-4;x<X+10;x++){px(x,Y+17,"S");px(x,Y+16,x%2?"T":"S")}for(let x=X-8;x<X+22;x++)px(x,Y+18,"B");px(X+18,Y+17,"s");px(X+19,Y+17,"S")}
  // chama
  {const T=t*(estado==="turbo"||estado==="bug"?1.8:estado==="dormindo"?.6:1),cx=ox+8,cy=oy+13;
   for(let y=oy;y<oy+19;y++)for(let x=ox-1;x<ox+18;x++){const dy=y-cy;let dentro,d;
     if(dy>=0){dentro=(x-cx)**2+(dy*1.15)**2<=43.56;d=Math.abs(x-cx)/6.6}
     else{const k=(y-oy)/(cy-oy),sw=an?sin(T*7+y*.7)*1.6*(1-k):0,W=6.6*k**1.25+.3;d=Math.abs(x-(cx+sw))/W;dentro=d<=1;
       for(const [lx,f] of [[cx-5,0],[cx+5,2]]){const al=4+(an?sin(T*9+f)*1.5:0);if(y>cy-al-2&&Math.abs(x-lx-(an?sin(T*8+f+y)*.8:0))<=(y-(cy-al-2))*.45){dentro=true;d=Math.max(d,.8)}}}
     if(!dentro)continue;const v=(y-oy)/19;let c=d<.42&&v>.35?(d<.22&&v>.55?"L":"Y"):d<.78?"O":raiva?"V":"R";if(raiva)c={Y:"O",L:"H",O:"R"}[c]||c;px(x,y,c)}
   if(an)for(let i=0;i<3;i++)px(cx+int(sin(T*3+i*2)*3),oy-1-int((T*6+i*2.3)%4),i%2?"Y":"O")}
  // rosto
  {const ex=[ox+4,ox+10],ey=oy+9,pisca=t%3.7<.14&&olho==="normal";
   for(const x0 of ex){if(olho==="fechado"||pisca)for(let x=x0;x<x0+3;x++)px(x,ey+2,"K");
     else{const b=olho==="bravo";for(let x=x0;x<x0+3;x++)for(let y=ey+(b?1:0);y<ey+4;y++)px(x,y,"W");px(x0+1+olhar,ey+2,"K");px(x0+1+olhar,ey+3,"K");if(b){px(x0+(x0===ex[0]?2:0),ey,"K");px(x0+1,ey+1,"K")}}}
   if(oculos){for(let x=ex[0]-1;x<ex[1]+4;x++)px(x,ey+1,"K");for(const x0 of ex){for(let x=x0-1;x<x0+4;x++)for(let y=ey+1;y<ey+4;y++)px(x,y,"K");px(x0,ey+2,"S")}}
   px(ox+2,ey+4,raiva?"V":"P");px(ox+14,ey+4,raiva?"V":"P");const by=oy+14;
   if(boca==="sorriso"){px(ox+6,by,"M");px(ox+10,by,"M");for(let x=7;x<10;x++)px(ox+x,by+1,"M")}
   else if(boca==="aberta"){for(let x=6;x<11;x++)px(ox+x,by,"M");for(let x=7;x<10;x++){px(ox+x,by+1,"M");px(ox+x,by+2,"P")}}
   else if(boca==="grito"){for(let x=6;x<11;x++)for(let y=by-1;y<by+3;y++)px(ox+x,y,"M");px(ox+7,by-1,"W");px(ox+9,by-1,"W")}
   else if(boca==="o"){px(ox+8,by,"M");px(ox+8,by+1,"M")}else for(let x=6;x<11;x++)px(ox+x,by,"M")}
  // membros
  {const T=t*(estado==="turbo"?2:1),f=an?int(T*12)%2:0,passo=an&&pose==="turbo"?int(T*8)%2:0;
   [ox+5,ox+11].forEach((x,i)=>{const q=pose==="turbo",dx=q?(i===passo?1:-1):0;px(x+dx,oy+19,"H");px(x+dx+1,oy+19,"H");px(q?x+dx-1:x,oy+20,"R")});
   if(pose==="digitando")[[13,15],[13,13]].forEach(([a,b],i)=>{const s=(f+i)%2;px(ox+a+1,oy+b,"H");px(ox+a+2,oy+b-s,"H");px(ox+a+3,oy+b+1-s,"O")});
   else if(["pulando","confete","oculos"].includes(pose)){const b=an?int(T*6)%2:0;px(ox,oy+11,"H");px(ox-1,oy+10-b,"H");px(ox-2,oy+9-b,"O");px(ox+16,oy+11,"H");px(ox+17,oy+10-b,"H");px(ox+18,oy+9-b,"O")}
   else if(pose==="pensando"){const b=an?int(T*5)%2:0;px(ox+15,oy+11,"H");px(ox+16,oy+9,"H");px(ox+15,oy+7-b,"O");px(ox+14,oy+6-b,"O");px(ox+1,oy+14,"H");px(ox,oy+15,"O")}
   else if(pose==="cafe"){px(ox+1,oy+14,"H");px(ox,oy+14,"O");for(let y=11;y<16;y++)for(let x=4;x>1;x--)px(ox-x,oy+y,"C");px(ox-1,oy+12,"C");px(ox-1,oy+14,"C");px(ox,oy+13,"C");for(let x=4;x>1;x--)px(ox-x,oy+11,"c");px(ox-3,oy+13,"Q");if(an)for(let i=0;i<4;i++)px(ox-3+int(sin(T*3+i)*1.2),oy+10-i-int(T*3)%2,"T");px(ox+14,oy+15,"H");px(ox+15,oy+15,"O")}
   else if(pose==="turbo"){const a=int(T*10)%2;px(ox,oy+12+a,"H");px(ox-1,oy+13+a,"O");px(ox+16,oy+13-a,"H");px(ox+17,oy+14-a,"O")}
   else{px(ox+1,oy+15,"H");px(ox+15,oy+15,"H")}}
  const gl=(ch,x,y)=>GL[ch].forEach((l,j)=>[...l].forEach((v,i)=>v!=="."&&px(x+i,y+j,v)));
  if(estado==="turbo"&&an)for(let i=0;i<3;i++)for(let x=ox-6;x<ox-2;x++)if((x+i+int(t*20))%3)px(x,oy+8+i*3,"T");
  if(estado==="confete"){const r=rnd(42);for(let i=0;i<26;i++){const x=int(r()*w),v=4+r()*5,o=r()*AL;px(x,mod(int(t*v+o),AL),"RYGQUWE"[int(r()*7)])}}
  if(estado==="dormindo")["z","Z","Z"].forEach((ch,i)=>{const k=an?(t*.5+i/3)%1:i/3;gl(ch,ox+12+i*3+int(k*2),Math.max(0,oy-1-i*2-int(k*3)))});
  if(estado==="pensando"||estado==="corrigindo")gl("?",ox+17,oy-1+(an?int(t*3)%2:0));
  if(estado==="bug"){gl("!",ox+18,oy+3);gl("!",ox+20,oy+2)}
}
const quieto=matchMedia("(prefers-reduced-motion:reduce)");let humor="dormindo",ult=0;
function laco(ms){if(!document.hidden&&ms-ult>80){ult=ms;document.querySelectorAll("canvas.fye").forEach(c=>{if(!c.offsetParent)return;const e=c.dataset.fye==="auto"?humor:c.dataset.fye;desenha(c.getContext("2d"),e,quieto.matches?1:ms/1000,!quieto.matches,!!c.dataset.corte)})}requestAnimationFrame(laco)}
requestAnimationFrame(laco);window.FYE={humor:h=>{humor=h}};
})();
