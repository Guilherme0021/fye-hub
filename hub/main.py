"""API do FYE HUB. /fyehub é público (via nginx); /interno só é alcançado pelo painel /admin existente, com segredo de serviço."""
import hashlib, asyncio, hmac, json, mimetypes, os, pathlib, re, secrets, threading, time
from typing import Literal, Optional
from fastapi import APIRouter, Depends, FastAPI, Header, HTTPException, Request, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, Response, StreamingResponse
from starlette.background import BackgroundTask
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
import db, estado, metricas, ordens, limites, orquestrador, seg, triagem
from broker_cli import ErroBroker, chama
from seg import usuario

AQUI = pathlib.Path(__file__).parent
DADOS = pathlib.Path(db.DADOS)
db.inicia(); db.exe("UPDATE aprovacoes SET status='falhou' WHERE status='executando'"); db.exe("DELETE FROM conexoes")   # um login pela metade não sobrevive ao reinício
app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
CSP = "default-src 'self'; script-src 'self'; style-src 'self'; style-src-attr 'unsafe-inline'; img-src 'self' data: blob:; connect-src 'self'; frame-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'; object-src 'none'"
novo_id = lambda: secrets.token_hex(8)
_SSE_LOCK = threading.Lock()
_SSE_LEASES = {}
_SSE_MAX_POR_USUARIO = 2


def _sse_adquire(uid):
    token = secrets.token_urlsafe(18)
    with _SSE_LOCK:
        ativos = _SSE_LEASES.setdefault(uid, set())
        if len(ativos) >= _SSE_MAX_POR_USUARIO:
            if not ativos:
                _SSE_LEASES.pop(uid, None)
            raise HTTPException(429, "Limite de conexões em tempo real atingido.")
        ativos.add(token)
    return token


def _sse_libera(uid, token):
    with _SSE_LOCK:
        ativos = _SSE_LEASES.get(uid)
        if ativos is not None:
            ativos.discard(token)
            if not ativos:
                _SSE_LEASES.pop(uid, None)


@app.middleware("http")
async def cabecalhos(req, call):
    if int(req.headers.get("content-length") or 0) > 25 * 2**20:
        return JSONResponse({"detail": "Arquivo muito grande (máximo 20 MB)."}, 413)
    r = await call(req)
    r.headers.setdefault("Content-Security-Policy", CSP)
    r.headers.setdefault("X-Content-Type-Options", "nosniff")
    r.headers.setdefault("Referrer-Policy", "no-referrer")
    r.headers.setdefault("Cache-Control", "no-store")
    return r


@app.exception_handler(ErroBroker)
async def erro_broker(_, e):
    return JSONResponse({"detail": str(e)}, 409)


pub = APIRouter(prefix="/fyehub")


@pub.get("", response_class=HTMLResponse)
@pub.get("/", response_class=HTMLResponse)
def pagina():
    return (AQUI / "web" / "index.html").read_text()


# ---------------------------------------------------------------- sessão
class Login(BaseModel):
    usuario: str = Field(min_length=1, max_length=64)
    senha: str = Field(min_length=1, max_length=200)


@pub.post("/api/login")
def login(d: Login, req: Request):
    if req.headers.get("sec-fetch-site") not in (None, "same-origin"):
        raise HTTPException(403, "Origem não permitida.")
    tok, csrf = seg.entra(req, d.usuario.strip(), d.senha)
    r = JSONResponse({"csrf": csrf})
    r.set_cookie(seg.COOKIE, tok, max_age=seg.MAXIMO, path="/fyehub", secure=True, httponly=True, samesite="strict")
    return r


@pub.post("/api/sair")
def sair(u=Depends(usuario)):
    db.exe("DELETE FROM sessoes WHERE hash=?", u["sessao"])
    r = JSONResponse({"ok": True}); r.delete_cookie(seg.COOKIE, path="/fyehub")
    return r


class Senha(BaseModel):
    atual: str = Field(max_length=200)
    nova: str = Field(min_length=10, max_length=200)


@pub.post("/api/senha")
def troca_senha(d: Senha, u=Depends(usuario)):
    k = f"s:{u['id']}"
    seg.bloqueio([(k, 6)])
    db.exe("INSERT INTO falhas VALUES(?,?)", k, time.time())
    if not seg.confere(d.atual, u["senha"]):
        raise HTTPException(403, "Senha atual incorreta.")
    db.exe("DELETE FROM falhas WHERE chave=?", k)
    db.exe("UPDATE users SET senha=? WHERE id=?", seg.cria_hash(d.nova), u["id"])
    db.exe("DELETE FROM sessoes WHERE user_id=? AND hash<>?", u["id"], u["sessao"])
    db.auditar(u["usuario"], "trocou_senha", u["id"])
    return {"ok": True}


def perms(u): return {**db.PERMS, **json.loads(u["perms"])}
def lims(u): return {k: json.loads(u["limites"]).get(k, v) for k, v in db.LIMITES.items()}


def exige(u, p, msg="Sua conta não tem essa permissão."):
    if not perms(u).get(p):
        raise HTTPException(403, msg)


def ag_publico(a):
    return {k: a[k] for k in ("id", "nome", "icone", "provedor", "modelo", "plano")} | {"status": limites.status_agente(a), "conectado": bool(a["conectado"] and not a["reconectar"]), "limite_ate": a["limite_ate"] if (a["limite_ate"] or 0) > time.time() else None,
            "conectado_em": a["conectado_em"], "falha": a["ultimo_erro"] if a["verificado"] == 2 or a["reconectar"] else None,
            "conexao": db.um("SELECT estado,url,codigo,erro,em FROM conexoes WHERE agente_id=?", a["id"])}


def meus_agentes(u):
    return db.todos("SELECT * FROM agentes WHERE dono=? ORDER BY prioridade, nome", u["id"]) if perms(u)["agente_proprio"] else []


def pj_publico(p):
    return {k: p[k] for k in ("id", "nome", "descricao", "dominio", "tecnologia", "status", "origem", "versao", "previa_token", "criado")}


def meus_projetos(u):
    if not perms(u)["ver_projetos"]: return []
    pr = perms(u)
    return [pj_publico(p) | {"modificar": limites.pode_modificar(p, pr, u["id"]), "publicar": bool(p["publicar"] and pr["publicar"])} for p in
            db.todos("SELECT p.*, x.modificar, x.publicar FROM projetos p JOIN user_projetos x ON x.projeto_id=p.id AND x.user_id=? WHERE p.status='ativo' AND p.origem NOT IN ('agency','agency_config') ORDER BY p.nome", u["id"])]


@pub.get("/api/eu")
def eu(u=Depends(usuario)):
    d, m = limites.soma("user_id", u["id"], limites.inicio_dia()), limites.soma("user_id", u["id"], limites.inicio_mes())
    return {"csrf": u["csrf"], "nome": u["nome"], "usuario": u["usuario"], "perms": perms(u), "limites": lims(u), "agentes": [ag_publico(a) for a in meus_agentes(u)],
            "projetos": meus_projetos(u), "consumo": {"tokens_dia": d[0], "tokens_mes": m[0], "tarefas_mes": m[1]}}


# ---------------------------------------------------------------- contas dos agentes
# O login é feito na CLI original, no terminal do servidor (deploy/conectar.sh): o HUB nunca recebe senha, código ou token.
MODELO = r"^[A-Za-z0-9][A-Za-z0-9._:\-]{0,80}$"


def conecta(a, ator):
    """Acompanha o login oficial que corre no provisionador e publica o endereço e o código exibidos pela CLI."""
    def estado(e, erro=None, **k): db.exe("INSERT OR REPLACE INTO conexoes VALUES(?,?,?,?,?,?)", a["id"], e, k.get("url"), k.get("codigo"), erro, time.time())
    try:
        chama("conectar", lambda l: estado("codigo", **json.loads(l)), espera=17 * 60, agente=a["id"], provedor=a["provedor"])
        db.exe("DELETE FROM conexoes WHERE agente_id=?", a["id"])   # daqui em diante, o orquestrador testa e libera o agente
    except ErroBroker as e:
        if (db.um("SELECT estado FROM conexoes WHERE agente_id=?", a["id"]) or {}).get("estado") != "cancelada": estado("erro", seg.limpa(str(e))[:300])
    except Exception as e: estado("erro", "falha ao iniciar a conexão"); print("conectar:", type(e).__name__, flush=True)


def meu_agente(u, aid):
    exige(u, "agente_proprio"); a = limites.agente_do_usuario(u["id"], aid)
    if not a: raise HTTPException(404, "Agente não encontrado.")
    return a


@pub.post("/api/agentes/{aid}/conectar")
def conecta_meu(aid: str, u=Depends(usuario)):
    a = meu_agente(u, aid)
    if a["provedor"] != "openai": raise HTTPException(409, "O login do Claude é feito na CLI oficial, pelo Terminal.")
    if limites.ocupado(aid): raise HTTPException(409, f"{a['nome']} está trabalhando. Conecte de novo quando a tarefa terminar.")
    with db.tx():
        c = db.um("SELECT * FROM conexoes WHERE agente_id=?", aid)
        if c and c["estado"] in ("iniciando", "codigo") and time.time() - c["em"] < 900: return {"ok": True}   # já está em andamento
        db.exe("INSERT OR REPLACE INTO conexoes VALUES(?,'iniciando',NULL,NULL,NULL,?)", aid, time.time())
    db.auditar(u["usuario"], "iniciou_conexao", aid)
    threading.Thread(target=conecta, args=(a, u["usuario"]), daemon=True).start()
    return {"ok": True}


