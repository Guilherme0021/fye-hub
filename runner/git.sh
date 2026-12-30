#!/bin/bash
# Operações Git predefinidas; sempre dentro do contêiner, pois o repositório é conteúdo não confiável.
set -euo pipefail
export GIT_CONFIG_GLOBAL=/dev/null GIT_CONFIG_NOSYSTEM=1 GIT_TERMINAL_PROMPT=0 HOME=/tmp
g() { git -c core.hooksPath=/dev/null -c core.fsmonitor=false -c user.name="${AUTOR:-FYE HUB}" -c user.email=fyehub@localhost -c safe.directory='*' -c commit.gpgsign=false "$@"; }
salva() { g add -A; g diff --cached --quiet || g commit -q -m "${MSG:-Alterações}"; }
case "$1" in
  iniciar) cd /repo; [ -d .git ] || g init -q -b main; printf '%s\n' node_modules/ vendor/ '.env*' '!.env.example' '*.log' '*.key' '*.pem' >> .git/info/exclude
           salva; g rev-parse -q --verify HEAD >/dev/null || g commit -q --allow-empty -m "Início"; g rev-parse HEAD ;;
  # cópia direta dos objetos: recomprimir o histórico inteiro a cada tarefa levava mais de um minuto em projetos com mídia
  clonar)  g clone -q --local --no-hardlinks /repo /trabalho; cd /trabalho; cp /repo/.git/info/exclude .git/info/exclude; g rev-parse HEAD ;;
  salvar)  cd /trabalho; salva; g rev-parse HEAD ;;
  juntar)  cd /trabalho; g fetch -q /outro HEAD
           if g merge -q --no-edit FETCH_HEAD >&2; then echo "OK $(g rev-parse HEAD)"; else echo CONFLITO; g diff --name-only --diff-filter=U; fi ;;
  marcas)  cd /trabalho; if g diff --name-only --diff-filter=U | grep -q . && g grep -nE '^(<{7}|>{7}) ' -- . ; then exit 3; fi; salva; g rev-parse HEAD ;;
  arquivos) cd /trabalho; g diff --name-status "$2" HEAD ;;
  diff)    cd /trabalho; g diff --stat -p "$2" HEAD | head -c 400000 ;;
  aceitar) cd /repo; g fetch -q /outro HEAD
           # o main pode ter avançado por outra tarefa: só entra se for continuação dele
           g merge-base --is-ancestor HEAD FETCH_HEAD || { echo "o projeto mudou desde o início da tarefa" >&2; exit 4; }
           g reset -q --hard FETCH_HEAD; g rev-parse HEAD ;;
  exportar) cd /origem; g archive "$2" | tar -x -C /saida --no-same-owner; find /saida -type l -delete; echo ok ;;
  testar)  cd /trabalho; feito=0
           if [ -f package.json ]; then
             export npm_config_registry=http://127.0.0.1:8787/npm/ npm_config_cache=/tmp/npm
             if [ -f package-lock.json ]; then npm ci --no-audit --no-fund; else npm install --no-audit --no-fund --no-package-lock; fi
             for s in build test; do if node -e "process.exit(require('./package.json').scripts?.['$s']?0:1)"; then echo "▶ npm run $s"; CI=1 npm run "$s"; feito=1; fi; done
           fi
           while IFS= read -r f; do echo "▶ sintaxe $f"; case "$f" in *.py) python3 -c 'import ast,sys;ast.parse(open(sys.argv[1]).read())' "$f";; *) node --check "$f";; esac; feito=1
           done < <(g ls-files '*.js' '*.mjs' '*.py' | head -200)
           while IFS= read -r f; do echo "▶ json $f"; node -e 'JSON.parse(require("fs").readFileSync(process.argv[1]))' "$f"; feito=1; done < <(g ls-files 'package.json' '*/package.json')
           n=$(g ls-files '*.html' | wc -l); [ "$n" = 0 ] || { python3 /opt/fye/links.py; feito=1; }
           [ $feito = 1 ] || { echo "SEM TESTES: nada verificável neste projeto"; exit 5; } ;;
  *) exit 64 ;;
esac
