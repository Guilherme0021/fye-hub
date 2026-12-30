#!/usr/bin/python3
"""Provisionador do FYE HUB: único componente privilegiado. Aceita só operações fixas, com parâmetros validados,
e só do usuário do HUB (SO_PEERCRED). Nunca recebe comandos, argumentos do Docker ou caminhos livres."""
import filecmp, hashlib, http.client, json, os, pathlib, pwd, re, shutil, socket, socketserver, stat, struct, subprocess, sys, tarfile, tempfile, threading, time, urllib.error, urllib.parse, urllib.request

DADOS = pathlib.Path(os.environ.get("FYEHUB_DADOS", "/var/lib/fyehub"))
ESTADO = pathlib.Path(os.environ.get("FYEHUB_ESTADO", "/var/lib/fyehub-broker"))
BACKUPS = pathlib.Path(os.environ.get("FYEHUB_BACKUPS", "/var/backups/fyehub"))
SOCK, GW = os.environ.get("FYEHUB_SOCK", "/run/fyehub-broker/broker.sock"), os.environ.get("FYEHUB_GW", "/run/fyehub-gw")
IMAGEM = os.environ.get("FYEHUB_IMAGEM", "fyehub/runner:2")
ROTULO = "fyehub=" + str(DADOS).strip("/").replace("/", "-")   # separa instâncias (produção e testes)
HUB = pwd.getpwnam("fyehub")
AG = 61000
# Perfil AppArmor que permite à CLI criar o segundo sandbox dentro do contêiner. Só o root define; sem ele nenhum agente executa.
PERFIL = re.fullmatch(r"[a-z-]{3,30}|", os.environ.get("FYEHUB_PERFIL", ""))[0]
SIMULA = os.environ.get("FYEHUB_SIMULA") == "1"   # só na instância de testes
SECCOMP = pathlib.Path(__file__).resolve().parent.parent / "runner/perfis/agente.json"
FERR = [(SECCOMP.parent.parent / x, "/opt/fye/" + x, True) for x in ("git.sh", "links.py", "codex.mjs")]   # a versão instalada vale sobre a da imagem, sem precisar refazê-la
ID = re.compile(r"[a-z0-9]{8,32}\Z")
AGID = re.compile(r"[a-z0-9][a-z0-9-]{1,40}\Z")
SHA = re.compile(r"[0-9a-f]{40}\Z")
MODELO = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,80}\Z")
DOM = re.compile(r"(?=.{4,190}\Z)([a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,24}\Z")
PROIBIDOS = {"send.investimentocerto.online", "ivchub.online", "www.ivchub.online", "send.ivchub.online", "fye.ivchub.online", "numeros.ivchub.online"}
EXCLUI = [".env*", ".git", "node_modules", "vendor", "storage", "logs", "*.log", "*.sql", "*.sql.gz", "*.key", "*.pem", "*.p12", "*.sqlite*", "*.db",
          "*.zip", "*.tar*", "*.gz", "*.bak*", "auth.json", ".ssh", ".aws", ".credentials*", "id_rsa*", "wp-config.php"]
LIVRE_MIN = 3 * 2**30
INICIO, MUDO = 60, "o agente parou de responder"   # segundos para o primeiro sinal da CLI
_projetos, _g, _pedido = {}, threading.Lock(), threading.local()


class Erro(Exception):
    pass


def v(rx, x):
    if not isinstance(x, str) or not rx.match(x):
        raise Erro("parâmetro inválido")
    return x


def trava(p):
    with _g:
        return _projetos.setdefault(p, threading.Lock())


def ws(p):
    return DADOS / "ws" / v(ID, p)


def pasta(p, dono=AG):
    """Cria pasta gravável pelo agente e legível pelo HUB; os pais pertencem ao root e não são graváveis pelo agente."""
    for x in reversed(p.relative_to(DADOS).parents):
        if str(x) != ".":
            (DADOS / x).mkdir(mode=0o750, exist_ok=True); os.chown(DADOS / x, 0, HUB.pw_gid)
    p.mkdir(mode=0o2770, exist_ok=True); os.chown(p, dono, HUB.pw_gid); os.chmod(p, 0o2770)
    return p


def livre(extra=0):
    """Reserva mínima da VPS, contando o que a operação ainda vai gravar (bytes)."""
    if shutil.disk_usage(DADOS).free - extra < LIVRE_MIN:
        raise Erro("VPS com pouco espaço em disco; tarefa não iniciada")


def docker(nome, montagens, cmd, cpu=1.0, mem=1024, gw=False, env=()):
    a = ["docker", "run", "--rm", "-i", "--name", nome, "--label", ROTULO, "--network", "none", "--read-only", "--cap-drop", "ALL",
         "--security-opt", "no-new-privileges", "--user", f"{AG}:{HUB.pw_gid}", "--pids-limit", "256", "--cpus", str(cpu), "--cpu-shares", "256",
         "--memory", f"{mem}m", "--memory-swap", f"{mem}m", "--ulimit", "fsize=209715200", "--ulimit", "core=0", "--ulimit", "nofile=4096",
         "--tmpfs", "/tmp:rw,nosuid,nodev,size=400m,mode=1777", "--log-driver", "none", "--oom-score-adj", "600"]
    if getattr(_pedido, "tarefa", None):   # interromper a tarefa alcança também a preparação e os testes
        a += ["--label", f"fyehub.tarefa={_pedido.tarefa}"]
    if gw:
        a += ["--mount", f"type=bind,src={GW},dst=/run/gw,readonly"]
    for src, dst, ro in [*montagens, *FERR]:
        a += ["--mount", f"type=bind,src={src},dst={dst}" + (",readonly" if ro else "")]
    for k in env:
        a += ["-e", k]
    return a + [IMAGEM] + cmd


def roda(nome, montagens, cmd, tempo=300, env=None, gw=False, ok=(0,), cpu=1.0):
    e = dict(os.environ, **(env or {}))
    try:
        r = subprocess.run(docker(nome, montagens, cmd, cpu, env=list(env or {}), gw=gw), stdin=subprocess.DEVNULL, capture_output=True, text=True, errors="replace", timeout=tempo, env=e)
    except subprocess.TimeoutExpired:
        subprocess.run(["docker", "kill", nome], capture_output=True)
        raise Erro("tempo esgotado")
    if ok and r.returncode not in ok:
        raise Erro((r.stderr or r.stdout).strip()[-1500:] or f"falha {r.returncode}")
    return r


def tam(p):
    return int(subprocess.run(["du", "-sm", str(p)], capture_output=True, text=True).stdout.split()[0])


def uso(p):
    """MB por área do projeto. Uma só passada do du: arquivos compartilhados entre prévias contam uma vez."""
    r = {"mb": 0, "repo": 0, "previa": 0, "t": 0}
    if p.exists():
        for l in subprocess.run(["du", "-m", "-d1", str(p)], capture_output=True, text=True).stdout.splitlines():
            n, c = l.split("\t", 1); k = "mb" if c == str(p) else pathlib.Path(c).name
            if k in r: r[k] = int(n)
    return r


GIT = ["/opt/fye/git.sh"]
_n = iter(range(10**12))
nome = lambda t: f"fyehub-{t}-{os.getpid()}-{next(_n)}"


# ------------------------------------------------------------------ operações
def op_criar(q, _):
    livre(); p = ws(q["projeto"])
    if (p / "repo").exists():
        raise Erro("projeto já existe")
    r = pasta(p / "repo")
    return {"commit": roda(nome("ini"), [(r, "/repo", False)], GIT + ["iniciar"]).stdout.strip()}


def destinos():
    try:
        return json.loads((ESTADO / "destinos.json").read_text())
    except FileNotFoundError:
        return {}


def grava_destino(p, d):
    with _g:
        x = destinos(); x[p] = d
        t = ESTADO / "destinos.tmp"; t.write_text(json.dumps(x, indent=1)); os.replace(t, ESTADO / "destinos.json")


def valida_dir(d):
    r = pathlib.Path(os.path.realpath(d))
    m = r.parts
    if len(m) < 5 or m[1] != "home" or m[3] != "htdocs" or m[4] in PROIBIDOS:
        raise Erro("diretório fora da área de sites permitida")
    u = pwd.getpwnam(m[2])
    if u.pw_uid < 1000 or not r.is_dir() or r.stat().st_uid != u.pw_uid:
        raise Erro("o diretório não pertence ao usuário do site")
    return r, u.pw_name