@pub.post("/api/agentes/{aid}/cancelar")
def cancela_conexao(aid: str, u=Depends(usuario)):
    meu_agente(u, aid); db.exe("UPDATE conexoes SET estado='cancelada', url=NULL, codigo=NULL WHERE agente_id=?", aid)
    chama("cancelar_login", agente=aid, espera=30)
    return {"ok": True}


@pub.post("/api/agentes/{aid}/testar")
def testa_conexao(aid: str, u=Depends(usuario)):
    a = meu_agente(u, aid)
    if not a["conectado"]: raise HTTPException(409, "Conecte a conta antes de testar.")
    if limites.ocupado(aid): raise HTTPException(409, f"{a['nome']} está trabalhando agora, então a conexão está funcionando.")
    db.exe("UPDATE agentes SET verificado=0, reconectar=0 WHERE id=?", aid)
    return {"ok": True}


def desconecta(a, ator):
    db.exe("UPDATE tarefas SET cancelar=1 WHERE (principal=? OR colaborador=?) AND status NOT IN ('concluida','erro','cancelada','descartada','revisao')", a["id"], a["id"])
    chama("parar_agente", agente=a["id"]); chama("desconectar", agente=a["id"], provedor=a["provedor"], espera=120)
    db.exe("UPDATE agentes SET conectado=0, conectado_em=NULL, plano=NULL, conta=NULL, reconectar=0, limite_ate=NULL WHERE id=?", a["id"])
    db.auditar(ator, "desconectou_conta", a["id"])
    return {"ok": True}


@pub.post("/api/agentes/{aid}/desconectar")
def desconecta_meu(aid: str, u=Depends(usuario)):
    a = db.um("SELECT * FROM agentes WHERE id=? AND dono=?", aid, u["id"])   # desconectar a própria conta é sempre permitido
    if not a: raise HTTPException(404, "Agente não encontrado.")
    return desconecta(a, u["usuario"])


def pj(u, pid, dir_=None):
    p = limites.projeto_do_usuario(u["id"], pid)
    if not p: raise HTTPException(404, "Projeto não encontrado.")
    if dir_ and not p[dir_]: raise HTTPException(403, "Você não tem essa permissão neste projeto.")
    return p


class ProjetoNovo(BaseModel):
    nome: str = Field(min_length=2, max_length=60)
    descricao: str = Field("", max_length=2000)
    dominio: str = Field("", max_length=190)
    tecnologia: Literal["automatica", "html", "node"] = "automatica"


DOM = re.compile(r"(?=.{4,190}\Z)([a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,24}\Z")


@pub.post("/api/projetos")
def cria_projeto(d: ProjetoNovo, u=Depends(usuario)):
    exige(u, "criar_sites", "Sua conta não pode criar sites.")
    dom = d.dominio.strip().lower()
    if dom and not DOM.match(dom): raise HTTPException(422, "Domínio inválido.")
    if dom and db.um("SELECT 1 FROM projetos WHERE dominio=?", dom): raise HTTPException(409, "Domínio já utilizado por outro projeto.")
    pid = novo_id()
    with db.tx():
        if db.um("SELECT COUNT(*) n FROM projetos WHERE dono=? AND status<>'removido' AND origem NOT IN ('agency','agency_config')", u["id"])["n"] >= lims(u)["projetos"]:
            raise HTTPException(409, "Você atingiu o máximo de projetos.")
        db.exe("INSERT INTO projetos(id,nome,descricao,dominio,tecnologia,dono,status,origem,previa_token,criado) VALUES(?,?,?,?,?,?,'criando','novo',?,?)",
               pid, d.nome, d.descricao, dom or None, {"automatica": "automática", "html": "HTML/CSS/JS", "node": "Node (build estático)"}[d.tecnologia], u["id"], secrets.token_urlsafe(24), time.time())
        db.exe("INSERT INTO user_projetos VALUES(?,?,1,1)", u["id"], pid)
    try:
        c = chama("criar", projeto=pid)["commit"]
    except ErroBroker:
        db.exe("DELETE FROM projetos WHERE id=?", pid); raise
    db.exe("UPDATE projetos SET status='ativo', versao=? WHERE id=?", c, pid)
    db.auditar(u["usuario"], "criou_projeto", pid, nome=d.nome)
    return {"id": pid}


@pub.get("/api/projetos/{pid}")
def ve_projeto(pid: str, u=Depends(usuario)):
    p = pj(u, pid)
    try: usado = chama("uso", projeto=pid, espera=30)["mb"]
    except ErroBroker: usado = None
    return pj_publico(p) | {"modificar": p["modificar"], "publicar": p["publicar"], "automatico": orquestrador.auto(p, u["id"]), "armazenamento": {"usado": usado, "cota": db.cota(p, u["limites"])},
        "versoes": db.todos("SELECT id,versao,tipo,backup,em FROM versoes WHERE projeto_id=? ORDER BY id DESC LIMIT 40", pid),
        "aprovacoes": db.todos("SELECT id,tipo,status,criado,decidido FROM aprovacoes WHERE projeto_id=? ORDER BY id DESC LIMIT 20", pid)}


class Publica(BaseModel):
    versao: str = Field(pattern="^[0-9a-f]{40}$")


def pede(tipo, p, u, **dados):
    if db.um("SELECT 1 FROM aprovacoes WHERE tipo=? AND projeto_id=? AND status IN ('pendente','executando')", tipo, p["id"]):
        raise HTTPException(409, "Já existe um pedido igual em andamento.")
    if tipo != "dominio" and db.um("SELECT 1 FROM tarefas WHERE projeto_id=? AND tipo<>'conversa' AND status IN ('preparando','executando','integrando','testando','publicando')", p["id"]):
        raise HTTPException(409, "Há uma tarefa em andamento neste projeto, que publica sozinha ao terminar. Aguarde.")
    db.exe("INSERT INTO aprovacoes(tipo,projeto_id,user_id,dados,criado) VALUES(?,?,?,?,?)", tipo, p["id"], u["id"], json.dumps(dados, ensure_ascii=False), time.time())
    db.auditar(u["usuario"], "pediu_" + tipo, p["id"], **dados)
    if tipo != "dominio" and orquestrador.auto(p, u["id"]):   # deploy automático: executa agora, sem esperar o administrador
        i = db.um("SELECT MAX(id) i FROM aprovacoes WHERE projeto_id=? AND tipo=?", p["id"], tipo)["i"]
        if db.exe("UPDATE aprovacoes SET status='executando' WHERE id=? AND status='pendente'", i).rowcount: threading.Thread(target=executa_pedido, args=(i, u["usuario"]), daemon=True).start()
        return {"pendente": False, "mensagem": "Em execução. O resultado aparece em Pedidos, nesta página."}
    return {"pendente": True, "mensagem": "Pedido enviado ao administrador."}


@pub.post("/api/projetos/{pid}/publicar")
def publica(pid: str, d: Publica, u=Depends(usuario)):
    p = pj(u, pid, "publicar")
    if not db.um("SELECT 1 FROM versoes WHERE projeto_id=? AND versao=? AND tipo='desenvolvimento'", pid, d.versao):
        raise HTTPException(409, "Só é possível publicar uma versão integrada ao projeto.")
    if not p["dir_prod"]:
        raise HTTPException(409, "O projeto ainda não tem domínio. Solicite a configuração do domínio primeiro.")
    return pede("publicar", p, u, versao=d.versao)


class Dominio(BaseModel):
    dominio: str = Field(max_length=190)


@pub.post("/api/projetos/{pid}/dominio")
def dominio(pid: str, d: Dominio, u=Depends(usuario)):
    exige(u, "dominios"); p = pj(u, pid, "modificar"); dom = d.dominio.strip().lower()
    if not DOM.match(dom): raise HTTPException(422, "Domínio inválido.")
    if p["dir_prod"]: raise HTTPException(409, "O projeto já tem domínio.")
    if db.um("SELECT 1 FROM projetos WHERE dominio=? AND id<>?", dom, pid): raise HTTPException(409, "Domínio já utilizado.")
    return pede("dominio", p, u, dominio=dom)


class Restaura(BaseModel):
    versao_id: int


@pub.post("/api/projetos/{pid}/restaurar")
def restaura(pid: str, d: Restaura, u=Depends(usuario)):
    exige(u, "restaurar"); p = pj(u, pid, "publicar")
    x = db.um("SELECT * FROM versoes WHERE id=? AND projeto_id=? AND tipo='producao' AND backup IS NOT NULL", d.versao_id, pid)
    if not x: raise HTTPException(404, "Versão não encontrada.")
    return pede("restaurar", p, u, backup=x["backup"])


# ---------------------------------------------------------------- anexos, conversas e tarefas
EXT = {".zip", ".png", ".jpg", ".jpeg", ".webp", ".gif", ".svg", ".pdf", ".txt", ".md", ".csv", ".json", ".html", ".css", ".js", ".ts", ".php", ".py", ".woff2", ".ico"}


