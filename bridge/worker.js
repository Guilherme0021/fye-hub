importScripts('fill.js');
const hub = 'https://send.investimentocerto.online';
const session = chrome.storage.session;
const result = ({id, scene}, status) => ({id, scene, status});
const validKey = key => Number.isSafeInteger(key) ||
  (typeof key === 'string' && /^[\p{L}\p{N} ._:-]{1,100}$/u.test(key));
function target(raw) {
  if (typeof raw !== 'string' || !/^https:\/\//i.test(raw) || /[\s\\]/.test(raw)) return null;
  try {
    const u = new URL(raw);
    if (u.username || u.password || u.origin === hub) return null;
    if (u.hostname === 'labs.google') { // O endereço antigo do Flow redireciona para flow.google.com.
      if (u.port || !/^\/fx\/tools\/flow(?:\/|$)/.test(u.pathname)) return null;
      return {host:'flow.google.com', flow:true};
    }
    return {host:u.host, flow:u.host === 'flow.google.com'};
  } catch { return null; }
}
async function notify(job, status) {
  await chrome.tabs.sendMessage(job.tab, result(job, status),
    {documentId:job.documentId}).catch(() => {});
}
async function handle(m, sender) {
  if (sender.id !== chrome.runtime.id) return;
  let {job} = await session.get('job');
  if (job && job.expires <= Date.now()) {
    await session.remove('job');
    await notify(job, 'failed');
    job = null;
  }
  if (m.type === 'prepare') {
    if (sender.origin !== hub || !sender.url?.startsWith(hub + '/fyehub/') ||
        sender.frameId !== 0 || !sender.documentId || !sender.tab ||
        !validKey(m.id) || !validKey(m.scene)) return;
    const destination = target(m.url);
    if (!destination || typeof m.prompt !== 'string' || !m.prompt.trim() ||
        m.prompt.length > 12000 || job) return result(m, 'failed');
    const expires = Date.now() + 90000;
    await chrome.alarms.create('expiry', {when:expires});
    await session.set({job:{...destination, expires, id:m.id, scene:m.scene,
      prompt:m.prompt, tab:sender.tab.id, documentId:sender.documentId, key:crypto.randomUUID()}});
    return result(m, 'ready');
  }
  if (sender.url !== chrome.runtime.getURL('popup.html') || !job) return;
  const [tab] = await chrome.tabs.query({active:true,currentWindow:true});
  const matches = tab && target(tab.url)?.host === job.host;
  if (m.type === 'preview')
    return {host:job.host, scene:job.scene, key:job.key, tab:tab?.id, matches};
  if (m.type !== 'confirm' || m.key !== job.key) return;
  await session.remove('job');
  let filled = false;
  try {
    if (matches && tab.id === m.tab) {
      const [response] = await chrome.scripting.executeScript({
        target:{tabId:tab.id}, func:fillPrompt,
        args:[job.host, job.flow, job.prompt, job.expires]
      });
      filled = response.result === true;
    }
  } catch { /* A guia mudou ou o navegador bloqueou o acesso. */ }
  await notify(job, filled ? 'filled' : 'failed');
  return {filled};
}

// Serialize preparation, expiration and one-shot confirmation.
let queue = Promise.resolve();
function enqueue(message, sender) {
  queue = queue.then(() => handle(message, sender)).catch(() => null);
  return queue;
}
chrome.runtime.onMessage.addListener((m, sender, reply) => {
  enqueue(m, sender).then(value => reply(value ?? null));
  return true;
});
chrome.alarms.onAlarm.addListener(alarm => {
  if (alarm.name === 'expiry') enqueue({}, {id:chrome.runtime.id});
});