def op_sites(q, _):
    out = []
    for h in sorted(pathlib.Path("/home").iterdir()):
        for d in sorted((h / "htdocs").glob("*")) if h.is_dir() and not h.is_symlink() else []:
            if d.is_dir() and not d.is_symlink() and d.name not in PROIBIDOS:
                filhos = [str(x) for x in sorted(d.iterdir()) if x.is_dir() and not x.is_symlink() and not x.name.startswith(".")][:20]
                tec = "Laravel/PHP" if any((pathlib.Path(x) / "artisan").exists() for x in [str(d)] + filhos) else ""
                out.append({"dominio": d.name, "dir": str(d), "pastas": filhos, "tecnologia": tec})
    return {"sites": out}


def op_importar(q, _):
    livre(); r, u = valida_dir(q["dir"]); p = ws(q["projeto"])
    if (p / "repo").exists():
        raise Erro("projeto já existe")
    ex = [f"--exclude={e}" for e in EXCLUI]
    s = subprocess.run(["runuser", "-u", u, "--", "du", "-sm", *ex, str(r)], capture_output=True, text=True).stdout.split()
    if not s or int(s[0]) > 300:
        raise Erro("projeto maior que 300 MB depois das exclusões; escolha uma pasta menor")
    repo = pasta(p / "repo")
    a = subprocess.Popen(["runuser", "-u", u, "--", "tar", "-C", str(r), *ex, "-cf", "-", "."], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    b = subprocess.run(docker(nome("imp"), [(repo, "/repo", False)], ["tar", "-x", "-C", "/repo", "--no-same-owner", "--no-same-permissions"]), stdin=a.stdout, capture_output=True)
    a.stdout.close(); a.wait()
    if b.returncode:
        raise Erro("falha ao copiar o projeto: " + b.stderr.decode("utf-8", "replace")[-300:])
    c = roda(nome("ini"), [(repo, "/repo", False)], GIT + ["iniciar"]).stdout.strip()
    grava_destino(q["projeto"], {"dir": str(r), "usuario": u, "versao": c})
    return {"commit": c}


def area(q):
    t, papel = v(ID, q["tarefa"]), q["papel"]
    if papel not in ("a", "b", "i"):
        raise Erro("papel inválido")
    return ws(q["projeto"]) / "t" / t / papel


def op_clonar(q, _):
    p = ws(q["projeto"]); area(q); x = uso(p); cota = int(q["cota_mb"])
    if x["mb"] + x["repo"] > cota:
        raise Erro(f"limite de armazenamento do projeto: usa {x['mb']} MB, a cópia de trabalho precisa de mais {x['repo']} MB e a cota é de {cota} MB")
    livre(x["repo"] * 2**20); d = pasta(area(q))
    with trava(q["projeto"]):
        try: return {"commit": roda(nome("cl"), [(p / "repo", "/repo", True), (d, "/trabalho", False)], GIT + ["clonar"], tempo=120, cpu=2.0).stdout.strip()}
        except Erro: shutil.rmtree(d, ignore_errors=True); raise   # não deixa cópia pela metade: a nova tentativa começa limpa


def op_salvar(q, _):
    e = {"MSG": str(q.get("msg", "Alterações"))[:200], "AUTOR": re.sub(r"[^\w .-]", "", str(q.get("autor", "FYE")))[:40] or "FYE"}
    return {"commit": roda(nome("sv"), [(area(q), "/trabalho", False)], GIT + ["salvar"], env=e).stdout.strip()}


def op_juntar(q, _):
    o = area({**q, "papel": q["de"]})
    s = roda(nome("jt"), [(area(q), "/trabalho", False), (o, "/outro", True)], GIT + ["juntar"]).stdout.strip().splitlines()
    return {"ok": s[0].startswith("OK"), "commit": s[0][3:] if s[0].startswith("OK") else None, "conflitos": s[1:] if s[0] == "CONFLITO" else []}


def op_marcas(q, _):
    r = roda(nome("mc"), [(area(q), "/trabalho", False)], GIT + ["marcas"], ok=(0, 3))
    return {"ok": r.returncode == 0, "commit": r.stdout.strip() if r.returncode == 0 else None}


def op_arquivos(q, _):
    return {"arquivos": roda(nome("aq"), [(area(q), "/trabalho", True)], GIT + ["arquivos", v(SHA, q["base"])]).stdout.splitlines()[:2000]}


def op_diff(q, _):
    if not area(q).exists():   # área já liberada: o que entrou no projeto está no repositório dele
        c = 'git -c safe.directory="*" -c core.fsmonitor=false -C /repo diff --no-ext-diff --no-textconv --stat -p "$1" "$2" | head -c 400000'
        return {"diff": roda(nome("df"), [(ws(q["projeto"]) / "repo", "/repo", True)], ["bash", "-o", "pipefail", "-c", c, "diff", v(SHA, q["base"]), v(SHA, q["final"])], ok=(0, 141)).stdout}
    return {"diff": roda(nome("df"), [(area(q), "/trabalho", True)], GIT + ["diff", v(SHA, q["base"])]).stdout}


def op_testar(q, _):
    r = roda(nome("ts-" + q["tarefa"][:12]), [(area(q), "/trabalho", False)], GIT + ["testar"], tempo=420, gw=True, ok=None)
    return {"ok": r.returncode == 0, "sem_testes": r.returncode == 5, "saida": (r.stdout + "\n" + r.stderr)[-6000:]}


def op_aceitar(q, _):
    with trava(q["projeto"]):
        return {"commit": roda(nome("ac"), [(ws(q["projeto"]) / "repo", "/repo", False), (area(q), "/outro", True)], GIT + ["aceitar"]).stdout.strip()}


def exporta(origem, sha, destino):
    if destino.exists():
        return destino
    tmp = destino.with_name(destino.name + f".{os.getpid()}{next(_n)}")
    pasta(tmp)
    try:
        roda(nome("ex"), [(origem, "/origem", True), (tmp, "/saida", False)], GIT + ["exportar", v(SHA, sha)])
        compartilha(tmp, destino.parent)
        os.rename(tmp, destino)
    except BaseException:
        shutil.rmtree(tmp, ignore_errors=True); raise
    return destino


def compartilha(nova, pai):
    """Arquivos iguais aos da prévia mais recente viram o mesmo arquivo em disco. Prévias nunca são editadas nem montadas para escrita depois de prontas."""
    velhas = sorted((x for x in pai.iterdir() if SHA.match(x.name)), key=lambda x: x.stat().st_mtime, reverse=True)
    if not velhas: return
    for raiz, _, arqs in os.walk(nova):
        for n in arqs:
            f = pathlib.Path(raiz) / n; b = velhas[0] / f.relative_to(nova); t = f.with_name(n[:40] + ".fye-link")
            try:
                x, y = f.lstat(), b.lstat()
                if not (stat.S_ISREG(x.st_mode) and stat.S_ISREG(y.st_mode)) or (x.st_size, x.st_mode) != (y.st_size, y.st_mode) or not filecmp.cmp(f, b, False): continue
                os.link(b, t); os.replace(t, f)
            except OSError:   # a prévia antiga pode ter saído no meio: fica a cópia
                t.unlink(missing_ok=True)


def op_previa(q, _):
    """Exporta um commit para uma pasta somente de arquivos comuns, servida pelo HUB em origem isolada."""
    origem = area(q) if q.get("tarefa") else ws(q["projeto"]) / "repo"
    d = exporta(origem, q["commit"], ws(q["projeto"]) / "previa" / v(SHA, q["commit"]))
    fica = (destinos().get(q["projeto"]) or {}).get("versao")   # a versão que está no ar é a base da próxima publicação
    velhas = sorted((x for x in d.parent.iterdir() if SHA.match(x.name) and x != d and x.name != fica), key=lambda x: x.stat().st_mtime, reverse=True)[8:]
    for x in velhas:
        shutil.rmtree(x, ignore_errors=True)
    return {"ok": True}


def lista(d):
    return sorted(str(f.relative_to(d)) for f in d.rglob("*") if f.is_file() and not f.is_symlink())


# ---------------------------------------------------------------- publicação: tudo ou nada
# backup → gravação → caches → conferência no site → em caso de falha, volta sozinho ao que estava. O projeto só alcança o diretório
# registrado para ele em destinos.json (escrito pelo root), sempre com o usuário do próprio site.
PROTEGIDO = re.compile(r"(^|/)(\.env(?!\.example\Z)[^/]*|\.git|\.ssh)(/|\Z)")
PAG = re.compile(r"/[A-Za-z0-9._~/%-]{0,190}\Z")
SITE_TESTE = os.environ.get("FYEHUB_SITE_TESTE")   # só a instância de testes define
SONDA = pathlib.Path(__file__).resolve().parent / "laravel.php"
lf = lambda b: b if b"\0" in b else b.replace(b"\r\n", b"\n")


class NaoPublica(Erro):
    """Impedimento ou reprovação. corrigivel: um agente pode resolver mudando o código."""
    def __init__(self, etapa, msg, corrigivel=False):
        super().__init__(msg); self.etapa, self.corrigivel = etapa, corrigivel


def como(u, *cmd, tempo=60, entrada=None, cwd="/"):
    """Comando com o usuário do site, ambiente limpo e tempo limitado."""
    return subprocess.run(["runuser", "-u", u, "--", "env", "-i", "PATH=/usr/bin:/bin", "HOME=/tmp", "LANG=C.UTF-8", "timeout", "-k", "5", str(tempo), *cmd], input=entrada, capture_output=True, cwd=cwd, timeout=tempo + 20)


def servidor(r):
    """Endereço, pasta pública e PHP do site, lidos do nginx e do PHP-FPM desta VPS (nunca do projeto)."""
    if SITE_TESTE: return {"base": f"{SITE_TESTE}/{r.parts[4]}", "raiz": r, "php": "php8.2"}
    dom = v(DOM, r.parts[4]); f = pathlib.Path("/etc/nginx/sites-enabled") / f"{dom}.conf"
    if not f.exists(): raise NaoPublica("destino", f"o site {dom} não está ativo no servidor web")
    c = re.sub(r"#.*", "", f.read_text())
    if "proxy_pass" in c and "fastcgi_pass" not in c: raise NaoPublica("destino", "este site roda como um serviço próprio, que precisa ser reiniciado; o deploy automático atende sites PHP e estáticos")
    raiz = next((x for x in (pathlib.Path(os.path.realpath(m)) for m in re.findall(r"^\s*root\s+([^;\s]+)\s*;", c, re.M)) if x.is_relative_to("/".join(r.parts[:5]).replace("//", "/"))), None)
    if not raiz: raise NaoPublica("destino", "não foi possível identificar a pasta pública do site")
    pool = sorted(pathlib.Path("/etc/php").glob(f"*/fpm/pool.d/{dom}.conf"))
    return {"base": "https://" + dom, "raiz": raiz, "php": "php" + pool[-1].parts[3] if pool else None}


class SoMesmoSite(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, novo):
        a, b = (urllib.parse.urlsplit(x) for x in (req.full_url, novo))
        return super().redirect_request(req, fp, code, msg, headers, novo) if (a.scheme, a.netloc) == (b.scheme, b.netloc) else None


def abre(url):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (deploy-check)", "Accept-Encoding": "identity"})
    try:
        with urllib.request.build_opener(urllib.request.ProxyHandler({}), SoMesmoSite).open(req, timeout=25) as x: return x.status, x.read(30_000_000)
    except urllib.error.HTTPError as e: return e.code, b""
    except (OSError, ValueError, http.client.HTTPException): return 0, b""


def insiste(f, bom, vezes=4):
    for i in range(vezes):
        x = f()
        if bom(x): break
        if i < vezes - 1: time.sleep(2)
    return x


def fotografa(r, u, arqs, b):
    """Cópia compactada de arquivos do site, lida com o usuário dele, sem seguir links."""
    with open(b, "wb") as f:
        x = subprocess.run(["runuser", "-u", u, "--", "tar", "-C", str(r), "--null", "--no-recursion", "-T", "-", "-czf", "-"], input="\0".join(arqs).encode(), stdout=f, stderr=subprocess.PIPE)
    os.chmod(b, 0o600)
    if x.returncode or subprocess.run(["tar", "-tzf", str(b)], capture_output=True).returncode: raise NaoPublica("backup", "o backup não pôde ser verificado; nada foi publicado")


def membros(b):
    with tarfile.open(b) as t:
        for m in t: yield m, t.extractfile(m).read() if m.isreg() else None


def junta(base, atual, novo):
    """Une a mudança do HUB com a que foi feita direto no servidor. None: as duas mexeram no mesmo trecho."""
    if any(b"\0" in x for x in (base, atual, novo)): return None
    with tempfile.TemporaryDirectory() as t:
        t = pathlib.Path(t); [(t / n).write_bytes(x) for n, x in (("a", atual), ("b", base), ("c", novo))]
        for x in (t, *t.iterdir()): os.chown(x, *pwd.getpwnam("nobody")[2:4])
        x = subprocess.run(["runuser", "-u", "nobody", "--", "git", "merge-file", "-p", "-q", "a", "b", "c"], cwd=t, capture_output=True, env={"PATH": "/usr/sbin:/usr/bin:/bin", "HOME": "/nonexistent"})
        return x.stdout if x.returncode == 0 else None


def planeja(b, antes, novo, muda, some, prep):
    """Compara com o que está de fato no servidor e prepara o conteúdo final em prep. Mudança feita fora do HUB nunca é apagada em silêncio."""
    grava, apaga, unidos, choque, vistos = {}, [], [], [], set()
    def poe(f, dados, modo): d = prep / f; d.parent.mkdir(parents=True, exist_ok=True); d.write_bytes(dados); grava[f] = modo
    for m, atual in membros(b):
        f = m.name; vistos.add(f); a = antes / f if antes else None; base = a.read_bytes() if a and a.is_file() else None
        if atual is None: choque.append(f)
        elif f in some:
            if base is not None and lf(atual) == lf(base): apaga.append(f)
            else: choque.append(f)
        else:
            alvo = (novo / f).read_bytes()
            if lf(atual) == lf(alvo): continue
            crlf = b"\r\n" in atual and b"\r\n" not in alvo and b"\0" not in alvo
            if base is None: choque.append(f); continue
            if lf(atual) != lf(base):
                alvo = junta(lf(base), lf(atual), lf(alvo))
                if alvo is None: choque.append(f); continue
                unidos.append(f)
            poe(f, alvo.replace(b"\n", b"\r\n") if crlf else alvo, m.mode & 0o777)
    if choque: raise NaoPublica("conflito", "estes arquivos foram alterados direto no servidor, no mesmo trecho, e publicar apagaria essa alteração: " + ", ".join(choque[:8]))
    for f in muda:
        if f not in vistos: poe(f, (novo / f).read_bytes(), 0o755 if os.access(novo / f, os.X_OK) else 0o644)
    return grava, apaga, unidos


def grava_site(prep, grava, apaga, r, u):
    """Grava com o usuário do site. A data é a de agora: com a do commit, o Laravel e o PHP continuariam servindo a versão compilada antiga."""
    if grava:
        with tempfile.TemporaryFile() as t:
            with tarfile.open(fileobj=t, mode="w") as x:
                for d in sorted({str(p) for f in grava for p in pathlib.PurePosixPath(f).parents} - {"."}):
                    i = tarfile.TarInfo(d); i.type, i.mode, i.mtime = tarfile.DIRTYPE, 0o755, int(time.time()); x.addfile(i)
                for f, modo in grava.items():
                    i = tarfile.TarInfo(f); i.size, i.mode, i.mtime = (prep / f).stat().st_size, modo, int(time.time())
                    with open(prep / f, "rb") as c: x.addfile(i, c)
            t.seek(0); extrai(t, r, u)
    remove(apaga, r, u)


def extrai(f, r, u, *op):
    x = subprocess.run(["runuser", "-u", u, "--", "tar", "-C", str(r), "--no-same-owner", "--no-overwrite-dir", "-p", *op, "-xf", "-"], stdin=f, capture_output=True)
    if x.returncode: raise NaoPublica("gravacao", "falha ao gravar em produção: " + x.stderr.decode("utf-8", "replace")[-300:])


def remove(arqs, r, u):
    if arqs: subprocess.run(["runuser", "-u", u, "--", "xargs", "-0", "-r", "rm", "-f", "--"], input="\0".join(arqs).encode(), cwd=r, check=True, capture_output=True)


def laravel(arqs, r):
    """Pasta do Laravel dentro do projeto, se houver."""
    x = min((f for f in arqs if f == "artisan" or f.count("/") <= 2 and f.endswith("/artisan")), key=len, default=None)
    return r / pathlib.PurePosixPath(x).parent if x else None


def caches(app, s, u):
    """Limpa e refaz só os caches de código do Laravel; o cache de dados e as sessões dos clientes ficam."""
    feitos = []
    if app and s["php"]:
        for arq, cmd in (("", "view:clear"), ("config.php", "config:cache"), ("routes-v7.php", "route:cache"), ("events.php", "event:cache")):
            if arq and not (app / "bootstrap/cache" / arq).exists(): continue
            x = como(u, s["php"], "artisan", cmd, "--no-interaction", cwd=app)
            if x.returncode: raise NaoPublica("cache", f"php artisan {cmd} falhou: " + (x.stdout + x.stderr).decode("utf-8", "replace").strip()[-600:], True)
            feitos.append(cmd)
    if s["php"] and not SITE_TESTE:
        ini = "\n".join(f.read_text(errors="replace") for f in (pathlib.Path("/etc/php") / s["php"][3:] / "fpm").rglob("*.*") if f.suffix in (".ini", ".conf") and f.is_file())
        if re.search(r"^\s*(php_admin_value\[)?opcache\.validate_timestamps\]?\s*=\s*(0|off)", ini, re.M | re.I): subprocess.run(["systemctl", "reload", s["php"] + "-fpm"], check=True, capture_output=True); feitos.append("opcache")
    time.sleep(3)   # o OPcache percebe o arquivo novo em até 2 s
    return feitos


def sonda(app, s, u, telas, paginas, marcas):
    if not app or not s["php"]: return None
    x = como(u, s["php"], "-d", "memory_limit=512M", str(SONDA), str(app), tempo=90, entrada=json.dumps({"base": s["base"], "telas": telas, "paginas": paginas, "marcas": marcas}).encode())
    m = x.stdout.rsplit(b"\nFYE:", 1)
    try: return json.loads(m[1])
    except (IndexError, ValueError): return {"compila": [], "paginas": [], "fatal": "a verificação interna não terminou"}


def trechos(t):
    """Trechos literais de uma tela: atributos e textos, sem nada que o Blade ou o PHP calcule."""
    t = lf(t).decode("utf-8", "replace")
    return set(re.findall(r'\b(?:class|id|href|aria-label|src|alt|title|placeholder)="[^"{}<>$@]{4,120}"', t)) | {x.strip() for x in re.findall(r">([^<>{}@$]{3,120})<", t) if len(x.strip()) >= 3}


def linhas_novas(antes, novo):
    a = set(lf(antes).splitlines()); return [x.strip() for x in lf(novo).splitlines() if x not in a and len(x.strip()) > 3 and b"@" not in x][:60]


def confere(ctx, foto):
    """O que se vê pelo endereço público e por dentro do site. Devolve (provas, avisos) ou recusa a publicação."""
    s, r, u, grava, prep, antes, novo, app = (ctx[k] for k in ("s", "r", "u", "grava", "prep", "antes", "novo", "app")); provas, avisos = [], []
    with tempfile.TemporaryDirectory(dir=ESTADO) as t:   # o que ficou em disco é exatamente o que foi preparado?
        b = pathlib.Path(t) / "x"; fotografa(r, u, sorted(grava), b); lido = {m.name: hashlib.sha256(c or b"").digest() for m, c in membros(b)}
    ruim = [f for f in grava if lido.get(f) != hashlib.sha256((prep / f).read_bytes()).digest()]
    if ruim or any(os.path.lexists(r / f) for f in ctx["apaga"]): raise NaoPublica("verificacao", "o servidor não ficou com o conteúdo publicado: " + ", ".join(ruim[:5]))
    provas.append(f"{len(grava)} arquivo(s) conferido(s) no servidor")
    for pag, antes_ in foto["http"].items():
        c = insiste(lambda: abre(s["base"] + pag)[0], lambda c: 0 < c < 400 or c == antes_ and c < 500)
        if c == 0 or c >= 500 or c >= 400 and antes_ < 400: raise NaoPublica("verificacao", f"{pag} passou a responder {c or 'sem conexão'} (antes: {antes_})" + diario(app, u), True)
    provas.append("site respondendo: " + ", ".join(foto["http"]))
    est = [f for f in grava if (r / f).is_relative_to(s["raiz"]) and pathlib.PurePath(f).suffix.lower() not in ("", ".php", ".phtml") and not any(x.startswith(".") for x in pathlib.PurePath(f).parts)]
    vistos = 0
    for f in est[:40]:
        dado = (prep / f).read_bytes(); rel = "/" + urllib.parse.quote(str((r / f).relative_to(s["raiz"]))); html = f.lower().endswith((".html", ".htm")); a = (antes / f).read_bytes() if antes and (antes / f).is_file() else b""
        igual = lambda x: x[0] == 200 and (x[1] == dado or html and all(l in x[1] for l in linhas_novas(a, dado)))
        x = insiste(lambda: abre(s["base"] + rel + f"?fye={ctx['sha'][:10]}{time.time_ns()}"), igual)
        if not igual(x):
            if x[0] in (401, 403, 404): avisos.append(f"{rel} não é servido ao público (resposta {x[0]})"); continue
            raise NaoPublica("verificacao", f"{rel} no ar não corresponde ao que foi publicado (resposta {x[0] or 'sem conexão'})", True)
        for ref in (referencias(novo, f) or [""]) if a else []:   # como o visitante recebe, inclusive por CDN
            if not igual(insiste(lambda: abre(s["base"] + rel + ref), igual, 3)): raise NaoPublica("cache", f"{rel}{ref} ainda é entregue na versão antiga pelo cache da rede; troque o número de versão (?v=) onde o arquivo é citado", True)
        vistos += 1
    if vistos: provas.append(f"{vistos} arquivo(s) público(s) baixado(s) do site com o conteúdo novo")
    if len(est) > 40: avisos.append(f"{len(est) - 40} arquivos públicos foram conferidos só no servidor")
    telas = ctx["telas"]
    if app:
        d = sonda(app, s, u, telas, ctx["paginas"], ctx["marcas"])
        if d and d["compila"]: raise NaoPublica("verificacao", "tela com erro: " + "; ".join(f"{x['arquivo']}: {x['erro']}" for x in d["compila"][:5]), True)
        velho = {x["uri"]: x for x in ((foto["sonda"] or {}).get("paginas") or [])}
        if d and d.get("fatal") and not (foto["sonda"] or {}).get("fatal"): raise NaoPublica("verificacao", "o sistema não inicia com a alteração: " + d["fatal"], True)
        for x in (d or {}).get("paginas") or []:
            if x["status"] >= 500 and velho.get(x["uri"], {}).get("status", 200) < 500: raise NaoPublica("verificacao", f"a página {x['uri']} quebrou: {x['erro'] or x['status']}", True)
        ok = []
        for t, (novas, velhas) in ctx["porTela"].items():
            for x in (d or {}).get("paginas") or []:
                ja = set(velho.get(x["uri"], {}).get("marcas", [])); tem = set(x["marcas"])
                if tem & novas - ja or ja & velhas - tem: ok.append(x["uri"]); break
            else: avisos.append(f"{t} compila sem erros, mas a mudança não aparece nas páginas que consigo abrir sozinho")
        if ok: provas.append("alteração visível na página " + ", ".join(sorted(set(ok))) + " (aberta com sessão de usuário, por dentro do site)")
    return provas, avisos


def diario(app, u):
    """Último erro do Laravel, para o agente entender a falha."""
    if not app: return ""
    x = como(u, "sh", "-c", 'f=$(ls -t storage/logs/*.log 2>/dev/null | head -1); [ -n "$f" ] && tail -c 200000 "$f" | grep -a "\\.ERROR:" | tail -1 | cut -c1-500', cwd=app).stdout.decode("utf-8", "replace").strip()
    return ". Último erro registrado: " + x if x else ""


def referencias(novo, f):
    """Como as páginas citam o arquivo: as variantes de ?v= que o visitante realmente pede."""
    n = pathlib.PurePath(f).name
    if len(n) < 5: return []
    x = subprocess.run(["grep", "-rhoIE", "--include=*.php", "--include=*.html", "--include=*.htm", "--include=*.js", "--include=*.css", "-e", re.sub(r"([.^$*+?()\[\]{}|\\])", r"\\\1", n) + r"""['") .]{0,12}\?[A-Za-z0-9_=.%&-]{1,80}""", str(novo)], capture_output=True, text=True, errors="replace").stdout
    return sorted({l[l.rindex("?"):] for l in x.splitlines()})[:3]


def desfaz(p, b, info, r, u):
    """Volta ao backup: o que mudou ou saiu retorna, o que era novo é apagado."""
    with open(b, "rb") as f: extrai(f, r, u, "-z", "-m")   # -m: data de agora, para nenhum cache compilado sobreviver
    remove(info["novos"], r, u)


def op_situacao(q, _):
    d = destinos().get(v(ID, q["projeto"]))
    return {"destino": bool(d), "versao": (d or {}).get("versao")}


def op_publicar(q, envia):
    def diz(t):
        try: envia({"linha": t})
        except OSError: pass   # quem pediu caiu: a publicação termina do mesmo jeito, inteira
    p = v(ID, q["projeto"]); sha = v(SHA, q["commit"]); pags = [x for x in q.get("paginas") or [] if PAG.match(x)][:5]
    try:
        with trava(p):
            return publica(p, sha, pags, diz)
    except NaoPublica as e:
        print(f"publicar {p}: {e.etapa}: {str(e)[:300]}", file=sys.stderr, flush=True)
        return {"ok": False, "etapa": e.etapa, "erro": str(e), "corrigivel": e.corrigivel, "revertido": getattr(e, "revertido", None)}


def publica(p, sha, pags, diz):
    try: livre()
    except Erro as e: raise NaoPublica("disco", str(e))
    alvo = destinos().get(p)
    if not alvo: raise NaoPublica("destino", "o projeto não tem destino de produção configurado")
    try: r, u = valida_dir(alvo["dir"])
    except Erro as e: raise NaoPublica("destino", str(e))
    s = servidor(r); pv = ws(p) / "previa"
    novo = exporta(ws(p) / "repo", sha, pv / sha); antes = exporta(ws(p) / "repo", alvo["versao"], pv / v(SHA, alvo["versao"])) if alvo.get("versao") else None
    la, ln = set(lista(antes)) if antes else set(), set(lista(novo))
    muda = sorted(f for f in ln if f not in la or not os.path.samefile(novo / f, antes / f) and not filecmp.cmp(novo / f, antes / f, False)); some = sorted(la - ln)
    if x := [f for f in muda + some if PROTEGIDO.search(f)]: raise NaoPublica("protegido", "arquivos de senha e de controle não são publicados: " + ", ".join(x[:5]), True)
    if x := [f for f in muda if pathlib.PurePath(f).name == "composer.lock"]: raise NaoPublica("dependencias", f"{x[0]} mudou: a instalação de dependências PHP não faz parte do deploy automático", True)
    (BACKUPS / p).mkdir(parents=True, exist_ok=True, mode=0o700)
    b = BACKUPS / p / f"{time.strftime('%Y%m%d-%H%M%S')}-{sha[:10]}.tar.gz"; diario_ = ESTADO / f"publicando-{p}.json"
    with tempfile.TemporaryDirectory(dir=ESTADO, prefix="prep.") as prep:
        prep = pathlib.Path(prep); fotografa(r, u, [f for f in muda + some if os.path.lexists(r / f)], b)
        try: grava, apaga, unidos = planeja(b, antes, novo, muda, set(some), prep)
        except NaoPublica: b.unlink(); raise
        app = laravel(ln, r); ap = str(app.relative_to(r)) if app else ""; ap = "" if ap == "." else ap + "/"
        for f in [x for x in grava if x.endswith(".php") and not x.endswith(".blade.php")][:300] if s["php"] else []:
            x = como(u, s["php"], "-n", "-l", entrada=(prep / f).read_bytes(), tempo=20)
            if x.returncode: b.unlink(); raise NaoPublica("sintaxe", f"erro de sintaxe em {f}: " + (x.stdout + x.stderr).decode("utf-8", "replace").strip().splitlines()[0][:300], True)
        telas = [f[len(ap):] for f in grava if f.startswith(ap) and f.endswith(".blade.php")] if app else []; marcas, porTela = [], {}
        for t in telas[:12]:
            n = trechos((prep / ap / t).read_bytes()); a = trechos((antes / ap / t).read_bytes()) if antes and (antes / ap / t).is_file() else set(); i = len(marcas); mais, menos = sorted(n - a)[:15], sorted(a - n)[:15]; marcas += mais + menos
            if mais or menos: porTela[t] = (set(range(i, i + len(mais))), set(range(i + len(mais), len(marcas))))
        info = {"novos": [f for f in grava if not os.path.lexists(r / f)], "versao": alvo.get("versao"), "dir": str(r)}
        (b.parent / (b.name + ".json")).write_text(json.dumps(info)); diz(f"Backup pronto: {b.name}")
        ctx = dict(s=s, r=r, u=u, grava=grava, apaga=apaga, prep=prep, antes=antes, novo=novo, app=app, sha=sha, telas=telas, paginas=pags, marcas=marcas, porTela=porTela)
        foto = {"http": {x: abre(s["base"] + x)[0] for x in dict.fromkeys(["/", *pags])}, "sonda": sonda(app, s, u, telas, pags, marcas)}
        try:
            diario_.write_text(json.dumps({"backup": b.name}))   # se o servidor cair daqui em diante, a partida desfaz
            grava_site(prep, grava, apaga, r, u); diz(f"Produção atualizada: {len(grava)} arquivo(s) gravado(s), {len(apaga)} removido(s)")
            if SIMULA and (r / "PAUSA").exists(): time.sleep(20)   # só nos testes: janela para derrubar o serviço
            if c := caches(app, s, u): diz("Caches limpos: " + ", ".join(c))
            diz("Conferindo o site no ar"); provas, avisos = confere(ctx, foto)
            grava_destino(p, {**alvo, "versao": sha}); diario_.unlink()
        except Exception as e:
            falha = e if isinstance(e, NaoPublica) else NaoPublica("interno", f"falha inesperada: {type(e).__name__}: {str(e)[:200]}")
            diz(f"Falhou: {str(falha)[:1500]}. Voltando ao que estava no ar")
            try:
                desfaz(p, b, info, r, u); caches(app, s, u)
                falha.revertido = all(insiste(lambda: abre(s["base"] + x)[0], lambda c: c == a) in (a, 200) for x, a in foto["http"].items()); diario_.unlink()
            except Exception as x: falha.revertido = False; print(f"rollback {p}: {type(x).__name__}: {x}", file=sys.stderr, flush=True)
            raise falha
    if not grava and not apaga:   # nada mudou: não deixa um backup vazio como se fosse um ponto de volta
        b.unlink(); (b.parent / (b.name + ".json")).unlink(); return {"ok": True, "backup": None, "alterados": 0, "removidos": 0, "anterior": alvo.get("versao"), "endereco": s["base"], "provas": provas, "avisos": avisos}
    if unidos: avisos.append("havia alterações feitas direto no servidor; foram mantidas junto com as novas em " + ", ".join(unidos[:5]))
    if x := [f for f in grava if "/migrations/" in "/" + f]: avisos.append("o banco de dados não foi alterado: há migração nova esperando execução (" + ", ".join(x[:3]) + ")")
    return {"ok": True, "backup": b.name, "alterados": len(grava), "removidos": len(apaga), "anterior": alvo.get("versao"), "endereco": s["base"], "provas": provas, "avisos": avisos}


def recupera():
    """O servidor caiu no meio de uma publicação: volta ao backup antes de aceitar pedidos."""
    for f in ESTADO.glob("publicando-*.json"):
        p = f.stem[11:]
        try:
            b = BACKUPS / v(ID, p) / json.loads(f.read_text())["backup"]; info = json.loads((b.parent / (b.name + ".json")).read_text()); r, u = valida_dir(destinos()[p]["dir"])
            desfaz(p, b, info, r, u); caches(laravel(lista(r) if SITE_TESTE else [str(x.relative_to(r)) for x in (*r.glob("artisan"), *r.glob("*/artisan"))], r), servidor(r), u); f.unlink()
            print(f"publicação interrompida desfeita: {p}", file=sys.stderr, flush=True)
        except Exception as e: print(f"recuperação {p}: {type(e).__name__}: {e}", file=sys.stderr, flush=True)
    for d in ESTADO.glob("prep.*"): shutil.rmtree(d, ignore_errors=True)


def op_restaurar(q, _):
    p = v(ID, q["projeto"]); alvo = destinos().get(p) or {}
    if not re.match(r"[0-9]{8}-[0-9]{6}-[0-9a-f]{10}\.tar\.gz\Z", q["backup"]):
        raise Erro("backup inválido")
    b = BACKUPS / p / q["backup"]; info = json.loads((b.parent / (b.name + ".json")).read_text())
    with trava(p):
        r, u = valida_dir(alvo["dir"])
        if str(r) != info["dir"]:
            raise Erro("o destino mudou desde o backup")
        s = servidor(r); desfaz(p, b, info, r, u); grava_destino(p, {**alvo, "versao": info["versao"]})
        caches(laravel([str(x.relative_to(r)) for x in (*r.glob("artisan"), *r.glob("*/artisan"))], r), s, u)
        c = insiste(lambda: abre(s["base"] + "/")[0], lambda c: 0 < c < 500)
        if not 0 < c < 500: raise Erro(f"o backup voltou, mas o site responde {c or 'sem conexão'}")
    return {"versao": info["versao"]}


def op_dominio(q, _):
    """Site estático novo no CloudPanel. Só chega aqui depois da aprovação administrativa."""
    livre(); p, d = v(ID, q["projeto"]), v(DOM, q["dominio"])
    if d in PROIBIDOS or p in destinos() or subprocess.run(["grep", "-rqwF", d, "/etc/nginx/sites-enabled"]).returncode == 0:
        raise Erro("domínio já em uso nesta VPS")
    u = "fye" + p[:9]
    senha = subprocess.run(["openssl", "rand", "-hex", "20"], capture_output=True, text=True).stdout.strip()
    r = subprocess.run(["clpctl", "site:add:static", f"--domainName={d}", f"--siteUser={u}", f"--siteUserPassword={senha}"], capture_output=True, text=True)
    if r.returncode:
        raise Erro("CloudPanel recusou o site: " + (r.stdout + r.stderr).replace(senha, "•••")[-300:])
    grava_destino(p, {"dir": f"/home/{u}/htdocs/{d}", "usuario": u, "versao": None})
    s = subprocess.run(["clpctl", "lets-encrypt:install:certificate", f"--domainName={d}"], capture_output=True, text=True)
    return {"ssl": s.returncode == 0, "detalhe": (s.stdout + s.stderr)[-300:]}


EXTRAI = """import os,sys,zipfile
try: z=zipfile.ZipFile('/anexo')
except zipfile.BadZipFile: sys.exit('o arquivo zip está corrompido')
i=z.infolist()
if len(i)>5000 or sum(x.file_size for x in i)>200*2**20: sys.exit('o zip passa de 200 MB ou de 5.000 arquivos depois de extraído')
if any(x.flag_bits&1 for x in i): sys.exit('o zip tem senha')
d='/trabalho/anexos/'+os.environ['N']; os.makedirs(d,exist_ok=True)
for x in i:
    if (x.external_attr>>16)&0o170000!=0o120000: z.extract(x,d)
"""


def op_anexo(q, _):
    n = q["nome"]
    if not re.match(r"[\w][\w .()-]{0,100}\Z", n):
        raise Erro("nome de arquivo inválido")
    o = DADOS / "anexos" / v(ID, q["arquivo"])
    zipado = n.lower().endswith(".zip")   # extraído aqui, sem rede e dentro da área da tarefa
    roda(nome("an"), [(area(q), "/trabalho", False), (o, "/anexo", True)], ["python3", "-I", "-c", EXTRAI] if zipado else ["sh", "-c", 'mkdir -p "/trabalho/anexos" && cp -- /anexo "/trabalho/anexos/$N"'], env={"N": n[:-4] if zipado else n})
    return {"ok": True}


def op_uso(q, _):
    d = shutil.disk_usage(DADOS)
    return uso(ws(q["projeto"])) | {"livre": d.free // 2**20, "reserva": LIVRE_MIN // 2**20}


def op_limpar(q, _):
    d = ws(q["projeto"]) / "t" / v(ID, q["tarefa"])
    if d.exists():
        x = d.with_name(d.name + ".fim"); os.rename(d, x); shutil.rmtree(x, ignore_errors=True)   # some de uma vez: ninguém lê uma área pela metade
    return {"ok": True}


def op_parar(q, _):
    t = v(ID, q["tarefa"])
    ids = subprocess.run(["docker", "ps", "-q", "--filter", f"label=fyehub.tarefa={t}"], capture_output=True, text=True).stdout.split()
    if ids:
        subprocess.run(["docker", "kill", *ids], capture_output=True)
    return {"parados": len(ids)}


# ---------------------------------------------------------------- contas (assinaturas do dono, por login oficial da própria CLI)
CONTAS = pathlib.Path(os.environ.get("FYEHUB_CONTAS", "/var/lib/fyehub-contas"))    # só root; um arquivo de login por agente
LOGIN = {"anthropic": ".claude/.credentials.json", "openai": ".codex/auth.json"}
_contas = {}


def valida_login(prov, b):
    """Aceita apenas login de assinatura. Chave de API é recusada: o HUB nunca usa cobrança por uso."""
    try:
        d = json.loads(b)
        if prov == "anthropic":
            o = d["claudeAiOauth"]; seg = [o["accessToken"], o.get("refreshToken") or ""]
            return seg if o["accessToken"].startswith("sk-ant-oat") else None
        t = d["tokens"]
        return [t["access_token"], t["refresh_token"], t.get("id_token") or ""] if d.get("auth_mode", "chatgpt") == "chatgpt" and not d.get("OPENAI_API_KEY") else None
    except (ValueError, KeyError, TypeError, AttributeError):
        return None


def le_seguro(p):
    """Lê um arquivo que o agente poderia ter trocado: nada de links, dispositivos ou arquivos grandes."""
    if os.path.realpath(p) != str(p):
        return None
    try:
        fd = os.open(p, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    except OSError:
        return None
    with os.fdopen(fd, "rb") as f:
        st = os.fstat(fd)
        return f.read(200_000) if stat.S_ISREG(st.st_mode) and st.st_size < 200_000 else None


def guarda_login(ag, b):
    d = CONTAS / v(AGID, ag); d.mkdir(mode=0o700, parents=True, exist_ok=True)
    t = d / "login.novo"; t.write_bytes(b); os.chmod(t, 0o600); os.replace(t, d / "login.json")


def op_contas(q, _):
    r = {}
    for a, prov in q["agentes"].items():
        b = le_seguro(CONTAS / v(AGID, a) / "login.json"); ok = bool(b and valida_login(prov, b)); d = json.loads(b) if ok else {}
        plano = (d.get("claudeAiOauth") or {}).get("subscriptionType") if prov == "anthropic" else None
        conta = hashlib.sha256(str((d.get("tokens") or {}).get("account_id")).encode()).hexdigest()[:12] if ok and prov == "openai" else None
        em = CONTAS / a / "conectado_em"
        r[a] = {"conectada": ok, "plano": plano, "conta": conta, "em": em.read_text().strip() if ok and em.exists() else "?"}
    return r


def op_desconectar(q, _):
    a, prov = v(AGID, q["agente"]), q["provedor"]
    with _g: lk = _contas.setdefault(a, threading.Lock())
    if not lk.acquire(timeout=30):
        raise Erro("o agente está trabalhando; interrompa a tarefa antes de desconectar")
    try:
        d = CONTAS / a
        if (d / "login.json").exists() and not SIMULA:
            with tempfile.TemporaryDirectory(dir=CONTAS) as t:   # encerra esta sessão no provedor pelo comando oficial; as do Mac são outras
                c = pathlib.Path(t) / LOGIN[prov]; c.parent.mkdir(); c.write_bytes((d / "login.json").read_bytes())
                for x in (pathlib.Path(t), c.parent, c): os.chown(x, AG, AG)
                subprocess.run(["docker", "run", "--rm", "--name", nome("sair"), "--label", ROTULO, "--read-only", "--cap-drop", "ALL", "--security-opt", "no-new-privileges", "--user", f"{AG}:{AG}", "--memory", "512m",
                                "--tmpfs", "/tmp:rw,size=50m,mode=1777", "-e", "HOME=/casa", "-e", "CLAUDE_CONFIG_DIR=/casa/.claude", "-e", "CODEX_HOME=/casa/.codex", "--mount", f"type=bind,src={t},dst=/casa",
                                "--entrypoint", "timeout", IMAGEM, "25", *(["claude", "auth", "logout"] if prov == "anthropic" else ["codex", "logout"])], capture_output=True, timeout=60)
        shutil.rmtree(d, ignore_errors=True)
    finally:
        lk.release()
    return {"ok": True}


def nome_login(a): return ["--filter", f"label=fyehub.login={a}", "--filter", f"label={ROTULO}"]


def op_cancelar_login(q, _):
    ids = subprocess.run(["docker", "ps", "-q", *nome_login(v(AGID, q["agente"]))], capture_output=True, text=True).stdout.split()
    if ids: subprocess.run(["docker", "kill", *ids], capture_output=True)
    return {"parados": len(ids)}


def op_conectar(q, envia):
    """Login oficial do Codex por código (codex login --device-auth) num contêiner descartável. Só saem daqui o endereço e o código
    que a própria CLI exibe; o login fica no servidor e só substitui o anterior se terminar bem. O do Claude exige colar um código
    na CLI e por isso continua no terminal (deploy/conectar.sh)."""
    a = v(AGID, q["agente"])
    if q["provedor"] != "openai": raise Erro("este provedor só permite o login pela própria CLI, no terminal")
    op_cancelar_login(q, None)
    with tempfile.TemporaryDirectory(dir=CONTAS, prefix=".entrada.", ignore_cleanup_errors=True) as t:
        t = pathlib.Path(t); (t / ".codex").mkdir(); (t / ".codex/config.toml").write_text('cli_auth_credentials_store = "file"\nforced_login_method = "chatgpt"\n')
        for x in (t, t / ".codex", t / ".codex/config.toml"): os.chown(x, AG, AG)
        cmd = ["codex", "login", "--device-auth"]
        if SIMULA: cmd = ["sh", "-c", 'echo "https://auth.openai.com/codex/device"; echo "TEST-12345"; for i in $(seq 40); do [ -f /casa/pronto ] && exit 0; sleep 1; done; exit 1']
        n = nome("login")
        p = subprocess.Popen(["docker", "run", "--rm", "--init", "--name", n, "--label", ROTULO, "--label", f"fyehub.login={a}", "--read-only", "--cap-drop", "ALL", "--security-opt", "no-new-privileges", "--user", f"{AG}:{AG}", "--memory", "1g", "--pids-limit", "256",
                              "--tmpfs", "/tmp:rw,size=100m,mode=1777", "-e", "HOME=/casa", "-e", "CODEX_HOME=/casa/.codex", "--mount", f"type=bind,src={t},dst=/casa", "--entrypoint", cmd[0], IMAGEM, *cmd[1:]], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        prazo = threading.Timer(16 * 60, lambda: subprocess.run(["docker", "kill", n], capture_output=True)); prazo.daemon = True; prazo.start()
        try:
            url = cod = None; fim = []
            if SIMULA: threading.Thread(target=simula_login, args=(a, t), daemon=True).start()
            for l in p.stdout:
                l = re.sub(r"\x1b\[[0-9;]*m", "", l[:2000].decode("utf-8", "replace")).strip(); fim = (fim + [l])[-4:]
                m = re.search(r"https://auth\.openai\.com/\S+", l); url = url or (m and m[0])
                m = re.fullmatch(r"[A-Z0-9]{4}-[A-Z0-9]{4,6}", l)
                if m and not cod: cod = l; envia({"linha": json.dumps({"url": url, "codigo": cod})})
            if p.wait(): raise Erro("o login não foi concluído" + (": " + " ".join(x for x in fim if x)[-200:] if not cod else " (código não usado, recusado ou cancelado)"))
        finally:
            prazo.cancel()
            if p.poll() is None: subprocess.run(["docker", "kill", n], capture_output=True); p.wait()
        b = le_seguro(t / LOGIN["openai"])
        if not b or not valida_login("openai", b): raise Erro("o login terminou sem uma assinatura válida; nada mudou")
        with _g: lk = _contas.setdefault(a, threading.Lock())
        if not lk.acquire(timeout=120): raise Erro("o agente está trabalhando; tente conectar de novo quando ele terminar")
        try: guarda_login(a, b); (CONTAS / a / "conectado_em").write_text(str(time.time()))
        finally: lk.release()
    return {"ok": True}


def simula_login(a, t):   # só na instância de testes: o teste entrega um login falso em <agente>.simula
    f = CONTAS / f"{a}.simula"
    for _ in range(80):
        if not t.exists(): return   # login cancelado
        if f.exists(): (t / LOGIN["openai"]).write_bytes(f.read_bytes()); f.unlink(); (t / "pronto").touch(); return
        time.sleep(.5)


def op_parar_agente(q, _):
    ids = subprocess.run(["docker", "ps", "-q", "--filter", f"label=fyehub.agente={v(AGID, q['agente'])}", "--filter", f"label={ROTULO}"], capture_output=True, text=True).stdout.split()
    if ids: subprocess.run(["docker", "kill", *ids], capture_output=True)
    return {"parados": len(ids)}


def op_executar(q, envia):
    livre()
    prov, modelo, ag, papo = q["provedor"], q.get("modelo") or "", v(AGID, q["agente"]), bool(q.get("conversa"))
    d = pasta(DADOS / "vazio") if q.get("teste") else ws(q["projeto"]) / "repo" if papo else area(q)   # conversa: lê o projeto direto do repositório, montado só para leitura
    cpu, mem, tempo = min(2.0, max(.25, float(q["cpu"]))), min(2048, max(256, int(q["mem"]))), min(7200, max(30, int(q["tempo"])))
    if modelo:
        v(MODELO, modelo)
    if prov not in LOGIN:
        raise Erro("provedor não suportado")
    if not PERFIL:
        raise Erro("o isolamento em duas camadas ainda não foi ativado neste servidor")
    leitura = papo or bool(q.get("leitura"))
    if papo and not d.is_dir(): raise Erro("projeto sem arquivos")
    if prov == "anthropic":
        ferr = "Read,Glob,Grep" if leitura else "Read,Glob,Grep,Edit,Write,Bash"
        # A CLI é a original; as regras fixas (sandbox, login ilegível para os comandos) vêm de /etc/claude-code/managed-settings.json.
        cmd = ["claude", "-p", "--safe-mode", "--setting-sources", "", "--strict-mcp-config", "--no-session-persistence", "--output-format", "stream-json", "--include-partial-messages", "--verbose", "--permission-mode", "dontAsk",
               "--tools", ferr, "--allowedTools", ferr, "--max-turns", "80"] + (["--model", modelo] if modelo else []) + (["--effort", "low"] if papo else [])
        env = {"CLAUDE_CONFIG_DIR": "/casa/.claude", "CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC": "1", "DISABLE_AUTOUPDATER": "1"}
    else:
        cmd = ["node", "/opt/fye/codex.mjs", modelo, "low" if papo else ""]
        env = {"CODEX_HOME": "/casa/.codex", "FYE_CODEX": "leitura" if leitura else "escrita"}
    # Túnel cifrado de ponta a ponta: o gateway só confere o destino e a permissão; não vê o login nem o conteúdo.
    env.update(HOME="/casa", HTTPS_PROXY=f"http://fye:{q['token']}@127.0.0.1:8788", NO_PROXY="127.0.0.1,localhost", npm_config_registry="https://registry.npmjs.org/" if prov == "anthropic" else "http://127.0.0.1:8787/npm/", npm_config_cache="/tmp/npm")
    if SIMULA:
        env.update(FYE_SIMULA="1", ANTHROPIC_BASE_URL="http://127.0.0.1:8787/sim/anthropic")
    with _g: lk = _contas.setdefault(ag, threading.Lock())
    if not lk.acquire(timeout=20):   # um login nunca é usado por duas execuções ao mesmo tempo
        raise Erro("a conta deste agente já está em uso")
    casa = None
    try:
        login = le_seguro(CONTAS / ag / "login.json"); seg = login and valida_login(prov, login)
        if not seg:
            raise Erro("conta desconectada")
        casa = pasta(DADOS / "casas" / f"{v(ID, q['tarefa'])}-{q['papel']}-{os.urandom(3).hex()}"); os.chmod(casa, 0o700)
        f = casa / LOGIN[prov]; f.parent.mkdir(mode=0o700); f.write_bytes(login); os.chmod(f, 0o600)
        for x in (f.parent, f): os.chown(x, AG, AG)
        n = nome("ag-" + q["tarefa"][:12] + "-" + q["papel"])
        a = docker(n, [(d, "/trabalho", leitura), (casa, "/casa", False)], cmd, cpu, mem, True, list(env))
        k = a.index("--label"); a[k:k] = ["--label", f"fyehub.agente={ag}", "--security-opt", f"seccomp={SECCOMP}", "--security-opt", f"apparmor={PERFIL}"]
        p = subprocess.Popen(a, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=dict(os.environ, **env))
        motivo, fim, atual, sinal = [], threading.Event(), [login], [time.time(), 0]   # sinal: última linha recebida e quantas
        lim, proj, mudo = int(q["cota_mb"]), ws(q["projeto"]), min(1800, max(20, int(q.get("silencio") or 600)))

        def renova():   # a CLI renova o próprio login; guarda a versão nova para a próxima execução
            b = le_seguro(f); s2 = valida_login(prov, b) if b and b != atual[0] else None
            if s2 and mesma_conta(prov, atual[0], b):
                guarda_login(ag, b); atual[0] = b; seg.extend(s2)

        def vigia():
            t0 = time.time()
            while not fim.wait(3):
                m = None; renova(); calado = time.time() - sinal[0]
                if time.time() - t0 > tempo: m = "tempo máximo da tarefa atingido"
                elif shutil.disk_usage(DADOS).free < LIVRE_MIN / 2: m = "disco da VPS quase cheio"
                elif not sinal[1] and calado > INICIO: m = MUDO + ": não iniciou a resposta"
                elif calado > mudo: m = MUDO + f": {int(calado)} s sem nenhum sinal"
                elif papo and tam(casa) > 200: m = "a conversa gravou dados demais"
                elif not papo and tam(proj) + tam(casa) > lim: m = f"limite de armazenamento do projeto atingido durante a tarefa (cota de {lim} MB)"
                if m:
                    motivo.append(m); subprocess.run(["docker", "kill", n], capture_output=True); return

        def limpa(t):
            for x in seg:
                if len(x) > 15: t = t.replace(x, "•••")
            return t
        erros = []
        vg = threading.Thread(target=vigia, daemon=True); vg.start()
        te = threading.Thread(target=lambda: erros.append(p.stderr.read()[-4000:].decode("utf-8", "replace")), daemon=True); te.start()
        try:
            try:
                p.stdin.write(str(q["prompt"]).encode()); p.stdin.close()
            except BrokenPipeError:
                pass
            for l in p.stdout:
                sinal[:] = [time.time(), sinal[1] + 1]
                if l.startswith(b'{"type":"fye.vivo"'): continue
                envia({"linha": limpa(l[:2_000_000].decode("utf-8", "replace").rstrip("\n"))})
            p.wait()
        finally:
            fim.set()
            if p.poll() is None:   # o HUB desconectou: não deixa contêiner órfão
                subprocess.run(["docker", "kill", n], capture_output=True); p.wait()
            vg.join(15); renova()
        te.join(5)
        if not papo and vazou(d, seg):   # na conversa o projeto está montado só para leitura
            shutil.rmtree(d, ignore_errors=True)
            raise Erro("o agente gravou dados do login em arquivos do projeto; o trabalho foi descartado. Desconecte e reconecte a conta")
        return {"codigo": p.returncode, "motivo": motivo[0] if motivo else None, "mudo": bool(motivo) and motivo[0].startswith(MUDO), "stderr": limpa((erros or [""])[0]), "limites": cotas(casa) if prov == "openai" else None}
    finally:
        if casa: shutil.rmtree(casa, ignore_errors=True)   # o login não fica no disco do agente depois da execução
        lk.release()


def mesma_conta(prov, a, b):
    k = (lambda d: d["tokens"].get("account_id")) if prov == "openai" else (lambda d: d["claudeAiOauth"].get("subscriptionType"))
    return k(json.loads(a)) == k(json.loads(b))


def vazou(d, seg):
    s = [x for x in seg if len(x) > 15]
    return subprocess.run(["grep", "-rlF", "-f", "-", "--", str(d)], input="\n".join(s), capture_output=True, text=True).stdout.strip() != "" if s else False


def cotas(casa):
    """Último aviso de cota que o próprio Codex gravou na sessão: usado e hora da renovação."""
    r = None
    for f in sorted((casa / ".codex/sessions").rglob("rollout-*.jsonl"))[-1:]:
        if f.is_symlink() or not f.is_file(): continue
        for l in f.open(errors="replace"):
            if '"rate_limits"' in l:
                try: x = json.loads(l)["payload"].get("rate_limits")
                except (ValueError, KeyError, AttributeError): continue
                if isinstance(x, dict): r = {k: {y: (x.get(k) or {}).get(y) for y in ("used_percent", "resets_at")} for k in ("primary", "secondary")}
    return r


OPS = {k[3:]: f for k, f in list(globals().items()) if k.startswith("op_")}


class H(socketserver.StreamRequestHandler):
    def handle(self):
        _, uid, _ = struct.unpack("3i", self.request.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, 12))
        if uid not in (0, HUB.pw_uid):
            return
        def envia(x):
            self.wfile.write((json.dumps(x, ensure_ascii=False) + "\n").encode()); self.wfile.flush()
        op = "?"
        try:
            q = json.loads(self.rfile.readline(4_000_000)); op = q.get("op")
            if op not in OPS:
                raise Erro("operação desconhecida")
            _pedido.tarefa = v(ID, q["tarefa"]) if q.get("tarefa") else None
            t0 = time.time(); r = OPS[op](q, envia); t0 = time.time() - t0
            if t0 > 1 and op != "executar": print(f"{op}: {t0:.1f} s", file=sys.stderr, flush=True)
            envia({"fim": r})
        except BrokenPipeError:
            pass
        except (Erro, KeyError, ValueError, TypeError, OSError, subprocess.SubprocessError) as e:
            print(f"{op}: {type(e).__name__}: {str(e)[:300]}", file=sys.stderr, flush=True)
            try:
                envia({"erro": str(e) if isinstance(e, Erro) else "operação recusada"})
            except OSError:
                pass


class S(socketserver.ThreadingMixIn, socketserver.UnixStreamServer):
    daemon_threads = True


if __name__ == "__main__":
    os.umask(0o007)
    for d in (ESTADO, BACKUPS, CONTAS):
        d.mkdir(parents=True, exist_ok=True, mode=0o700)
    for s in ("ws", "casas"):
        (DADOS / s).mkdir(exist_ok=True, mode=0o750); os.chown(DADOS / s, 0, HUB.pw_gid)
    orf = subprocess.run(["docker", "ps", "-q", "--filter", f"label={ROTULO}"], capture_output=True, text=True).stdout.split()
    if orf:
        subprocess.run(["docker", "kill", *orf], capture_output=True)
    for c in (DADOS / "casas").iterdir():   # queda no meio de uma execução: apaga a cópia do login (a renovação já foi guardada pelo vigia)
        shutil.rmtree(c, ignore_errors=True)
    for c in DADOS.glob("ws/*/previa/*.*"):   # exportação de prévia interrompida por queda
        if re.fullmatch(r"[0-9a-f]{40}\.\d+", c.name): shutil.rmtree(c, ignore_errors=True)
    for c in DADOS.glob("ws/*/t/*.fim"): shutil.rmtree(c, ignore_errors=True)
    recupera()
    if os.path.exists(SOCK):
        os.unlink(SOCK)
    with S(SOCK, H) as s:
        os.chown(SOCK, 0, HUB.pw_gid); os.chmod(SOCK, 0o660)
        s.serve_forever()