@pub.post("/api/anexos")
async def anexo(arquivo: UploadFile, u=Depends(usuario)):
    exige(u, "enviar_arquivos")
    n = re.sub(r"[^\w.() -]", "_", pathlib.PurePath(arquivo.filename or "arquivo").name)[-90:].lstrip(". -") or "arquivo"
    if pathlib.PurePath(n).suffix.lower() not in EXT: raise HTTPException(422, "Tipo de arquivo não permitido.")
    c = await arquivo.read(20 * 2**20 + 1)
    if len(c) > 20 * 2**20: raise HTTPException(413, "Arquivo maior que 20 MB.")
    d = DADOS / "anexos"; d.mkdir(exist_ok=True, mode=0o750); a = novo_id()
    for x in d.iterdir():
        if x.stat().st_mtime < time.time() - 7 * 86400: x.unlink(missing_ok=True)
    if sum(x.stat().st_size for x in d.iterdir()) > 500 * 2**20: raise HTTPException(507, "Área de anexos cheia; tente mais tarde.")
    (d / a).write_bytes(c); os.chmod(d / a, 0o640)
    (d / (a + ".dono")).write_text(f"{u['id']}\n{n}")
    return {"id": a, "nome": n}


def namespace(u, pid, mission=False):
    if pid != "self":
        pj(u,pid,"modificar")
        return pid
    exige(u, "ver_projetos")
    if not (perms(u)["modificar"] or perms(u)["criar_sites"]):
        raise HTTPException(403, "Sem permissão de escrita em workspace isolado.")
    with db.tx():
        if not mission:
            existing = db.um("SELECT id FROM projetos WHERE dono=? AND origem='agency_config'", u["id"])
            if existing:
                return existing["id"]
        key = novo_id()
        db.exe("INSERT INTO projetos(id,nome,dono,origem,previa_token,criado,deploy_auto) VALUES(?,?,?,?,?,?,0)",
               key,"Missão "+key[:6] if mission else "AI Agency",u["id"],"agency" if mission else "agency_config",secrets.token_urlsafe(24),time.time())
        db.exe("INSERT INTO user_projetos VALUES(?,?,1,0)",u["id"],key)
    return key


@pub.get("/api/radar/{pid}")
def radar_get(pid: str, u=Depends(usuario)):
    import radar
    pid = namespace(u,pid)
    return radar.public(radar.read(u["id"], pid))


@pub.post("/api/radar/{pid}")
def radar_post(pid: str, body: dict, u=Depends(usuario)):
    import radar
    pid = namespace(u,pid)
    try:
        return radar.change(u["id"], pid, body)
    except ValueError as e:
        raise HTTPException(422, str(e)) from e


class PerfilAgency(BaseModel):
    name: str = Field(min_length=1, max_length=48)
    job: str = Field(min_length=1, max_length=1500)
    dept: str = Field(max_length=64)
    avatar: int = Field(ge=0, le=12)
    off: bool = False
    memory: str = Field("", max_length=1500)
    shared: bool = False


class ConfigAgency(BaseModel):
    people: list[PerfilAgency] = Field(min_length=13, max_length=60)
    memory: str = Field("", max_length=4000)


@pub.get("/api/agency/{pid}")
def le_agency(pid: str, u=Depends(usuario)):
    pid = namespace(u,pid)
    row = db.um("SELECT dados FROM agency_config WHERE user_id=? AND projeto_id=?", u["id"], pid)
    return json.loads(row["dados"]) if row else {}


@pub.post("/api/agency/{pid}")
def salva_agency(pid: str, d: ConfigAgency, u=Depends(usuario)):
    pid = namespace(u,pid)
    if len({a.name.strip().casefold() for a in d.people}) != len(d.people):
        raise HTTPException(422, "Use nomes distintos.")
    for a in d.people:
        a.name, a.job, a.memory, a.dept = map(seg.censura, (a.name, a.job, a.memory, a.dept))
        if not a.name.strip() or len(a.name.splitlines()) != 1 or not a.job.strip():
            raise HTTPException(422, "Confira nome e instruções.")
    d.memory = seg.censura(d.memory)
    db.exe("INSERT INTO agency_config VALUES(?,?,?) ON CONFLICT(user_id,projeto_id) DO UPDATE SET dados=excluded.dados",
           u["id"], pid, d.model_dump_json())
    return d


def pede_midia(t):
    """A mídia é o produto do pedido, e não um detalhe de um site, sistema, pesquisa ou texto citado antes."""
    m = re.search(r"\b(videos?|novela|mininovela|filme|imagem|imagens|mp4)\b", t)
    o = re.search(r"\b(ai studio|site|website|pagina|sistema|aplicativo|app|api|software|bot|landing|pesquis\w+|relatorio|roteiro|prompts?)\b", t)
    return bool(m and (not o or m.start() < o.start()))


class NovaTarefa(BaseModel):
    projeto_id: str = Field(max_length=32)
    conversa_id: Optional[str] = Field(None, max_length=32)
    principal: str = Field("", max_length=40)
    requisicao: Optional[str] = Field(None, pattern=r"^[a-zA-Z0-9_-]{16,80}$")
    colaborador: Optional[str] = Field(None, max_length=40)
    modo: Literal["individual", "equipe", "revisao", "automatico", "economico", "colaborativo", "paralelo", "manual"] = "individual"
    papeis: Optional[str] = Field(None, max_length=1000)
    agency: Optional[list[str]] = Field(None, min_length=1, max_length=10)
    agency_mode: Optional[Literal["planejar","executar","autonomo"]] = None
    agency_manual: bool = False
    comando: str = Field(min_length=2, max_length=20000)
    anexos: list[str] = Field([], max_length=10)


def envio_anterior(uid, chave, assinatura):
    if not chave:
        return
    registro = db.um("""SELECT e.assinatura,t.id,t.conversa_id FROM envios e
        JOIN tarefas t ON t.id=e.tarefa_id WHERE e.user_id=? AND e.chave=?""", uid, chave)
    if registro:
        if registro.pop("assinatura") != assinatura:
            raise HTTPException(409, "Identificador de envio já utilizado em outro pedido.")
        return registro


@pub.post("/api/tarefas")
def cria_tarefa(d: NovaTarefa, u=Depends(usuario)):
    assinatura = hashlib.sha256(d.model_dump_json().encode()).hexdigest()
    chave = d.requisicao if not d.agency else None
    independent = bool(d.agency and d.projeto_id == "self")
    writing = independent and d.agency_mode != "planejar"
    if not independent:
        p = pj(u, d.projeto_id, "modificar")
        if p["origem"] in ("agency","agency_config") or d.agency_mode in ("executar","autonomo"):
            raise HTTPException(422, "Inicie uma missão independente.")
    elif d.conversa_id:
        raise HTTPException(422, "Uma nova missão exige uma conversa independente.")
    if d.agency is not None:
        if writing and pede_midia(triagem.limpo(d.comando)):
            raise HTTPException(422, "Abra o AI Studio para produzir mídia e validar o arquivo.")
        if d.anexos and not writing:
            raise HTTPException(422, "Anexos exigem o fluxo de trabalho do chat.")
        try:
            d.papeis = orquestrador.codifica_agency(d.agency)
        except ValueError as e:
            raise HTTPException(422, str(e)) from e
        d.modo, d.colaborador = "individual", None
    elif (d.papeis or "").startswith(orquestrador.AGENCY):
        raise HTTPException(422, "Prefixo reservado em papeis.")
    dinamico = not d.agency and d.modo in ("automatico", "economico", "colaborativo", "paralelo", "revisao", "equipe")
    anterior = envio_anterior(u["id"], chave, assinatura)
    if anterior:
        return anterior
    if dinamico and not d.principal:
        disponiveis = ordens.candidatos(u["id"])
        d.principal = next(iter(disponiveis), None) or next(
            (a["id"] for a in meus_agentes(u) if limites.agente_do_usuario(u["id"], a["id"])), "")
    if not d.principal:
        raise HTTPException(409, "Conecte uma IA autorizada para iniciar.")
    if d.colaborador == d.principal: raise HTTPException(422, "Escolha dois agentes diferentes.")
    if d.colaborador: exige(u, "dois_agentes", "Sua conta não pode usar dois agentes juntos.")
    if d.modo in ("individual","manual","economico") and d.colaborador: raise HTTPException(422, "No modo individual não há colaborador.")
    so_pub = d.agency is None and not d.anexos and triagem.so_publicar(d.comando) and orquestrador.auto(p, u["id"])
    for a in filter(None, (d.principal, d.colaborador)):
        m = limites.motivo_bloqueio(u["id"], a) if not so_pub else None if limites.agente_do_usuario(u["id"], a) else "Agente não disponível para sua conta."
        if m:
            if dinamico and a == d.colaborador:
                d.colaborador = None
                continue
            if not dinamico or not limites.agente_do_usuario(u["id"], a):
                raise HTTPException(409, m)
    if d.anexos:
        exige(u, "enviar_arquivos")
    anx = []
    for i in d.anexos:
        f = DADOS / "anexos" / (i + ".dono")
        if not re.match(r"[0-9a-f]{16}\Z", i) or not f.exists(): raise HTTPException(404, "Anexo não encontrado.")
        dono, n = f.read_text().split("\n", 1)
        if int(dono) != u["id"]: raise HTTPException(404, "Anexo não encontrado.")
        anx.append({"id": i, "nome": n})
    if independent:
        if anx:
            exige(u,"enviar_arquivos")
        if db.um("SELECT COUNT(*) n FROM tarefas WHERE user_id=? AND status='fila'",u["id"])["n"] >= 10:
            raise HTTPException(429,"Fila cheia.")
        d.projeto_id = namespace(u,"self",True)
        p = pj(u,d.projeto_id,"modificar")
        try:
            commit = chama("criar",projeto=d.projeto_id)["commit"]
        except ErroBroker:
            db.exe("DELETE FROM projetos WHERE id=?",d.projeto_id)
            raise
        db.exe("UPDATE projetos SET versao=? WHERE id=?",commit,d.projeto_id)
    papo = not writing and (d.agency is not None or triagem.conversa(d.comando, "individual" if d.modo in ("automatico","manual","economico") else d.modo, bool(anx)))
    x, cota = chama("uso", projeto=d.projeto_id) if not papo and not so_pub else None, db.cota(p, u["limites"])   # conversa não grava nada no projeto
    falta = x and x["repo"] * (2 if d.colaborador and d.modo in ("equipe", "automatico") else 1)   # cópia de trabalho de cada agente
    if x and x["mb"] + falta > cota:
        raise HTTPException(409, f"Armazenamento do projeto insuficiente: usa {x['mb']} MB, esta tarefa precisa de mais {falta} MB e a cota é de {cota} MB. O administrador pode aumentar em FYE HUB, Projetos, Cota.")
    if x and x["livre"] - falta < x["reserva"]:
        raise HTTPException(409, f"A VPS está com pouco espaço em disco ({x['livre']} MB livres; {x['reserva']} MB são reservados). A tarefa não foi enviada.")
    t = novo_id()
    with db.tx():
        anterior = envio_anterior(u["id"], chave, assinatura)
        if anterior:
            return anterior
        if db.um("SELECT COUNT(*) n FROM tarefas WHERE user_id=? AND status='fila'", u["id"])["n"] >= 10: raise HTTPException(429, "Muitas tarefas na fila.")
        c = d.conversa_id
        if c:
            if not db.um("SELECT 1 FROM conversas WHERE id=? AND user_id=? AND projeto_id=?", c, u["id"], d.projeto_id): raise HTTPException(404, "Conversa não encontrada.")
            db.exe("UPDATE conversas SET arquivada=NULL WHERE id=?", c)   # voltou a ser usada
        else:
            c = novo_id()
            db.exe("INSERT INTO conversas(id,user_id,projeto_id,titulo,criado) VALUES(?,?,?,?,?)", c, u["id"], d.projeto_id, " ".join(d.comando.split())[:70], time.time())
        db.exe("INSERT INTO tarefas(id,user_id,projeto_id,conversa_id,principal,colaborador,modo,papeis,comando,anexos,status,criado,tipo) VALUES(?,?,?,?,?,?,?,?,?,?,'fila',?,?)",
               t, u["id"], d.projeto_id, c, d.principal, d.colaborador, d.modo, d.papeis, d.comando, json.dumps(anx, ensure_ascii=False), time.time(), "publicacao" if so_pub else "conversa" if papo else "trabalho")
        if chave:
            db.exe("INSERT INTO envios VALUES(?,?,?,?)", u["id"], chave, assinatura, t)
        if d.agency:
            if writing:
                db.exe("UPDATE tarefas SET tipo=? WHERE id=?", "agency_auto" if d.agency_mode=="autonomo" else "agency_run",t)
            db.exe("INSERT INTO agency_control(tid,manual) VALUES(?,?)", t, int(d.agency_manual))
    db.auditar(u["usuario"], "enviou_tarefa", t, projeto=d.projeto_id, principal=d.principal, colaborador=d.colaborador, modo=d.modo, comando=seg.limpa(d.comando)[:2000])
    return {"id": t, "conversa_id": c}


