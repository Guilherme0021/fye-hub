# AI Agency e Global Intelligence

> Texto da primeira versão. O modo somente leitura, o vínculo com projeto e o limite de seis etapas não valem mais: ver `AI_STUDIO.md`.

Implementação local parcial no FYE HUB. Checkpoint Git anterior em `checkpoint/antes-ai-agency-054a280`. Não houve alteração na VPS.

## Acesso

Com os arquivos atualizados na instância de teste, o mesmo processo da API serve `/fyehub/#agency`. O worker existente consome a fila e agenda o radar. No menu selecione AI Agency. No celular abra o menu lateral. O botão Demo IVC Digital executa uma simulação local de 78 segundos. Para pesquisar, selecione um projeto com permissão de modificação e abra Lista → Espião → Global Intelligence.

A API inicializa o banco e faz limpeza de conexões ao subir. Nunca aponte um segundo processo ao banco em uso. Para testar com um banco novo e vazio, no diretório do projeto com as dependências de hub/requirements.txt instaladas e Python com scrypt, use

```sh
cd hub
export FYEHUB_DADOS="$(mktemp -d)"
python3 -m uvicorn main:app --host 127.0.0.1 --port 8021
```

Esse comando inicia somente a API. Um banco vazio não contém usuários. O provisionamento continua no admin existente. O fluxo operacional precisa também do broker, gateway, worker, Docker e contas autorizadas. Para ver a interface local sem esses serviços execute `python3 tests/agency_ui.py` na raiz com Playwright e Chromium instalados. As capturas e o vídeo são gravados em .fotos. O login e o SSE desse teste usam respostas locais. O aviso de reconexão é esperado nesse cenário.

## Escopo e operação

