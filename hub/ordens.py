"""Ordens do chat. O log público contém entregáveis, nunca prompt, token de gateway ou sessão."""
import json
import re
import secrets
import time

import db
import limites
import seg
import triagem

SCHEMA = """
CREATE TABLE IF NOT EXISTS ordens(
 id TEXT PRIMARY KEY,
 tarefa_id TEXT NOT NULL REFERENCES tarefas(id) ON DELETE CASCADE,
 etapa TEXT NOT NULL, tentativa INTEGER NOT NULL, estado TEXT NOT NULL,
 dados TEXT NOT NULL, resposta TEXT,
 UNIQUE(tarefa_id, etapa, tentativa));
CREATE TABLE IF NOT EXISTS planos_fye(
 tarefa_id TEXT PRIMARY KEY REFERENCES tarefas(id) ON DELETE CASCADE, dados TEXT NOT NULL);
"""

DINAMICOS = ("automatico", "economico", "colaborativo", "paralelo", "revisao", "equipe")
TERMINAIS = ("concluida", "falhou", "cancelada")
FUNCOES = {
    "arquitetura": "Arquiteto de software", "backend": "Backend", "frontend": "Frontend",
    "integracao": "Integrações e APIs", "devops": "DevOps", "ux": "UI/UX",
    "seguranca": "Segurança", "revisao": "Revisor de código", "qa": "QA",
    "desenvolvimento": "Desenvolvimento", "jogos": "Desenvolvimento de jogos",
    "analise": "Análise", "correcao": "Correção", "git": "Integração Git",
}
ESPECIALIDADES = (
    ("seguranca", r"seguranca|autenticacao|permissoes|vulnerabilidade"),
    ("jogos", r"jogo|game|sprite"), ("ux", r"ux|layout|design|usabilidade"),
    ("frontend", r"frontend|interface|html|css|react|vue|responsiv\w*"),
    ("integracao", r"api|webhook|integracao|callback"),
    ("backend", r"backend|servidor|sql|database|banco"),
    ("devops", r"deploy|vps|docker|nginx|infraestrutura"),
    ("qa", r"testes?|qa|validacao"), ("arquitetura", r"arquitetura"),
)


def especialidade(texto):
    t = triagem.limpo(texto)
    return next((k for k, padrao in ESPECIALIDADES if re.search(r"\b(" + padrao + r")\b", t)), "desenvolvimento")


def candidatos(uid, preferido=None, funcao=None):
    """Ordenação entre contas próprias aptas. Uma conta ocupada nunca ganha outra reserva."""
    import metricas
    from adaptadores import NOVO
    u = db.um("SELECT perms FROM users WHERE id=? AND ativo=1", uid)
    if not u:
        return []
    lista = []
    for a in db.todos("SELECT * FROM agentes WHERE dono=? AND ativo=1 AND conectado=1", uid):
        aid = a["id"]
        if a["provedor"] not in NOVO or limites.status_agente(a) != "disponivel" or limites.motivo_bloqueio(uid, aid):
            continue
        uso = limites.soma("agente_id", aid, limites.inicio_dia())[0]
        afinidade = funcao and especialidade(a["nome"] + " " + (a["modelo"] or "")) == funcao
        lista.append((aid != preferido, not afinidade, a["prioridade"], metricas.pressao(a), uso, aid))
    ids = [r[-1] for r in sorted(lista)]
    return ids if json.loads(u["perms"]).get("dois_agentes") else ids[:1]


def plano(tid):
    p = db.um("SELECT dados FROM planos_fye WHERE tarefa_id=?", tid)
    return json.loads(p["dados"]) if p else {}


def anota(tid, **novos):
    with db.tx():
        p = {**plano(tid), **novos}
        db.exe("INSERT INTO planos_fye VALUES(?,?) ON CONFLICT(tarefa_id) DO UPDATE SET dados=excluded.dados", tid, json.dumps(p))
        return p