COLS = "id,projeto_id,conversa_id,principal,colaborador,modo,comando,status,erro,criado,inicio,fim,base,final,resumo,arquivos,anexos"


def tar(u, tid):
    t = db.um("SELECT * FROM tarefas WHERE id=? AND user_id=?", tid, u["id"])
    if not t: raise HTTPException(404, "Tarefa não encontrada.")
    pj(u, t["projeto_id"])
    return t


def ids_proj(u):
    ids = {p["id"] for p in meus_projetos(u)}
    if perms(u)["ver_projetos"]:
        ids.update(p["id"] for p in db.todos("SELECT id FROM projetos WHERE origem='agency' AND dono=? AND status='ativo'",u["id"]))
    return ids


@pub.get("/api/conversas")
def conversas(u=Depends(usuario)):
    ok = ids_proj(u)
    return [c for c in db.todos("SELECT c.*, p.nome projeto, COALESCE((SELECT MAX(COALESCE(t.fim,t.criado)) FROM tarefas t WHERE t.conversa_id=c.id), c.criado) uso FROM conversas c JOIN projetos p ON p.id=c.projeto_id WHERE c.user_id=? ORDER BY uso DESC LIMIT 400", u["id"]) if c["projeto_id"] in ok]


@pub.get("/api/conversas/{cid}")
def conversa(cid: str, u=Depends(usuario)):
    c = db.um("SELECT * FROM conversas WHERE id=? AND user_id=?", cid, u["id"])
    if not c or c["projeto_id"] not in ids_proj(u): raise HTTPException(404, "Conversa não encontrada.")
    ts = db.todos(f"SELECT {COLS} FROM tarefas WHERE conversa_id=? ORDER BY criado", cid)
    for t in ts:
        t["ordens"] = [ordens.publica(x) for x in ordens.lista(t["id"])]
        result = db.um("SELECT data FROM agency_delivery WHERE tid=?",t["id"])
        if result:
            t["delivery"] = json.loads(result["data"])
    for step in db.todos("SELECT s.tid,s.idx,s.result FROM agency_steps s JOIN tarefas t ON t.id=s.tid WHERE t.conversa_id=? AND t.user_id=?",cid,u["id"]):
        for t in ts:
            if t["id"] == step["tid"]:
                t.setdefault("steps", {})[step["idx"]] = step["result"]
    for t in ts:
        t["eventos"] = db.todos("SELECT id,agente_id,tipo,texto,em FROM (SELECT * FROM eventos WHERE tarefa_id=? AND tipo NOT IN ('saida','falhou') ORDER BY id DESC LIMIT 500) ORDER BY id", t["id"])
        for evento in t["eventos"]:
            evento["texto"] = ordens.publica_json(evento["texto"]) if evento["tipo"] == "ordem" else seg.censura(evento["texto"])
    return c | {"tarefas": ts}


def minha_conversa(u, cid):
    c = db.um("SELECT * FROM conversas WHERE id=? AND user_id=?", cid, u["id"])
    if not c: raise HTTPException(404, "Conversa não encontrada.")
    return c


class Favorita(BaseModel):
    favorita: bool


@pub.post("/api/conversas/{cid}/favorita")
def favorita(cid: str, d: Favorita, u=Depends(usuario)):
    c = minha_conversa(u, cid)
    pj(u, c["projeto_id"])
    db.exe("UPDATE conversas SET favorita=? WHERE id=? AND user_id=?", d.favorita, cid, u["id"])
    return {"ok": True, "favorita": d.favorita}


class Titulo(BaseModel):
    titulo: str = Field(min_length=1, max_length=120)


@pub.post("/api/conversas/{cid}/renomear")
def renomeia(cid: str, d: Titulo, u=Depends(usuario)):
    minha_conversa(u, cid); t = " ".join(d.titulo.split())
    if not t: raise HTTPException(422, "Escreva um nome.")
    db.exe("UPDATE conversas SET titulo=? WHERE id=?", t, cid)
    return {"titulo": t}


class Arquiva(BaseModel):
    arquivada: bool


@pub.post("/api/conversas/{cid}/arquivar")
def arquiva(cid: str, d: Arquiva, u=Depends(usuario)):
    minha_conversa(u, cid); db.exe("UPDATE conversas SET arquivada=? WHERE id=?", time.time() if d.arquivada else None, cid)
    return {"ok": True}


@pub.post("/api/conversas/{cid}/excluir")
def exclui(cid: str, u=Depends(usuario)):
    """Apaga mensagens e tarefas da conversa. Versões do projeto, consumo e auditoria ficam."""
    minha_conversa(u, cid)
    with db.tx():
        ts = db.todos("SELECT id,projeto_id,status FROM tarefas WHERE conversa_id=?", cid)
        if any(t["status"] in ("fila", "preparando", "executando", "integrando", "testando", "publicando") for t in ts): raise HTTPException(409, "Há uma tarefa em andamento nesta conversa. Interrompa antes de excluir.")
        for t in ts:
            for x in ("eventos", "execucoes", "parciais", "saidas"): db.exe(f"DELETE FROM {x} WHERE tarefa_id=?", t["id"])
        db.exe("DELETE FROM tarefas WHERE conversa_id=?", cid); db.exe("DELETE FROM conversas WHERE id=?", cid)
    db.auditar(u["usuario"], "excluiu_conversa", cid, tarefas=len(ts))
    for t in ts:
        if t["status"] == "revisao":   # a cópia que esperava decisão perde o sentido
            try: chama("limpar", projeto=t["projeto_id"], tarefa=t["id"], espera=60)
            except ErroBroker: pass
    return {"ok": True}


TERMINAL = ("ordem", "comando", "saida", "falhou", "teste", "fye", "aviso", "erro", "arquivo", "leitura")


