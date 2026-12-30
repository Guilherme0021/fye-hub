# FYE Browser Bridge by IVC DIGITAL

## Instalação local no Chrome 120 ou superior

1. Extraia o ZIP em uma pasta permanente. Abra chrome://extensions e ative o modo do desenvolvedor.
2. Clique em “Carregar sem compactação” e selecione a pasta que contém manifest.json. Fixe a extensão e recarregue a aba do HUB.
3. Prepare a cena no HUB. O HUB abre o destino. Em sites genéricos, clique no campo de prompt vazio com placeholder. No Flow deixe apenas um editor de prompt vazio em https://flow.google.com (o endereço antigo labs.google/fx/tools/flow redireciona para lá).
4. Em até 90 segundos clique na extensão, confira o host e a cena e confirme. Revise o texto no site. O envio fica a seu cargo. Se falhar, prepare novamente. Para desistir, aguarde a expiração.

## Integração

Na janela principal de https://send.investimentocerto.online/fyehub/* registre o ouvinte antes do pedido.

```js
window.addEventListener('message', e => {
  if (e.source !== window || e.origin !== location.origin ||
      e.data?.type !== 'FYE_BRIDGE' || e.data.id !== 'exemplo-1') return;
  // Atualize a interface conforme e.data.status e e.data.scene.
});
window.postMessage({type:'FYE_PREPARE', id:'exemplo-1', prompt:'Um jardim ao amanhecer',
  url:'https://flow.google.com/', scene:1}, location.origin);
```

Resposta {type:"FYE_BRIDGE",id,status,scene}. ready indica reserva, filled indica inserção local e failed indica recusa, falha ou expiração. Use IDs distintos. ID e cena aceitam inteiros seguros ou 1 a 100 letras, números, espaços e ._:- . Prompt de até 12000 unidades UTF-16. Remetentes e identificadores inválidos são ignorados. Um pedido ativo por sessão do navegador. Recarregar o HUB perde o vínculo de resposta. O alarme de limpeza pode atrasar durante suspensão, mas o prazo é conferido no uso.

Use apenas texto público e URL HTTPS sem credenciais. O destino genérico corresponde ao host e porta, qualquer caminho. Não use sites não confiáveis. Scripts do HUB podem ver e simular mensagens. O destino poderá processar o texto ao receber o evento de edição. As respostas servem apenas à interface. A extensão não consulta cookies, não faz requisições e não lê valores para exportação. Usa storage.session e alarms para expirar o pedido, activeTab e scripting para preencher após confirmação. Apenas o quadro principal é atendido. Campos sem identificação clara, editores personalizados e páginas localizadas do Flow podem ser recusados.
