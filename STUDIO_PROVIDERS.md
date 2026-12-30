# FYE Hub — referência de provedores do Studio

Consulta documental em 25/12/2026 · checkpoint `294cbed` · preços em USD.

O [manifesto do Hub](hub/requirements.txt) não comprova versões implantadas desses produtos. Região de execução, residência dos dados, SDKs instalados, planos, cotas efetivas e acesso da conta brasileira permanecem **sem confirmação**. Os IDs abaixo identificam contratos públicos. Nenhum serviço foi configurado ou chamado.

Os campos destacados são uma seleção para avaliar cada operação. Geração, síntese e consulta por ID não usam paginação. Listagens ficam fora do escopo. Em operações assíncronas, guardar o ID e consultar o resultado antes de repetir uma criação com resposta incerta. Os preços unitários não incluem conversão cambial, impostos ou armazenamento.

## OpenAI · API pública v1

Base `https://api.openai.com`, autenticação Bearer. Consultar [mudanças](https://developers.openai.com/api/docs/changelog) e [erros](https://developers.openai.com/api/docs/guides/error-codes). Em 401, verificar acesso. Em 429, distinguir frequência de saldo ou teto de gastos antes de tentar novamente.

| Operação e acesso | Entrada e saída | Limite e custo de referência |
|---|---|---|
| [Images](https://developers.openai.com/api/docs/guides/image-generation) · `POST /v1/images/generations` | JSON com `model` explícito e `prompt` textual. [Referência](https://developers.openai.com/api/reference/resources/images/methods/generate) inclui `gpt-image-2.6-sunburst`, `output_format` PNG por padrão, JPEG ou WebP. | Até 32.000 caracteres no prompt. [Standard](https://developers.openai.com/api/docs/pricing) cobra US$ 8 de entrada e US$ 30 de saída por milhão de tokens de **imagem** nesse modelo. Texto e quantidade de tokens alteram o total. |
| [TTS](https://developers.openai.com/api/docs/guides/text-to-speech) · `POST /v1/audio/speech` | JSON com `model`, `voice`, `input`. [Áudio binário](https://developers.openai.com/api/reference/resources/audio/subresources/speech/methods/create) em MP3 por padrão, também Opus ou AAC via `response_format`. | 4.096 caracteres por entrada. [tts-1](https://developers.openai.com/api/docs/models/tts-1) custa US$ 15 por milhão de caracteres. |
| [Whisper](https://developers.openai.com/api/docs/guides/speech-to-text) · `POST /v1/audio/transcriptions` | Multipart com `file` e `model=whisper-1`. Aceita MP3, MP4, WAV e WebM, entre outros. Transcrição em JSON ou texto e legendas SRT/VTT via `response_format`. | Até 25 MB. [whisper-1](https://developers.openai.com/api/docs/models/whisper-1) custa US$ 0,006/min. |

**Compatibilidade temporária.** Os guias de [síntese](https://developers.openai.com/api/docs/guides/text-to-speech) e [transcrição](https://developers.openai.com/api/docs/guides/speech-to-text) anunciam desligamento de `tts-1`, `tts-1-hd` e `gpt-4o-mini-tts` em 06/01/2027 e de `whisper-1` em 26/02/2027. Para novos fluxos, avaliar Realtime e `gpt-transcribe` com contratos e preços próprios.

## Google · separar Gemini API de Google Cloud

- **Imagen.** O [guia da Gemini API](https://ai.google.dev/gemini-api/docs/imagen) informa encerramento dos modelos Imagen nessa API e orienta migrar para Nano Banana. Não há preço ou rota ativa de Imagen a recomendar nessa superfície. Disponibilidade independente no Cloud não verificada.
- **Nano Banana 3.** [Exemplo REST](https://ai.google.dev/gemini-api/docs/image-generation) com `POST https://generativelanguage.googleapis.com/v1beta/interactions`, cabeçalhos `x-goog-api-key` e `Api-Revision: 2026-05-20`, JSON com `model=gemini-nano-banana-3` e `input` em partes de texto ou imagem. Ler as partes de imagem da resposta. [Preço Standard](https://ai.google.dev/gemini-api/docs/pricing#gemini-nano-banana-3) equivalente por imagem de saída de 1K, 2K, 4K e 8K, respectivamente, US$ 0,0336, 0,0504, 0,113 e 0,3402. Entrada e texto gerado à parte. Ver [mudanças](https://ai.google.dev/gemini-api/docs/changelog) e [diagnóstico](https://ai.google.dev/gemini-api/docs/troubleshooting).
- **Veo 3.1.** As [prévias da Gemini API](https://ai.google.dev/gemini-api/docs/video) encerraram em 22/10/2026. No [Google Cloud](https://docs.cloud.google.com/gemini-enterprise-agent-platform/models/veo/3-1-generate), `veo-3.1-generate-001` oferece 4, 6 ou 8 s, até quatro vídeos por prompt, 16:9 ou 9:16 e saída 720p, 1080p ou 4K. Com imagens de referência, apenas 8 s. O [exemplo regional](https://docs.cloud.google.com/gemini/platform/models/video/generate-videos-from-first-and-last-frames) usa OAuth Bearer em `us-central1-aiplatform.googleapis.com` e caminho `/v1/projects/{project}/locations/us-central1/publishers/google/models/{model}`. Acrescentar `:predictLongRunning` para POST com `instances` e `parameters` ou `:fetchPredictOperation` para POST com `operationName`. Região ilustrativa. A [tabela Cloud](https://cloud.google.com/vertex-ai/generative-ai/pricing) diferencia variantes, resolução e áudio. Unidade de cobrança do SKU pretendido pendente de validação.
- **Cloud Text-to-Speech v1.** [POST https://texttospeech.googleapis.com/v1/text:synthesize](https://cloud.google.com/text-to-speech/docs/reference/rest/v1/text/synthesize), OAuth 2.0 com escopo `https://www.googleapis.com/auth/cloud-platform`. JSON com `input` (texto ou SSML), `voice` e `audioConfig.audioEncoding`. Retorna `audioContent` em base64, inclusive [LINEAR16 com cabeçalho WAV ou OGG_OPUS](https://docs.cloud.google.com/text-to-speech/docs/reference/rest/v1/AudioEncoding). [Limite síncrono](https://cloud.google.com/text-to-speech/docs/release-notes) de 5.000 bytes por requisição. Contar bytes UTF-8, especialmente em português. [Standard](https://cloud.google.com/text-to-speech/pricing) tem faixa gratuita de 4 milhões de caracteres mensais e US$ 4 por milhão adicional. [Taxa de amostragem incompatível](https://cloud.google.com/text-to-speech/docs/reference/rest/v1/AudioConfig) pode invalidar o pedido.

## Vídeo e voz de terceiros

### Runway Dev e Kling

[API Runway](https://docs.dev.runwayml.com/api/) com Bearer e `X-Runway-Version: 2024-11-06`. Criar por `POST /v1/text_to_video`, selecionando `model`, `promptText`, `ratio` e `duration` conforme o modelo. Consultar `GET /v1/tasks/{id}` antes de consumir o vídeo. O [changelog](https://docs.dev.runwayml.com/changelog/) registra vídeo 720p com áudio de 4 a 30 s para Muse Video 2. Não transferir esses limites para Kling.

[Preços Runway Dev](https://docs.dev.runwayml.com/guides/pricing/) a US$ 0,01 por crédito. `muse_video_2` custa 8 créditos/s. `kling3.0_standard` custa 9 créditos/s sem áudio ou 13 com áudio. Dez segundos nessa variante Kling equivalem a US$ 0,90 ou US$ 1,30, respectivamente.

**Kling direto.** O [portal oficial](https://app.klingai.com/llms.txt) confirma geração de vídeo. O acesso automatizado à documentação do domínio principal foi bloqueado. Faltam contrato REST, versão, região, assinatura, limites, formatos, preços, erros e changelog diretos. Os valores acima valem exclusivamente para Runway.

### Luma

- [Agents API](https://docs.agents.lumalabs.ai/guides/videos/generation/) com Bearer. `POST https://agents.lumalabs.ai/v1/generations` com `model=ray-3.2`, `type=video` e `prompt`. Consultar [GET /v1/generations/{id}](https://docs.agents.lumalabs.ai/agents/generations/) e recuperar `output[].url` após conclusão.
- [Preços por geração](https://docs.agents.lumalabs.ai/guides/pricing/) para 720p SDR de 5 ou 10 s são 100 ou 300 créditos. HDR aceita 720p ou 1080p por 5 s. Pedidos HDR de 10 s são rejeitados. Exportação EXR opcional acompanha o MP4 em HDR. Conversão em dólares depende do contrato.
- [Dream Machine v1](https://docs.lumalabs.ai/docs/video-generation) usa outra rota, `POST https://api.lumalabs.ai/dream-machine/v1/generations`, Bearer e campos `model`, `prompt`, `resolution`, `duration`. Exemplo Ray 2 em 720p por 5 s. [Limites Build](https://docs.lumalabs.ai/docs/rate-limits) para Ray de 10 simultâneas e 20 criações/min valem nesse produto. [Histórico Dream Machine](https://docs.lumalabs.ai/changelog). Cota Agents não confirmada.

### ElevenLabs

[POST https://api.elevenlabs.io/v1/text-to-speech/{voice_id}](https://elevenlabs.io/docs/api-reference/text-to-speech/convert) com `xi-api-key` para acesso autenticado. Enviar `text` e selecionar `model_id` no JSON. A query `output_format` usa `mp3_44100_128` por padrão, MP3 a 44,1 kHz e 128 kb/s. [Eleven v4](https://elevenlabs.io/docs/models) admite 100.000 caracteres e a [tabela ElevenAPI](https://elevenlabs.io/pricing/api) indica US$ 0,08 por mil caracteres. Conferir direitos sobre a voz, concorrência do plano e [mudanças](https://elevenlabs.io/docs/changelog) antes da adoção.

## Execução local e renderização

Região determinada pelo host. Para CLI e bibliotecas locais, autenticação HTTP e paginação não se aplicam. Orçar CPU/GPU, memória, disco e duração do render separadamente das licenças. Nenhum benchmark local foi executado.

| Ferramenta | Operação, formatos e limites | Custos e mudanças |
|---|---|---|
| ComfyUI + Stable Diffusion | [Servidor local](https://docs.comfy.org/development/comfyui-server/comms_routes) recebe grafo em `POST /prompt`. Validação retorna `prompt_id` e posição ou `error` e `node_errors`. Consultar `GET /history/{prompt_id}` e `GET /view` para imagem. Formato salvo, resolução e VRAM dependem dos nós e pesos. Autenticação externa não verificada. | [SD 3.5 Large](https://huggingface.co/stabilityai/stable-diffusion-3.5-large) tem termos próprios. [Stability](https://stability.ai/license) oferece licença comunitária abaixo de US$ 1 milhão de receita anual, sujeita aos termos. Verificar enquadramento como provedor de API e caso limítrofe. [Versões ComfyUI](https://github.com/Comfy-Org/ComfyUI/releases). |
| Remotion | [CLI](https://www.remotion.dev/docs/cli/render) `npx remotion render <entrada> <composição> <saída>`. [H.264 padrão, MP4, WebM com VP9 ou ProRes](https://www.remotion.dev/docs/encoding). Validar combinação de codec e contêiner. | [Gratuito para indivíduos e empresas de até três pessoas](https://www.remotion.dev/pricing), conforme elegibilidade. Avaliar licença de automação para produto comercial. [Versões](https://github.com/remotion-dev/remotion/releases). |
| FFmpeg | [CLI](https://ffmpeg.org/ffmpeg.html) `ffmpeg -i entrada.mp4 saida.avi`. Conferir `-formats` e `-encoders` no binário alvo. Falta de encoder impede a conversão pretendida. | [LGPL ou GPL conforme compilação](https://ffmpeg.org/legal.html). Direitos de codecs e redistribuição exigem revisão própria. [Releases](https://ffmpeg.org/download.html). |
| MoviePy | [Python v2](https://zulko.github.io/moviepy/getting_started/quick_presentation.html) usa `VideoFileClip`, `subclipped(início, fim)` em segundos e `write_videofile` para exportar MP4. Conferir FFmpeg e compatibilidade de código v1. | [MIT](https://github.com/Zulko/moviepy). [Notas v2.2.1](https://github.com/Zulko/moviepy/releases). |
| Manim Community | [CLI](https://docs.manim.community/en/stable/tutorials/quickstart.html) `manim -ql cena.py Cena` para prévia. [Configuração](https://docs.manim.community/en/stable/guides/configuration.html) controla qualidade e saída, por exemplo MP4. Verificar dependências de TeX nas cenas matemáticas. | [MIT](https://github.com/ManimCommunity/manim). [Histórico da documentação v0.22.1](https://docs.manim.community/en/stable/changelog.html). |

## Lacunas antes de uma integração

Confirmar permissões mínimas, host efetivo, cotas por modelo, retenção, códigos e corpos de erro específicos de cada operação onde ausentes. Validar limites de duração, formatos finais, expiração de URLs e cobrança de tarefas interrompidas com o plano escolhido. A pesquisa não testou chamadas, downloads, renderização ou faturamento.