@pub.get("/api/terminal")
def terminal(u=Depends(usuario)):
    """Últimos registros reais dos agentes do usuário; o restante chega por /api/eventos."""
    ok = ids_proj(u)
    r = db.todos(f"SELECT e.id,e.tarefa_id,e.agente_id,e.tipo,e.texto,e.em,t.conversa_id,t.projeto_id,p.nome projeto FROM eventos e JOIN tarefas t ON t.id=e.tarefa_id JOIN projetos p ON p.id=t.projeto_id WHERE t.user_id=? AND e.tipo IN {TERMINAL} ORDER BY e.id DESC LIMIT 200", u["id"])
    for item in r:
        if item["tipo"] == "ordem":
            item["texto"] = ordens.publica_json(item["texto"])
        else:
            item["texto"] = seg.censura(item["texto"])
    return [x for x in reversed(r) if x["projeto_id"] in ok]


@pub.get("/api/metricas")
def consumo_workspace(projeto: Optional[str] = None, conversa: Optional[str] = None,
                      tarefa: Optional[str] = None, u=Depends(usuario)):
    exige(u, "ver_projetos")
    try:
        return metricas.resumo(u["id"], projeto, conversa, tarefa)
    except PermissionError:
        raise HTTPException(404, "Escopo não encontrado.")


@pub.get("/api/estado")
def estado_workspace(u=Depends(usuario)):
    pulso = (db.um("SELECT em FROM pulso WHERE id=1") or {}).get("em")
    agora = time.time()
    visiveis = ids_proj(u)
    tarefas = db.todos("""SELECT projeto_id,status FROM tarefas WHERE user_id=? AND
        status IN ('fila','preparando','executando','integrando','testando','publicando')""", u["id"])
    estados = [t["status"] for t in tarefas if t["projeto_id"] in visiveis]
    fila = estados.count("fila")
    host = estado.amostra() if perms(u)["monitorar_servidor"] else dict(cpu=None, ram=None, disco=None)
    return dict(online=bool(pulso and agora-pulso < 45), pulso=pulso, em=agora,
                fila=fila, executando=len(estados)-fila, **host)


@pub.get("/api/workspace")
def workspace(u=Depends(usuario)):
    """Espaço ocupado e cota somados dos projetos do usuário."""
    mb = cota = 0
    for p in meus_projetos(u):
        try: mb += chama("uso", projeto=p["id"], espera=30)["mb"]
        except ErroBroker: return {"mb": None, "cota": None}
        cota += db.cota(db.um("SELECT cota_mb FROM projetos WHERE id=?", p["id"]), u["limites"])
    return {"mb": mb, "cota": cota}


@pub.get("/api/historico")
def historico(u=Depends(usuario)):
    ok = ids_proj(u)
    return [t for t in db.todos("SELECT t.id,t.conversa_id,t.projeto_id,p.nome projeto,t.principal,t.colaborador,t.modo,t.comando,t.status,t.criado,t.fim, t.papeis LIKE 'fye:agency:v1:%' agency, (SELECT COALESCE(SUM(tok_in+tok_out),0) FROM consumo c WHERE c.tarefa_id=t.id) tokens FROM tarefas t JOIN projetos p ON p.id=t.projeto_id WHERE t.user_id=? ORDER BY t.criado DESC LIMIT 200", u["id"]) if t["projeto_id"] in ok]


@pub.get("/api/delivery/{tid}/{name:path}")
def delivery(tid: str, name: str, u=Depends(usuario)):
    t = tar(u,tid)
    row = db.um("SELECT data FROM agency_delivery WHERE tid=?",tid)
    if not row or not any(f["name"] == name for f in json.loads(row["data"])["files"]):
        raise HTTPException(404)
    root = (DADOS/"ws"/t["projeto_id"]/"previa"/t["final"]).resolve()
    f = (root/name).resolve()
    if not f.is_relative_to(root) or not f.is_file():
        raise HTTPException(404)
    return FileResponse(f,filename=f.name,media_type="application/octet-stream",headers={"Content-Security-Policy":"sandbox; default-src 'none'"})


@pub.post("/api/tarefas/{tid}/agency/{action}")
def agency_control(tid: str, action: Literal["pause","resume"], u=Depends(usuario)):
    with db.tx():
        t = tar(u, tid)
        pj(u, t["projeto_id"], "modificar")
        if t["fim"] or t["cancelar"] or not db.um("SELECT tid FROM agency_control WHERE tid=?",tid):
            raise HTTPException(409, "Missão indisponível.")
        paused = int(action == "pause")
        db.exe("UPDATE agency_control SET paused=? WHERE tid=?", paused, tid)
        db.evento(tid, "agency_control", action)
        db.auditar(u["usuario"], "agency_"+action, tid)
    return {"paused": paused}


@pub.post("/api/tarefas/{tid}/parar")
def para(tid: str, u=Depends(usuario)):
    t = db.um("SELECT * FROM tarefas WHERE id=? AND user_id=?", tid, u["id"])
    if not t: raise HTTPException(404, "Tarefa não encontrada.")
    db.exe("UPDATE tarefas SET cancelar=1 WHERE id=? AND status NOT IN ('concluida','erro','cancelada','descartada','revisao')", tid)
    db.auditar(u["usuario"], "cancelou_tarefa", tid)
    return {"ok": True}


@pub.get("/api/tarefas/{tid}/diff")
def diff(tid: str, u=Depends(usuario)):
    t = tar(u, tid)
    if not t["base"] or not t["final"]: return {"diff": ""}
    try: return {"diff": seg.censura(chama("diff", projeto=t["projeto_id"], tarefa=tid, papel="a", base=t["base"], final=t["final"])["diff"])}
    except ErroBroker: return {"diff": "", "aviso": "A área desta tarefa já foi arquivada; use as versões do projeto."}


class ConsultaConsole(BaseModel):
    comando: Literal["ajuda", "status", "arquivos", "testes", "checkpoint", "diff"]


@pub.post("/api/tarefas/{tid}/console")
def console(tid: str, d: ConsultaConsole, u=Depends(usuario)):
    """Comandos de leitura do Hub. Nada informado no terminal é executado no host."""
    exige(u, "terminal_interativo")
    t = tar(u, tid)
    op = d.comando
    db.auditar(u["usuario"], "consulta_console", tid, comando=op)
    if op == "ajuda":
        texto = "status · arquivos · testes · checkpoint · diff · ajuda"
    elif op == "status":
        texto = f"{tid} · {t['status']} · {t['modo']} · {t['principal']}"
    elif op == "arquivos":
        texto = "\n".join(json.loads(t["arquivos"] or "[]")) or "Sem arquivos registrados."
    elif op == "testes":
        registros = db.todos("SELECT texto FROM eventos WHERE tarefa_id=? AND tipo='teste' ORDER BY id DESC LIMIT 30", tid)
        texto = "\n".join(x["texto"] for x in reversed(registros)) or "Sem testes registrados."
    elif op == "checkpoint":
        texto = t["final"] or t["base"] or "Sem checkpoint registrado."
    else:
        registro = diff(tid, u)
        texto = registro["diff"] or registro.get("aviso") or "Nenhuma alteração disponível."
    return {"texto": seg.censura(texto)[:64000]}


class Decide(BaseModel):
    aceitar: bool


@pub.post("/api/tarefas/{tid}/decidir")
def decide(tid: str, d: Decide, u=Depends(usuario)):
    t = tar(u, tid); pj(u, t["projeto_id"], "modificar")
    if d.aceitar and db.um("SELECT 1 FROM tarefas WHERE projeto_id=? AND tipo<>'conversa' AND status IN ('preparando','executando','integrando','testando','publicando')", t["projeto_id"]): raise HTTPException(409, "Há uma tarefa em andamento neste projeto. Aguarde ela terminar.")
    if not db.exe("UPDATE tarefas SET status=?, fim=? WHERE id=? AND status='revisao'", "concluida" if d.aceitar else "descartada", time.time(), tid).rowcount:
        raise HTTPException(409, "Esta tarefa não aguarda decisão.")
    if d.aceitar:
        try: orquestrador.aceita(t)
        except ErroBroker:
            db.exe("UPDATE tarefas SET status='revisao' WHERE id=?", tid); raise
    db.auditar(u["usuario"], "aceitou_com_falha" if d.aceitar else "descartou", tid)
    orquestrador.libera(t)
    return {"ok": True}


def centro(cond="", *a):
    """Estado real das execuções, para o FYE CENTER."""
    ts = db.todos(f"SELECT t.id,t.status,t.modo,t.comando,t.principal,t.colaborador,t.criado,t.inicio,t.fim,t.user_id,t.conversa_id,t.tipo,p.nome projeto,p.id projeto_id, (SELECT x.agente_id FROM execucoes x WHERE x.tarefa_id=t.id ORDER BY x.inicio DESC LIMIT 1) ultimo FROM tarefas t JOIN projetos p ON p.id=t.projeto_id WHERE (t.status IN ('fila','preparando','executando','integrando','testando','publicando','revisao') OR t.fim>?) {cond} ORDER BY t.criado DESC LIMIT 60", time.time() - 40, *a)
    for t in ts:
        t["agentes"] = db.todos("SELECT e.agente_id, a.nome, e.atividade, e.inicio FROM execucoes e LEFT JOIN agentes a ON a.id=e.agente_id WHERE e.tarefa_id=? AND e.estado='ativa'", t["id"])
        t["comando"] = t["comando"][:160]
        if t["status"] == "fila": t["espera"] = motivo_fila(t)
    return ts


