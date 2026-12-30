const info = document.querySelector('p');
const button = document.querySelector('button');
const failure = 'Não foi possível preencher. Verifique o campo e prepare novamente no HUB.';
async function preview() {
  const job = await chrome.runtime.sendMessage({type:'preview'});
  if (!job) {
    info.textContent = 'Nenhum pedido ativo. Prepare um prompt no HUB.';
    return;
  }
  info.textContent = 'Destino: ' + job.host + '\nCena: ' + job.scene + '\n\n' +
    (job.matches ? 'Preencher o campo de prompt vazio?' : 'Abra a aba indicada e clique novamente na extensão.');
  if (!job.matches) return;
  button.hidden = false;
  button.onclick = async () => {
    button.hidden = true;
    try {
      const response = await chrome.runtime.sendMessage({type:'confirm', key:job.key, tab:job.tab});
      info.textContent = response?.filled ? 'Texto inserido. Confira antes de enviar.' : failure;
    } catch { info.textContent = failure; }
  };
}
preview().catch(() => { info.textContent = failure; });
