# FYE HUB

Workspace self-hosted para organizar projetos, conversas, agentes de IA, tarefas, métricas e terminal em uma interface única.

## Componentes

- API e interface em `hub/` (Python/FastAPI).
- Fila, orquestração e eventos em tempo real.
- Broker e runner isolado em `broker/` e `runner/`.
- Painel administrativo em `admin/`.
- Extensão Browser Bridge opcional em `bridge/`.

## Requisitos

- Python 3.12 ou superior.
- Node.js 22 ou superior.
- Docker para executar os agentes isolados.
- Um ambiente Linux self-hosted para broker/runner.

A instalação depende de serviços, permissões e armazenamento persistente configurados pelo operador. Não execute scripts de produção de outro ambiente sem revisão. Dados e credenciais ficam fora do repositório.

## Testes locais sem provedores

Os testes mantidos em `tests/` usam dados sintéticos e/ou processos locais. Instale as dependências descritas em `hub/requirements.txt` e execute os testes diretamente. Não configure credenciais de provedores para executar a suíte padrão.

## Autenticação e uso de modelos

Cada operador é responsável por configurar autenticação e seguir as regras atuais do provedor. A autenticação padrão do Codex CLI não deve ser oferecida por um serviço comercial ou hospedado. Para uso de plano ChatGPT em uma VM própria, siga o fluxo oficialmente documentado para apps open source e self-hosted VMs. API keys são uma opção separada e podem gerar cobrança na plataforma de API.

## Licença

O código deste projeto está sob AGPL-3.0-only. As fontes incluídas têm licenças próprias listadas em `THIRD_PARTY_NOTICES.md`.