def motivo_fila(t):
    """Por que a tarefa ainda não começou, com base no que está ativo agora."""
    if db.um("SELECT tid FROM agency_control WHERE tid=? AND paused=1", t["id"]):
        return "Missão pausada entre etapas"
    a = db.um("SELECT * FROM agentes WHERE id=?", t["principal"])
    if a and (a["limite_ate"] or 0) > time.time(): return f"{a['nome']} atingiu o limite; recomeça após a renovação"
    if a and limites.ocupado(a["id"]): return f"{a['nome']} está terminando outra tarefa"
    if t["tipo"] != "conversa" and db.um("SELECT 1 FROM tarefas WHERE projeto_id=? AND tipo<>'conversa' AND status IN ('preparando','executando','integrando','testando','publicando')", t["projeto_id"]): return "aguardando a tarefa em andamento neste projeto"
    return "começa em instantes" if time.time() - t["criado"] < 15 else "aguardando vaga"


@pub.get("/api/centro")
def fye_center(u=Depends(usuario)):
    ok = ids_proj(u)
    return {"tarefas": [t for t in centro("AND t.user_id=?", u["id"]) if t["projeto_id"] in ok], "agentes": [ag_publico(a) for a in meus_agentes(u)]}


@pub.get("/api/eventos")
async def eventos(req: Request, desde: int = 0, u=Depends(usuario)):
    """Server-Sent Events. A sessão é reconferida a cada volta, então o bloqueio também derruba a conexão."""
    lease = _sse_adquire(u["id"])
    try: desde = max(desde, int(req.headers.get("last-event-id") or 0))
    except ValueError: pass

    def novos(ult):
        # Verificar a sessão e os projetos antes de cada lote, inclusive na retomada.
        v = usuario(req)
        uid = v["id"]
        if not perms(v)["ver_projetos"]:
            raise HTTPException(403, "Acesso ao workspace revogado.")
        escopo = """ JOIN projetos p ON p.id=t.projeto_id AND p.status='ativo'
            WHERE t.user_id=? AND ((p.origem='agency' AND p.dono=t.user_id)
            OR EXISTS (SELECT 1 FROM user_projetos up WHERE up.user_id=t.user_id AND up.projeto_id=p.id)) """
        evs = db.todos("""SELECT e.id,e.tarefa_id,e.agente_id,e.tipo,e.texto,e.em,t.conversa_id,t.projeto_id,p.nome projeto
            FROM eventos e JOIN tarefas t ON t.id=e.tarefa_id""" + escopo + "AND e.id>? ORDER BY e.id LIMIT 200", uid, ult)
        ps = db.todos("""SELECT x.tarefa_id,x.agente_id,x.texto,x.em,t.conversa_id
            FROM parciais x JOIN tarefas t ON t.id=x.tarefa_id""" + escopo, uid)
        sds = db.todos("""SELECT s.*,p.nome projeto FROM saidas s JOIN tarefas t ON t.id=s.tarefa_id""" + escopo, uid)
        for item in evs + ps + sds:
            if item.get("tipo") == "ordem":
                item["texto"] = ordens.publica_json(item["texto"])
            elif item.get("tipo") in ("saida","falhou","comando","teste",None):
                item["texto"] = seg.censura(item["texto"])
        return evs, ps, sds

    def busca():
        v = usuario(req)
        return fye_center(v)["tarefas"], {"agentes": [ag_publico(a) for a in meus_agentes(v)], "projetos": meus_projetos(v), "online": time.time() - (db.um("SELECT em FROM pulso") or {"em": 0})["em"] < 45}

    async def fluxo_conteudo():
        ult, ant, mapa, pulso, escrita, volta, telas = desde, "", "", time.time(), {}, 0, {}
        if not ult:
            ult = (await run_in_threadpool(db.um, "SELECT COALESCE(MAX(id),0) m FROM eventos"))["m"]
        yield "retry: 3000\n\n"
        while not await req.is_disconnected():
            try:
                evs, ps, sds = await run_in_threadpool(novos, ult)
            except HTTPException:
                yield "event: saiu\ndata: {}\n\n"
                return
            for e in evs:
                ult = e["id"]; yield f"id: {ult}\nevent: ev\ndata: {json.dumps(e, ensure_ascii=False)}\n\n"
            agora = {p["tarefa_id"]: p["em"] for p in ps}
            for p in ps:   # a resposta aparece enquanto é escrita
                if escrita.get(p["tarefa_id"]) != p["em"]: yield f"event: parcial\ndata: {json.dumps(p, ensure_ascii=False)}\n\n"
            for k in escrita.keys() - agora.keys(): yield f"event: parcial\ndata: {json.dumps({'tarefa_id': k, 'texto': ''})}\n\n"
            escrita = agora
            agora = {f"{s['tarefa_id']} {s['agente_id']}": s["em"] for s in sds}   # saída de comandos em andamento
            for s in sds:
                if telas.get(f"{s['tarefa_id']} {s['agente_id']}") != s["em"]: yield f"event: saida\ndata: {json.dumps(s, ensure_ascii=False)}\n\n"
            for k in telas.keys() - agora.keys(): yield f"event: saida\ndata: {json.dumps(dict(zip(('tarefa_id', 'agente_id'), k.split(' ')), texto=''))}\n\n"
            telas = agora
            if volta % 3 == 0:
                try: c, m = await run_in_threadpool(busca)
                except HTTPException:
                    yield "event: saiu\ndata: {}\n\n"; return
                j = json.dumps(m, ensure_ascii=False)
                if j != mapa: mapa = j; yield f"event: mapa\ndata: {j}\n\n"
                j = json.dumps(c, ensure_ascii=False)
                if j != ant: ant = j; yield f"event: centro\ndata: {j}\n\n"
                elif time.time() - pulso > 20: pulso = time.time(); yield ": ok\n\n"
            volta += 1; await asyncio.sleep(.35)
    async def fluxo():
        try:
            async for bloco in fluxo_conteudo():
                yield bloco
        finally:
            _sse_libera(u["id"], lease)

    return StreamingResponse(fluxo(), media_type="text/event-stream",
                             headers={"X-Accel-Buffering": "no", "Cache-Control": "no-store, no-transform"},
                             background=BackgroundTask(_sse_libera, u["id"], lease))


# ---------------------------------------------------------------- prévia (origem opaca: o site gerado não alcança a sessão do HUB)
@pub.get("/previa/{token}/{commit}/{cam:path}")
def previa(token: str, commit: str, cam: str):
    p = db.um("SELECT id FROM projetos WHERE previa_token=? AND status='ativo'", token)
    if not p or not re.match(r"[0-9a-f]{40}\Z", commit): raise HTTPException(404)
    raiz = (DADOS / "ws" / p["id"] / "previa" / commit).resolve()
    if not raiz.is_dir():
        if not db.um("SELECT 1 FROM versoes WHERE projeto_id=? AND versao=?", p["id"], commit): raise HTTPException(404)
        chama("previa", projeto=p["id"], commit=commit)
    f = (raiz / cam).resolve()
    if not f.is_relative_to(raiz): raise HTTPException(404)
    if f.is_dir() and not cam.endswith("/") and cam:
        return Response(status_code=307, headers={"Location": f"/fyehub/previa/{token}/{commit}/{cam}/"})
    if f.is_dir():
        f = next((x for x in (f / "index.html", f / "dist/index.html", f / "public/index.html") if x.is_file()), None)
        if f and f.parent != (raiz / cam).resolve():
            return Response(status_code=307, headers={"Location": f"/fyehub/previa/{token}/{commit}/{f.parent.relative_to(raiz)}/"})
    if not f or not f.is_file():
        return HTMLResponse("<meta charset=utf-8><p style='font:16px system-ui;padding:2rem'>Esta versão não tem página estática para pré-visualizar.</p>", 404)
    tipo = mimetypes.guess_type(f.name)[0] or "text/plain"
    if f.suffix in (".php", ".py", ".ts", ".tsx", ".jsx"): tipo = "text/plain"
    return FileResponse(f, media_type=tipo, headers={"Content-Security-Policy": "sandbox allow-scripts allow-forms allow-modals allow-popups; frame-ancestors 'self'", "Access-Control-Allow-Origin": "*", "X-Robots-Tag": "noindex"})


import studio
studio.liga(pub, cria_tarefa, NovaTarefa, exige)
app.include_router(pub)

# ================================================================ administração (usada só pelo painel /admin existente)
def interno(x_fyehub_interno: str = Header("")):
    with open(os.environ.get("FYEHUB_INTERNO", "/etc/fyehub/interno.key")) as f:
        if not hmac.compare_digest(x_fyehub_interno, f.read().strip()): raise HTTPException(404)


adm = APIRouter(prefix="/interno", dependencies=[Depends(interno)])


class Usuario(BaseModel):
    nome: str = Field(min_length=1, max_length=80)
    usuario: str = Field(pattern=r"^[A-Za-z0-9._\-]{3,40}$")
    email: Optional[str] = Field(None, max_length=190)
    senha: Optional[str] = Field(None, min_length=10, max_length=200)
    ativo: bool = True
    perms: dict[str, bool] = {}
    limites: dict[str, float] = {}
    projetos: list[dict] = []


def troca_previas(pids):
    """Links de prévia já conhecidos deixam de valer quando alguém perde o acesso."""
    for p in pids: db.exe("UPDATE projetos SET previa_token=? WHERE id=?", secrets.token_urlsafe(24), p)


def projetos_de(uid): return {x["projeto_id"] for x in db.todos("SELECT projeto_id FROM user_projetos WHERE user_id=?", uid)}