def lista(tid):
    return [json.loads(x["dados"]) for x in db.todos("SELECT dados FROM ordens WHERE tarefa_id=? ORDER BY rowid", tid)]


_PUBLICA = ("id", "tarefa_id", "projeto_id", "agente_id", "etapa", "especialidade", "descricao",
            "prioridade", "tentativa", "dependencias", "estado", "origem", "destino", "inicio", "fim",
            "em", "resultado", "arquivos", "checkpoint", "tokens")


def publica(o):
    """Serialização allowlist: prompts, resposta bruta e campos futuros não saem do domínio."""
    if not isinstance(o, dict):
        return {}
    r = {k: o[k] for k in _PUBLICA if k in o}
    for k in ("id", "tarefa_id", "projeto_id", "agente_id", "origem", "destino", "etapa"):
        if k in r and not isinstance(r[k], (str, int, type(None))):
            r.pop(k, None)
    for k in ("descricao", "resultado", "especialidade"):
        if k in r:
            r[k] = seg.censura(str(r[k]))[:1200]
    deps = r.get("dependencias")
    r["dependencias"] = [x for x in deps if isinstance(x, str) and re.fullmatch(r"[a-f0-9]{16}", x)][:20] if isinstance(deps, list) else []
    arquivos = r.get("arquivos")
    r["arquivos"] = referencias(arquivos)[:100] if isinstance(arquivos, list) else []
    checkpoint = r.get("checkpoint")
    r["checkpoint"] = checkpoint if isinstance(checkpoint, str) and re.fullmatch(r"[a-f0-9]{7,64}", checkpoint) else None
    for k in ("prioridade", "tentativa"):
        if k in r and (type(r[k]) is not int or not 0 <= r[k] <= 1000000):
            r[k] = None
    for k in ("inicio", "fim", "em"):
        if k in r and (type(r[k]) not in (int, float) or not 0 <= r[k] < 10**11):
            r[k] = None
    if "tokens" in r and (type(r["tokens"]) is not int or not 0 <= r["tokens"] <= 10**12):
        r["tokens"] = None
    if "estado" in r and r["estado"] not in ("criada", "aguardando_dependencia", "enviada", "recebida",
            "executando", "em_revisao", "corrigindo", "integrando", "transferindo", "concluida",
            "pausada", "falhou", "cancelada"):
        r["estado"] = "atualizando"
    return r


def publica_json(texto):
    try:
        return json.dumps(publica(json.loads(texto)), ensure_ascii=False)
    except (TypeError, ValueError):
        return "{}"


def ultima(tid, etapa):
    r = db.um("SELECT dados,resposta FROM ordens WHERE tarefa_id=? AND etapa=? ORDER BY tentativa DESC LIMIT 1", tid, etapa)
    return (json.loads(r["dados"]), r["resposta"]) if r else (None, None)


def gravar(o, estado, *, resposta=None, origem=None, destino=None, **campos):
    agora = time.time()
    o.update(estado=estado, em=agora, origem=origem, destino=destino, **campos)
    if estado in TERMINAIS or estado == "pausada":
        o["fim"] = agora
    texto = json.dumps(o, ensure_ascii=False)
    with db.tx():
        if db.exe("UPDATE ordens SET dados=?, estado=?, resposta=COALESCE(?,resposta) WHERE id=? AND estado NOT IN ('cancelada','concluida','falhou')",
                  texto, estado, resposta, o["id"]).rowcount:
            db.evento(o["tarefa_id"], "ordem", texto, o["agente_id"])


def interromper(tid, estado):
    for o in lista(tid):
        if o["estado"] not in TERMINAIS:
            gravar(o, estado)


