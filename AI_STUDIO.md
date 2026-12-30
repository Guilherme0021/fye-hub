# IVC DIGITAL AI Studio

## O defeito que originou o módulo
Toda missão da agência era gravada com `tipo = "conversa"`. Esse tipo roda com o projeto montado somente para leitura e marca "concluída" só com a resposta em texto, por isso a mininovela terminou sem nenhum arquivo.

Agora a missão em **Executar** (padrão) ou **Autônomo** vira `agency_run` ou `agency_auto`: cada missão ganha um workspace isolado próprio, com escrita, dentro das mesmas proteções do HUB. Etapa sem arquivo novo falha, e a missão só conclui depois do contrato de entrega (`hub/contracts.py`). **Planejar** continua somente texto. Nenhuma permissão de sandbox foi afrouxada; broker e runner não mudaram.

## Fluxo
1. Pedido de vídeo ou imagem abre o AI Studio. Site, sistema, pesquisa e texto seguem pela agência.
2. Os agentes escrevem `storyboard.json` (validado: formato, durações, descrição de cada cena). Ou reaproveita-se uma missão antiga: o texto é dividido em cenas localmente, sem usar IA.
3. "Criar vídeo agora" abre a fila: escolhe a plataforma, adapta o prompt, copia e abre. **A geração acontece na conta do usuário, na plataforma.** O HUB registra só "Prompt enviado".
4. O arquivo baixado é importado e conferido com FFprobe. A cena é aprovada pelo usuário.
5. "Montar vídeo final": 1080x1920, 30 fps, H.264, AAC, legenda no vídeo e em SRT. "Concluído" só depois de conferir o MP4.

## Peças
| Arquivo | Papel |
|---|---|
| `hub/studio.py` | rotas `/fyehub/api/studio`, regras, importação em pedaços de 8 MB |
| `hub/storyboard.py` | divisão do roteiro e validação do `storyboard.json` |
| `hub/studio_worker.py` | serviço `fyehub-studio`: uma montagem por vez, sem rede, até 1,2 GB de RAM |
| `hub/media_render.py` | FFmpeg: clipes em cache, mixagem, legendas, conferência |
| `hub/web/studio.js`, `bridge.js` | tela, seletor de plataformas |
| `bridge/` | extensão FYE Browser Bridge (ZIP em `hub/web/FYE-Browser-Bridge.zip`) |
| `deploy/studio.sh` | instala FFmpeg e o serviço |
| `deploy/atualiza.sh` | publica com backup; `atualiza.sh desfazer` volta |

Arquivos em `/var/lib/fyehub/productions/<id>/capitulo-01/` (briefing, roteiro, personagens, cenarios, imagens, videos, vozes, efeitos, timeline, final, manifest.json).

## Limites
5 minutos e 60 cenas por produção; vídeo até 200 MB e 1080p, áudio 40 MB, imagem 20 MB; 3 GB por usuário; para de aceitar arquivos quando sobram menos de 3 GB na VPS.

## O que é e o que não é automático
- Nenhuma plataforma tem geração automática: não há API paga e a extensão não aperta "gerar".
- Google Flow: a extensão tem adaptador próprio. O preenchimento foi testado só com páginas simuladas, não no Flow com conta.
- Demais plataformas: copiar e abrir. A extensão pode preencher se o site tiver um campo de prompt reconhecível, sem garantia.
- O custo por cena é informado pelo usuário; o HUB não enxerga créditos das plataformas. Atingido o orçamento, o envio trava.
- Tempo da legenda é proporcional ao tamanho das falas da cena. Não há transcrição do áudio.
- Na cena: corte inicial, corte seco ou escurecer, e volumes de vídeo, narração e efeitos.
- A extensão não anexa imagens: as referências (imagem inicial, final, personagens, último quadro da cena anterior) são baixadas e anexadas pelo usuário.
- Trilha musical contínua entre cenas não foi implementada; efeitos entram por cena.
- Dados de preços e APIs pesquisados, nenhum configurado: `STUDIO_PROVIDERS.md`.

## Testes
`tests/studio_api.py`, `tests/studio_ui.py 1440|390`, `tests/media_render_test.py`, `node --test tests/bridge_test.js tests/markdown_test.js`, `tests/agency_dynamic.py` no Mac. `tests/real_studio.py <agente>` na VPS, instância isolada, com IA real.

## Categorias de vídeo
Em `hub/storyboard.py` (`ESTILOS`): Novela, Vídeo dark, Terror e suspense, História bíblica, Documentário, Curiosidades, Motivacional, Infantil, Comédia, Romance, Propaganda e Tutorial, além de Livre. Cada uma define duração sugerida, instruções aos agentes, estilo em inglês no prompt e interpretação da voz. Nas narradas, o prompt de vídeo pede que ninguém fale: a voz entra na montagem. A categoria pode ser trocada depois, na produção; as cenas já escritas não mudam, só o estilo do prompt.