def grava_usuario(d: Usuario, uid=None):
    pr = {k: bool(d.perms.get(k, v)) for k, v in db.PERMS.items()}
    li = {}
    for k, v in db.LIMITES.items():
        x = d.limites.get(k, v)
        if not 0 <= x <= db.TETO[k]: raise HTTPException(422, f"Limite fora da faixa: {k} (máximo {db.TETO[k]}).")
        li[k] = x if isinstance(v, float) else int(x)
    with db.tx():
        if db.um("SELECT 1 FROM users WHERE usuario=? AND id<>?", d.usuario, uid or 0): raise HTTPException(409, "Este usuário já existe.")
        if uid:
            if not db.um("SELECT 1 FROM users WHERE id=?", uid): raise HTTPException(404, "Usuário não encontrado.")
            db.exe("UPDATE users SET nome=?,usuario=?,email=?,ativo=?,perms=?,limites=? WHERE id=?", d.nome, d.usuario, d.email or None, d.ativo, json.dumps(pr), json.dumps(li), uid)
            if d.senha: db.exe("UPDATE users SET senha=? WHERE id=?", seg.cria_hash(d.senha), uid)
            if d.senha or not d.ativo: db.exe("DELETE FROM sessoes WHERE user_id=?", uid)
        else:
            if not d.senha: raise HTTPException(422, "Defina uma senha com pelo menos 10 caracteres.")
            uid = db.exe("INSERT INTO users(nome,usuario,email,senha,ativo,criado,perms,limites) VALUES(?,?,?,?,?,?,?,?)", d.nome, d.usuario, d.email or None, seg.cria_hash(d.senha), d.ativo, time.time(), json.dumps(pr), json.dumps(li)).lastrowid
        antes = projetos_de(uid)
        db.exe("DELETE FROM user_projetos WHERE user_id=?", uid)
        for p in {x.get("id"): x for x in d.projetos}.values():
            db.exe("INSERT INTO user_projetos SELECT ?, id, ?, ? FROM projetos WHERE id=?", uid, bool(p.get("modificar")), bool(p.get("publicar")), str(p.get("id")))
        troca_previas(antes if not d.ativo or not pr["ver_projetos"] else antes - projetos_de(uid))
        db.auditar("admin", "salvou_usuario", uid, usuario=d.usuario, ativo=d.ativo, perms=pr, limites=li, projetos=d.projetos, trocou_senha=bool(d.senha))
    return {"id": uid}


@adm.get("/usuarios")
def a_usuarios():
    out = []
    for u in db.todos("SELECT * FROM users ORDER BY nome"):
        m = limites.soma("user_id", u["id"], limites.inicio_mes())
        out.append({k: u[k] for k in ("id", "nome", "usuario", "email", "ativo", "criado", "ultimo_acesso")} | {"perms": perms(u), "limites": lims(u), "tokens_mes": m[0],
            "agentes": [x["nome"] for x in db.todos("SELECT nome FROM agentes WHERE dono=? ORDER BY nome", u["id"])],
            "projetos": [{"id": x["projeto_id"], "modificar": bool(x["modificar"]), "publicar": bool(x["publicar"])} for x in db.todos("SELECT * FROM user_projetos WHERE user_id=?", u["id"])]})
    return {"usuarios": out, "teto": db.TETO, "padrao_perms": db.PERMS, "padrao_limites": db.LIMITES}


@adm.post("/usuarios")
def a_cria(d: Usuario): return grava_usuario(d)


@adm.put("/usuarios/{uid}")
def a_edita(uid: int, d: Usuario): return grava_usuario(d, uid)


class Bloqueio(BaseModel):
    ativo: bool


@adm.post("/usuarios/{uid}/status")
def a_status(uid: int, d: Bloqueio):
    if not db.exe("UPDATE users SET ativo=? WHERE id=?", d.ativo, uid).rowcount: raise HTTPException(404, "Usuário não encontrado.")
    if not d.ativo:
        db.exe("DELETE FROM sessoes WHERE user_id=?", uid); troca_previas(projetos_de(uid))
    db.auditar("admin", "ativou_usuario" if d.ativo else "bloqueou_usuario", uid)
    return {"ok": True}


@adm.get("/agentes")
def a_agentes():
    out, contas = [], {}
    for a in db.todos("SELECT a.*, u.usuario dono_nome FROM agentes a LEFT JOIN users u ON u.id=a.dono ORDER BY a.prioridade, a.nome"):
        d, m = limites.soma("agente_id", a["id"], limites.inicio_dia()), limites.soma("agente_id", a["id"], limites.inicio_mes())
        out.append({k: a[k] for k in ("id", "nome", "icone", "provedor", "modelo", "ativo", "manutencao", "bloqueado", "prioridade", "plano", "dono", "dono_nome", "ultimo_erro", "erro_em", "ultimo_ok")} | ag_publico(a)
                   | {"tokens_hoje": d[0], "tokens_no_mes": m[0]})
        if a["conta"]: contas.setdefault(a["conta"], []).append(a["nome"])
    return {"agentes": out, "mesma_conta": [v for v in contas.values() if len(v) > 1]}   # a mesma assinatura em dois agentes divide o mesmo limite


class AgenteAdm(BaseModel):
    nome: str = Field(min_length=1, max_length=40)
    icone: str = Field("●", max_length=4)
    modelo: str = Field("", max_length=80)
    ativo: bool = False
    manutencao: bool = False
    prioridade: int = Field(5, ge=1, le=9)


def ag_adm(aid):
    a = db.um("SELECT * FROM agentes WHERE id=?", aid)
    if not a: raise HTTPException(404, "Agente não encontrado.")
    return a


@adm.put("/agentes/{aid}")
def a_agente(aid: str, d: AgenteAdm):
    ag_adm(aid)
    if d.modelo and not re.match(MODELO, d.modelo): raise HTTPException(422, "Modelo inválido.")
    v = d.model_dump()
    db.exe(f"UPDATE agentes SET {','.join(k + '=?' for k in v)} WHERE id=?", *v.values(), aid)
    db.auditar("admin", "configurou_agente", aid, **v)
    return {"ok": True}


@adm.post("/agentes/{aid}/desconectar")
def a_desconecta(aid: str): return desconecta(ag_adm(aid), "admin")


@adm.post("/agentes/{aid}/bloqueio")
def a_bloqueia(aid: str, d: Bloqueio):
    ag_adm(aid); db.exe("UPDATE agentes SET bloqueado=? WHERE id=?", not d.ativo, aid)
    db.auditar("admin", "desbloqueou_agente" if d.ativo else "bloqueou_agente", aid)
    return {"ok": True}


def cota_maxima(x):
    """O que o projeto já usa mais o que a VPS pode ceder sem tocar na reserva de segurança."""
    return max(db.COTA_MIN, min(db.COTA_TETO, x["mb"] + max(0, x["livre"] - x["reserva"])))


