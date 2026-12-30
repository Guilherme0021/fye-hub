const originHub = 'https://send.investimentocerto.online';
function publish({id, scene, status}) {
  if (location.origin === originHub && location.pathname.startsWith('/fyehub/'))
    window.postMessage({type: 'FYE_BRIDGE', id, status, scene}, originHub);
}
window.addEventListener('message', async event => {
  if (event.source !== window || event.origin !== originHub ||
      location.origin !== originHub || !location.pathname.startsWith('/fyehub/') ||
      event.data?.type !== 'FYE_PREPARE') return;
  const {id, prompt, url, scene} = event.data;
  try {
    const reply = await chrome.runtime.sendMessage({type:'prepare', id, prompt, url, scene});
    if (reply?.status) publish(reply);
  } catch { /* A extensão foi recarregada. */ }
});
chrome.runtime.onMessage.addListener((message, sender) => {
  if (sender.id === chrome.runtime.id && !sender.tab &&
      ['filled','failed'].includes(message?.status)) publish(message);
});
