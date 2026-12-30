# Ambiente dos agentes do FYE HUB: sem root, sem rede (só o gateway por socket Unix).
FROM node:22-bookworm-slim
RUN apt-get update && apt-get install -y --no-install-recommends git ripgrep python3 ca-certificates bubblewrap \
 && rm -rf /var/lib/apt/lists/*
RUN npm install -g --no-audit --no-fund @anthropic-ai/claude-code @openai/codex@0.178.0 && npm cache clean --force
RUN apt-get update && apt-get install -y --no-install-recommends socat && rm -rf /var/lib/apt/lists/*
COPY managed-settings.json /etc/claude-code/managed-settings.json
COPY entrada.mjs git.sh links.py /opt/fye/
RUN chmod 755 /opt/fye /opt/fye/git.sh /etc/claude-code && chmod 644 /opt/fye/entrada.mjs /opt/fye/links.py /etc/claude-code/managed-settings.json && groupadd -g 61000 agente && useradd -u 61000 -g 61000 -d /casa -M -s /bin/bash agente && mkdir -p /casa /trabalho
USER 61000:61000
WORKDIR /trabalho
ENTRYPOINT ["node", "/opt/fye/entrada.mjs"]