def cota_sugerida(x):   # o que já existe, uma cópia para cada um de dois agentes e folga para o trabalho
    return min(cota_maxima(x), max(db.LIMITES["armazenamento_mb"], -(-(x["mb"] + 2 * x["repo"] + 500) // 100) * 100))


class Cota(BaseModel):
    cota_mb: Optional[int] = Field(None, ge=db.COTA_MIN, le=db.COTA_TETO)   # vazio: volta à cota padrão do usuário


@adm.put("/projetos/{pid}/cota")
def a_cota(pid: str, d: Cota):
    p = db.um("SELECT cota_mb FROM projetos WHERE id=? AND status<>'removido'", pid)
    if not p: raise HTTPException(404, "Projeto não encontrado.")
    m = cota_maxima(chama("uso", projeto=pid))
    if d.cota_mb and d.cota_mb > m: raise HTTPException(422, f"A VPS comporta no máximo {m} MB para este projeto, mantendo a reserva de disco.")
    db.exe("UPDATE projetos SET cota_mb=? WHERE id=?", d.cota_mb, pid)
    db.auditar("admin", "mudou_cota", pid, antes=p["cota_mb"], cota_mb=d.cota_mb)
    return {"ok": True}


@adm.get("/projetos")
def a_projetos():
    out = []
    for p in db.todos("SELECT p.*, u.usuario dono_nome FROM projetos p LEFT JOIN users u ON u.id=p.dono ORDER BY p.nome"):
        p["usuarios"] = db.todos("SELECT u.usuario, x.modificar, x.publicar FROM user_projetos x JOIN users u ON u.id=x.user_id WHERE x.projeto_id=?", p["id"])
        p["versoes"] = db.todos("SELECT id,versao,tipo,backup,em FROM versoes WHERE projeto_id=? ORDER BY id DESC LIMIT 15", p["id"])
        try: x = chama("uso", projeto=p["id"], espera=30); p["uso"] = x | {"maxima": cota_maxima(x), "sugerida": cota_sugerida(x)}
        except ErroBroker: p["uso"] = None
        out.append(p)
    return {"projetos": out, "cota_padrao": db.LIMITES["armazenamento_mb"], "cota_min": db.COTA_MIN}


@adm.get("/sites")
def a_sites():
    us = {p["dir_prod"] for p in db.todos("SELECT dir_prod FROM projetos WHERE dir_prod IS NOT NULL AND status<>'removido'")}
    return {"sites": [s | {"em_uso": sorted(us & {s["dir"], *s["pastas"]})} for s in chama("sites")["sites"]]}


class Importa(BaseModel):
    nome: str = Field(min_length=2, max_length=60)
    dir: str = Field(max_length=300)
    dominio: str = Field("", max_length=190)
    tecnologia: str = Field("", max_length=60)


@adm.post("/projetos/importar")
def a_importa(d: Importa):
    pid = novo_id()
    if db.um("SELECT 1 FROM projetos WHERE dir_prod=? AND status<>'removido'", d.dir): raise HTTPException(409, "Este diretório já está registrado.")
    c = chama("importar", projeto=pid, dir=d.dir)["commit"]
    db.exe("INSERT INTO projetos(id,nome,dominio,dir_prod,tecnologia,origem,previa_token,versao,criado) VALUES(?,?,?,?,?,'importado',?,?,?)", pid, d.nome, d.dominio or None, d.dir, d.tecnologia or None, secrets.token_urlsafe(24), c, time.time())
    db.exe("INSERT INTO versoes(projeto_id,versao,tipo,em) VALUES(?,?,'desenvolvimento',?)", pid, c, time.time())
    q = cota_sugerida(chama("uso", projeto=pid)); db.exe("UPDATE projetos SET cota_mb=? WHERE id=?", q, pid)   # a cota nasce do tamanho real do site
    db.auditar("admin", "importou_projeto", pid, dir=d.dir, cota_mb=q)
    return {"id": pid}


class StatusPj(BaseModel):
    status: Literal["ativo", "suspenso"]


@adm.post("/projetos/{pid}/status")
def a_pj_status(pid: str, d: StatusPj):
    if not db.exe("UPDATE projetos SET status=? WHERE id=? AND status IN ('ativo','suspenso')", d.status, pid).rowcount: raise HTTPException(404, "Projeto não encontrado.")
    db.auditar("admin", "projeto_" + d.status, pid)
    return {"ok": True}


@adm.get("/tarefas")
def a_tarefas():
    ts = centro()
    n = {u["id"]: u["usuario"] for u in db.todos("SELECT id,usuario FROM users")}
    return {"tarefas": [t | {"usuario": n.get(t["user_id"])} for t in ts]}


@adm.post("/tarefas/{tid}/parar")
def a_para(tid: str):
    db.exe("UPDATE tarefas SET cancelar=1 WHERE id=? AND status NOT IN ('concluida','erro','cancelada','descartada','revisao')", tid); db.auditar("admin", "cancelou_tarefa", tid)
    return {"ok": True}


@adm.get("/historico")
def a_historico(antes: int = 0):
    l = db.todos("SELECT id,em,ator,acao,alvo,dados FROM auditoria WHERE id<? ORDER BY id DESC LIMIT 100", antes or 1 << 60)
    return {"registros": l, "integra": db.auditoria_integra()}


@adm.get("/consumo")
def a_consumo():
    m = limites.inicio_mes()
    s = "COALESCE(SUM(c.tok_in),0) entrada, COALESCE(SUM(c.tok_cache),0) cache, COALESCE(SUM(c.tok_out),0) saida, COUNT(*) chamadas"
    return {"por_agente": db.todos(f"SELECT COALESCE(a.nome,c.agente_id) nome, {s} FROM consumo c LEFT JOIN agentes a ON a.id=c.agente_id WHERE c.em>=? GROUP BY c.agente_id ORDER BY saida DESC", m),
            "por_usuario": db.todos(f"SELECT u.usuario nome, {s} FROM consumo c LEFT JOIN users u ON u.id=c.user_id WHERE c.em>=? GROUP BY c.user_id ORDER BY saida DESC", m),
            "por_projeto": db.todos(f"SELECT p.nome nome, {s} FROM consumo c LEFT JOIN projetos p ON p.id=c.projeto_id WHERE c.em>=? GROUP BY c.projeto_id ORDER BY saida DESC", m)}


@adm.get("/visao")
def a_visao():
    import shutil
    q = lambda s, *a: db.um(s, *a)["n"]
    d = shutil.disk_usage(db.DADOS)
    mem = dict(l.split(":") for l in open("/proc/meminfo").read().splitlines()) if os.path.exists("/proc/meminfo") else {}
    kb = lambda k: int(mem.get(k, "0 kB").split()[0])
    m = db.um("SELECT COALESCE(SUM(tok_in+tok_out),0) t FROM consumo WHERE em>=?", limites.inicio_mes())
    try: prov = bool(chama("sites", espera=10))
    except ErroBroker: prov = False
    return {"usuarios": q("SELECT COUNT(*) n FROM users"), "ativos": q("SELECT COUNT(*) n FROM users WHERE ativo=1"), "projetos": q("SELECT COUNT(*) n FROM projetos WHERE status='ativo'"),
            "fila": q("SELECT COUNT(*) n FROM tarefas WHERE status='fila'"), "andamento": q("SELECT COUNT(*) n FROM tarefas WHERE status IN ('preparando','executando','integrando','testando','publicando')"),
            "aprovacoes": q("SELECT COUNT(*) n FROM aprovacoes WHERE status='pendente'"), "tokens_mes": m["t"], "provisionador": prov,
            "disco_livre_gb": round(d.free / 2**30, 1), "disco_uso": round(100 * d.used / d.total), "mem_livre_mb": kb("MemAvailable") // 1024, "carga": os.getloadavg()[0], "cpus": os.cpu_count()}


@adm.get("/aprovacoes")
def a_aprovacoes():
    return {"aprovacoes": db.todos("SELECT a.*, p.nome projeto, p.dominio, u.usuario FROM aprovacoes a JOIN projetos p ON p.id=a.projeto_id LEFT JOIN users u ON u.id=a.user_id ORDER BY a.status='pendente' DESC, a.id DESC LIMIT 100")}


class Deploy(BaseModel):
    auto: bool
    paginas: str = Field("", max_length=600)


@adm.put("/projetos/{pid}/deploy")
def a_deploy(pid: str, d: Deploy):
    ps = d.paginas.split()
    if len(ps) > 5 or any(not re.match(r"/[A-Za-z0-9._~/%-]{0,190}\Z", x) for x in ps): raise HTTPException(422, "Informe até 5 endereços do próprio site, como /login.")
    if not db.exe("UPDATE projetos SET deploy_auto=?, paginas=? WHERE id=? AND status<>'removido'", d.auto, " ".join(ps), pid).rowcount: raise HTTPException(404, "Projeto não encontrado.")
    db.auditar("admin", "mudou_deploy", pid, automatico=d.auto, paginas=ps)
    return {"ok": True}


class Decisao(BaseModel):
    aprovar: bool


@adm.post("/aprovacoes/{i}")
def a_decide(i: int, d: Decisao):
    if not db.exe("UPDATE aprovacoes SET status=?, decidido=? WHERE id=? AND status='pendente'", "executando" if d.aprovar else "recusada", time.time(), i).rowcount:
        raise HTTPException(409, "Este pedido já foi decidido.")
    r = executa_pedido(i, "admin") if d.aprovar else {}
    if not d.aprovar:
        a = db.um("SELECT * FROM aprovacoes WHERE id=?", i); db.auditar("admin", "recusou_" + a["tipo"], a["projeto_id"], **json.loads(a["dados"]))
    elif r.get("erro"): raise HTTPException(409, r["erro"])
    return {"ok": True, "resultado": r}


def executa_pedido(i, ator):
    """Executa um pedido já em 'executando'. Nunca lança: o resultado fica no pedido e na auditoria."""
    a = db.um("SELECT * FROM aprovacoes WHERE id=?", i); x, pid, r = json.loads(a["dados"]), a["projeto_id"], {}
    def fim(status, **k):
        db.exe("UPDATE aprovacoes SET status=?, decidido=? WHERE id=?", status, time.time(), i); db.auditar(ator, {"aprovada": "executou_", "falhou": "falhou_", "recusada": "recusou_"}[status] + a["tipo"], pid, **x, **k); return k
    try:
        p = limites.projeto_do_usuario(a["user_id"], pid)   # o direito é conferido de novo: pode ter sido revogado depois do pedido
        if not p or not p["publicar" if a["tipo"] != "dominio" else "modificar"]: return fim("recusada", erro="O usuário não tem mais essa permissão.")
        if a["tipo"] == "publicar":
            r = chama("publicar", projeto=pid, commit=x["versao"], paginas=orquestrador.paginas(p))
            if not r["ok"]: return fim("falhou", erro="Não publicada: " + seg.censura(r["erro"])[:600] + {True: ". A produção voltou ao que estava antes.", False: ". ATENÇÃO: a volta automática não foi confirmada.", None: ". A produção não foi alterada."}[r["revertido"]])
            orquestrador.registra(pid, x["versao"], r)
        elif a["tipo"] == "restaurar":
            r = chama("restaurar", projeto=pid, backup=x["backup"])
            db.exe("INSERT INTO versoes(projeto_id,versao,tipo,em) VALUES(?,?,'restauracao',?)", pid, r["versao"] or "", time.time())
        elif a["tipo"] == "dominio":
            r = chama("dominio", projeto=pid, dominio=x["dominio"])
            db.exe("UPDATE projetos SET dominio=?, dir_prod=? WHERE id=?", x["dominio"], "provisionado", pid)
    except Exception as e: return fim("falhou", erro=seg.limpa(str(e))[:600] if isinstance(e, ErroBroker) else "falha interna: " + type(e).__name__)
    fim("aprovada", resultado=r); return r


app.include_router(adm)
app.mount("/fyehub/web", StaticFiles(directory=AQUI / "web"), name="web")
