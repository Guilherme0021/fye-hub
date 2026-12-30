const test = require('node:test');
const assert = require('node:assert/strict');
const vm = require('node:vm');
const source = name => require('node:fs').readFileSync(require.resolve('../bridge/'+name+'.js'),'utf8');
const origin = 'https://send.investimentocerto.online';
const url = 'https://flow.google.com/';
const request = {type:'prepare', url, id:'demo', scene:1, prompt:'jardim'};
const hub = {id:'ext', tab:{id:3}, frameId:0, origin, url:origin+'/fyehub/', documentId:'doc'};
const popup = {id:'ext',url:'chrome-extension://ext/popup.html'};
function setup() {
  let listener, job, now = 100, executions = 0;
  const replies = [];
  const chrome = {
    storage:{session:{get:()=>({job}),set:v=>{job=v.job},remove:()=>{job=null}}},
    alarms:{create(){},onAlarm:{addListener(){}}},
    runtime:{id:'ext',getURL:()=>popup.url,onMessage:{addListener:f=>{listener=f}}},
    tabs:{query:()=>[{id:7,url}],sendMessage:async (...args)=>{replies.push(args)}},
    scripting:{executeScript:()=>{executions++;return [{result:true}]}}
  };
  const ctx = vm.createContext({chrome,URL,crypto,Date:{now:()=>now},importScripts(){}});
  vm.runInContext(source('fill')+'\n'+source('worker'),ctx);
  return {ctx,replies,expire:()=>{now+=90000},count:()=>executions,
    send:(m,s=hub)=>new Promise(resolve=>listener(m,s,resolve))};
}
test('manifesto e sintaxe',()=>{
  const manifest = require('../bridge/manifest.json');
  assert.deepEqual(manifest.content_scripts[0].matches,[origin+'/fyehub/*']);
  assert.equal(manifest.manifest_version,3);
  assert.equal(manifest.host_permissions,undefined);
  new vm.Script(source('popup'));
});
test('origem e janela do HUB',async()=>{
  let receive;
  const sent=[], posted=[];
  const window={addEventListener:(_,fn)=>{receive=fn},postMessage:(...args)=>posted.push(args)};
  vm.runInNewContext(source('hub'),{window,location:new URL(hub.url),chrome:{runtime:{
    onMessage:{addListener(){}},sendMessage:async m=>{sent.push(m);return {...m,status:'ready'}}
  }}});
  const event={source:window,origin,data:{...request,type:'FYE_PREPARE'}};
  await receive({...event,origin:'https://example.org'});
  await receive({...event,source:{}});
  await receive(event);
  assert.equal(sent.length,1);
  assert.equal(posted[0][1],origin);
  assert.equal(JSON.stringify(posted[0][0]),'{"type":"FYE_BRIDGE","id":"demo","status":"ready","scene":1}');
});
test('confirmação única e resposta ao documento original',async()=>{
  const w=setup();
  assert.equal(await w.send(request,{...hub,frameId:1}),null);
  assert.equal((await w.send({...request,url:'http://example.org'})).status,'failed');
  assert.equal((await w.send(request)).status,'ready');
  assert.equal((await w.send(request)).status,'failed');
  const preview=await w.send({type:'preview'},popup);
  assert.equal(preview.prompt,undefined);
  assert.equal(w.count(),0);
  const confirm={...preview,type:'confirm'};
  await Promise.all([w.send(confirm,popup),w.send(confirm,popup)]);
  assert.equal(w.count(),1);
  const [[tab,msg,options]]=w.replies;
  assert.equal(tab,3);
  assert.equal(options.documentId,'doc');
  assert.equal(msg.status,'filled');
  assert.equal(msg.prompt,undefined);
});
test('expiração e host exato',async()=>{
  for (const expire of [true,false]) {
    const w=setup();
    await w.send({...request,url:expire?'https://labs.google/fx/tools/flow':'https://flow.google.com.example.org/'});
    const p=await w.send({type:'preview'},popup);
    assert.equal(p.matches,expire);
    if(expire) w.expire();
    await w.send({...p,type:'confirm'},popup);
    assert.equal(w.count(),0);
    assert.equal(w.replies[0][1].status,'failed');
  }
});
test('Flow e foco genérico, sem envio, recusa de ambiguidade e senha',()=>{
  const {ctx}=setup();
  const events=[];
  class Area {
    set value(v){events.push(v)}
    matches(s){return s.startsWith('textarea') || s===':placeholder-shown'}
    getAttribute(k){return k==='placeholder'?this.hint:null}
    closest(){return null}
    checkVisibility(){return true}
    getClientRects(){return [1]}
    focus(){}
    dispatchEvent(e){events.push(e.type)}
  }
  const el=new Area();
  el.maxLength=-1;
  el.hint='Prompt';
  const doc={activeElement:el,querySelectorAll:()=>[el,el]};
  Object.assign(ctx,{location:new URL(url),document:doc,HTMLTextAreaElement:Area,Event});
  const fill=flow=>ctx.fillPrompt('flow.google.com',flow,'teste',500);
  assert.equal(fill(true),false);
  doc.querySelectorAll=()=>[el];
  el.hint='Prompt senha';
  assert.equal(fill(false),false);
  el.hint='Prompt';
  assert.equal(fill(true),true);
  ctx.location=new URL('https://example.org/');
  assert.equal(fill(false),false);
  assert.equal(ctx.fillPrompt('example.org',false,'teste',500),true);
  assert.deepEqual(events,['teste','input','teste','input']);
});