def criar(t, etapa, aid, funcao, descricao, deps):
    with db.tx():
        ant, _ = ultima(t["id"], etapa)
        if ant and ant["estado"] in ("criada", "aguardando_dependencia", "concluida"):
            return ant
        tentativa = ant["tentativa"] + 1 if ant else 1
        pr = db.um("SELECT prioridade FROM agentes WHERE dono=? AND id=?", t["user_id"], aid)
        o = dict(id=secrets.token_hex(8), tarefa_id=t["id"], projeto_id=t["projeto_id"], agente_id=aid, etapa=etapa,
                 especialidade=FUNCOES[funcao], descricao=seg.censura(descricao)[:300],
                 prioridade=pr["prioridade"] if pr else None, tentativa=tentativa,
                 dependencias=deps, inicio=None, fim=None, resultado="", arquivos=[], checkpoint=None, tokens=None)
        db.exe("INSERT INTO ordens(id,tarefa_id,etapa,tentativa,estado,dados) VALUES(?,?,?,?,'criada',?)",
               o["id"], t["id"], etapa, tentativa, json.dumps(o))
        gravar(o, "criada")
        if deps and not pronta(o):
            gravar(o, "aguardando_dependencia")
        return o


def pronta(o):
    return all(db.um("SELECT 1 FROM ordens WHERE tarefa_id=? AND id=? AND estado='concluida'", o["tarefa_id"], dep)
               for dep in o["dependencias"])


def referencias(arquivos):
    out = []
    for arq in arquivos:
        if not isinstance(arq, str):
            continue
        for nome in arq.split("\t")[1:] or [arq]:
            if (not nome or len(nome) > 180 or nome.startswith(("/", '"')) or ".." in nome.split("/")
                or re.search(r"[\x00-\x1f]|\.env|\.ssh|credencial|login\.json|\.pem$|\.key$|token|secret", nome, re.I)
                or seg.censura(nome) != nome):
                continue
            out.append(nome)
    return out


def resumo(texto):
    # Apenas texto final entregue. O protocolo de planejamento não é uma mensagem do modelo.
    limpo = re.sub(r"```(?:json)?[\s\S]*?(?:```|$)|<(think|analysis)>[\s\S]*?(?:</\1>|$)", "", texto or "", flags=re.I)
    return " ".join(seg.censura(limpo).split())[:600] if not limpo.lstrip().startswith("{") else ""


def divisao(p):
    """O modelo só propõe escopos. Sem declaração de independência e arquivos concretos, segue em série."""
    if not isinstance(p, dict) or p.get("independentes") is not True:
        return None
    partes, vistos = {}, set()
    for lado in "ab":
        item = p.get(lado)
        if not isinstance(item, dict) or not isinstance(item.get("tarefa"), str) or not item["tarefa"].strip():
            return None
        arquivos = item.get("arquivos")
        if not isinstance(arquivos, list) or not 0 < len(arquivos) <= 100:
            return None
        for f in arquivos:
            if (not isinstance(f, str) or not re.fullmatch(r"[\w.()@ +\[\]/-]{1,180}", f)
                    or referencias([f]) != [f] or any(x in ("", ".", "..", ".git") for x in f.split("/"))):
                return None
            nome = f.casefold()
            if any(nome == outro or nome.startswith(outro + "/") or outro.startswith(nome + "/") for outro in vistos):
                return None
            vistos.add(nome)
        partes[lado] = dict(tarefa=seg.censura(item["tarefa"])[:1200], arquivos=arquivos)
    return partes


def donos(ids, paralela):
    """Mapeia contas aptas para execução, sem vincular provedor a papel.

    A primeira conta é preferência de coordenação/implementação, a segunda pode
    trabalhar em paralelo e a terceira recebe a revisão. Com uma conta, a mesma
    conta cobre todas as etapas. Deduplica antes de escolher para impedir auto-
    colaboração acidental decorrente de IDs repetidos.
    """
    ids = list(dict.fromkeys(x for x in ids if isinstance(x, str) and x))
    if not ids:
        return {"a": None, "b": None, "revisao": None, "paralela": False}
    return {
        "a": ids[0],
        "b": ids[1] if len(ids) > 1 else None,
        "revisao": ids[2] if len(ids) > 2 else ids[1] if len(ids) > 1 else ids[0],
        "paralela": bool(paralela and len(ids) > 1),
    }