- Canvas 2D original com 13 perfis, dez estados, globo, atalhos de câmera, lista, minimapa ao ampliar e posições por usuário e projeto no navegador. Sem instalação de dependências gráficas. O vídeo do Instagram não estava acessível.
- Missão individual somente leitura, até seis etapas sequenciais no mesmo motor autorizado. Cada etapa pode consumir uma ou mais chamadas em caso de novas tentativas do provedor. Sem anexos, alteração de arquivos, publicação ou gastos de anúncios. O fluxo normal do chat permanece independente e pode publicar automaticamente conforme a configuração existente.
- O modo manual pausa antes da próxima especialidade. A pausa não encerra a chamada corrente. SQLite guarda respostas filtradas até 8000 caracteres por etapa. Uma etapa interrompida antes de gravar o resultado pode precisar de nova execução. A frequência das animações não interfere no worker.
- O evento agency é gravado na tabela eventos com índice, estado e nome. A tela usa SSE e reconcilia eventos da conversa. O histórico lista até 200 tarefas do usuário e a API da conversa limita os eventos a 500 por tarefa. Replay comprime intervalos e não envia tarefas. Renomear um perfil pode impedir o vínculo de uma animação antiga. Paralelismo visual, rejeição editorial e correção automática pertencem à demonstração.
- A memória é particular por usuário e projeto. Instruções individuais e memória compartilhada são enviadas como texto ao provedor escolhido. Não inserir credenciais. A filtragem de padrões conhecidos não garante remoção universal de segredos. Resultados das etapas anteriores são compartilhados dentro da missão.
- O radar usa SQLite por usuário e projeto e consulta metadados de catálogos públicos. Pesquisa da [App Store](https://developer.apple.com/library/archive/documentation/AudioVideo/Conceptual/iTuneSearchAPI/SearchExamples.html) por mercado e data de lançamento, até 100 candidatos. [GitHub Search](https://docs.github.com/en/rest/search/search) global por criação, ordenado por estrelas, até 40 candidatos. A janela de tempo filtra datas de criação ou lançamento, não mede viralização. A loja não indica país de origem. A etiqueta de categoria vem do usuário. A lista acumula descobertas e não representa todos os resultados possíveis.
- Cada pesquisa envia o termo público à fonte escolhida. Não são enviados comandos de IA ou memórias privadas aos catálogos. Limite local de 30 consultas por dia por usuário e projeto, cache de 30 minutos e deduplicação por URL, mercado e fonte. O estado da fonte reflete a última tentativa local. Os demais estados são informativos, sem sondagem de conta. O histórico conserva até 300 itens recentes além dos salvos e monitorados.
- Notas de 0 a 100 informadas manualmente com justificativa. Média ponderada com pesos que somam 100. Confiança qualitativa separada. A série de estrelas começa na primeira observação e só se atualiza quando o repositório reaparece. Alerta de aceleração para monitorados a partir de três amostras quando o aumento é de pelo menos cinco estrelas e a velocidade supera duas vezes a anterior. Não representa vendas.
- Seis horários opcionais em America/Sao_Paulo, desligados por padrão. O worker verifica a cada minuto dentro da hora configurada e usa até quatro consultas anteriores compatíveis por rodada. Não há recuperação de horários perdidos com o worker desligado. O resumo das 21h considera descobertas pontuadas no dia para Brasil, exterior e desenvolvimento. Não há evidência de viralização ou ascensão de produtos. As notificações são internas. A atualização da lista requer nova consulta ou reabertura.
- Criar versão própria prepara o prompt com a oportunidade e a equipe. A chamada ao motor só ocorre com Iniciar missão. O resultado é textual. Não inicia um projeto de produção automaticamente.

## Integrações que dependem de autorização ou desenvolvimento adicional

O [guia oficial da Meta](https://dev.meta.ai/resources/blog/build-with-muse-spark) documenta o modelo muse-spark-1.1 pela Meta Model API com chave própria. O guia anuncia US$ 1,25 de entrada e US$ 4,25 de saída por milhão de tokens como valores iniciais. Conferir [preços e limites da equipe](https://dev.meta.ai/docs/pricing-rate-limits) antes de habilitar. Não foi verificada a elegibilidade regional nem a cota da conta brasileira. A API de inferência não fornece, por si, controle do aplicativo Muse ou acesso aos dados do Instagram. Não foi confirmada API pública para controlar o aplicativo.

O [vidIQ para Muse](https://vidiq.com/muse/) usa OAuth e créditos compartilhados por ferramenta. A conexão gratuita pode gerar uso de créditos. O endereço MCP informado é https://mcp.vidiq.com/mcp. A oferta do vidIQ inclui Claude Code e Codex. Os runners isolados do HUB não têm acesso geral à rede nem autorização OAuth para esse serviço. Não foi alterado o isolamento. Não há cliente ativo Muse ou vidIQ no HUB.

Meta Ads Library, Instagram, Facebook, TikTok Shop, YouTube, Product Hunt e Reddit precisam de adaptadores e validação de produto, conta e escopos. TikTok Creative Center, Google Trends, GitHub Trending e Google Play não possuem coleta habilitada nesta versão. Telegram e WhatsApp não enviam mensagens. Nenhuma credencial foi instalada. Os estados de configuração não significam integração pronta.

## Testes

- `python3 -B tests/test_radar.py` cobre cache, separação, pesos, horários, limites e observações.
- `python3 -B tests/agency_api.py` usa FastAPI, SQLite temporário e provedor simulado. Quando o Python não contém scrypt, substitui exclusivamente a inicialização de um valor fictício durante o import no teste. Não testa senha.
- `python3 -B tests/radar_ui.py` usa Chromium, sessão sintética, SQLite na memória e busca pública de automation no GitHub. Verifica navegação, salvamento, preparação e retorno ao Centro.
- `python3 -B tests/agency_ui.py` verifica demo, lista, linha do tempo, larguras 1440 e 390, grava a demo a 4×.
- A suíte tests/tudo.sh pressupõe infraestrutura Linux em /opt e /root e contém testes de reinício e publicação. Não foi executada no Mac ou na VPS em uso.

## Pendências

Validar com contas e instância de teste autorizadas, reconexão real, troca de provedor, interrupções do processo, concorrência, desempenho e aparelhos físicos. Faltam distribuição paralela de uma missão, roteamento automático, modelos por etapa, controle fino de ferramentas, orçamentos, prioridades, criação hierárquica e edição de arquivos por especialidade. Faltam mapa de calor geográfico, comparação automática entre mercados e métricas externas verificáveis. Sem entrega em produção.
