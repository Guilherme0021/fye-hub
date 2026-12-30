"""Regras de autorização e de uso, usadas pela API, pelo orquestrador e pelo gateway."""
import json, time
from datetime import datetime
from zoneinfo import ZoneInfo
import db

BR = ZoneInfo("America/Sao_Paulo")


def inicio_dia():
    return datetime.now(BR).replace(hour=0, minute=0, second=0, microsecond=0).timestamp()


def inicio_mes():
    return datetime.now(BR).replace(day=1, hour=0, minute=0, second=0, microsecond=0).timestamp()


def soma(campo, valor, desde):
    assert campo in ("user_id", "agente_id", "projeto_id")
    # tokens lidos do cache do provedor não entram no limite de tokens
    r = db.um(f"SELECT COALESCE(SUM(tok_in+tok_out),0) t, COUNT(*) n FROM consumo WHERE {campo}=? AND em>=?", valor, desde)
    return r["t"], r["n"]


def agente_do_usuario(uid, aid):
    """Cada agente usa a assinatura de uma pessoa e só atende essa pessoa: nem o administrador pode liberá-lo para outra conta."""
    a = db.um("SELECT * FROM agentes WHERE id=? AND dono=? AND bloqueado=0", aid or "", uid)
    u = a and db.um("SELECT perms FROM users WHERE id=? AND ativo=1", uid)
    return a if u and json.loads(u["perms"]).get("agente_proprio") else None


def pode_modificar(p, pr, uid):  # quem pode criar sites também trabalha nos que criou
    return bool(p["modificar"] and (pr.get("modificar") or (pr.get("criar_sites") and p["dono"] == uid)))


def projeto_do_usuario(uid, pid):
    """Projeto autorizado, com direitos efetivos = permissão geral E permissão no projeto."""
    u = db.um("SELECT perms FROM users WHERE id=? AND ativo=1", uid)
    p = db.um("SELECT p.*, up.modificar, up.publicar FROM projetos p JOIN user_projetos up ON up.projeto_id=p.id AND up.user_id=? WHERE p.id=? AND p.status='ativo'", uid, pid or "")
    if not u or not p:
        return None
    pr = json.loads(u["perms"])
    if not pr.get("ver_projetos"):
        return None
    p["modificar"], p["publicar"] = pode_modificar(p, pr, uid), bool(p["publicar"] and pr.get("publicar"))
    return p


def status_agente(a):
    if a["bloqueado"]: return "bloqueado"
    if not a["conectado"]: return "desconectado"
    if a["reconectar"]: return "reconectar"
    if not a["ativo"]: return "offline"
    if a["verificado"] != 1: return "falha" if a["verificado"] else "verificando"
    if a["manutencao"]: return "manutencao"
    if (a["limite_ate"] or 0) > time.time(): return "limite"
    return "trabalhando" if ocupado(a["id"]) else "disponivel"


def ocupado(aid):
    return db.um("SELECT (SELECT COUNT(*) FROM execucoes WHERE agente_id=? AND estado='ativa') + (SELECT COUNT(*) FROM testes WHERE agente_id=?) n", aid, aid)["n"]


MOTIVO = {"offline": "desativado pelo administrador", "manutencao": "em manutenção", "bloqueado": "bloqueado pelo administrador",
          "desconectado": "conta desconectada", "reconectar": "a conexão expirou; reconecte a conta",
          "verificando": "a conexão está sendo testada; aguarde alguns segundos", "falha": "a conexão não passou no teste"}


def motivo_bloqueio(uid, aid):
    """None quando o uso é permitido; senão, a explicação para o usuário. O limite do provedor não bloqueia: a tarefa espera na fila."""
    u = db.um("SELECT * FROM users WHERE id=? AND ativo=1", uid)
    if not u: return "Conta bloqueada."
    a = agente_do_usuario(uid, aid)
    if not a: return "Agente não disponível para sua conta."
    s = status_agente(a)
    if s in MOTIVO: return f"{a['nome']}: {MOTIVO[s]}."
    l = {**db.LIMITES, **json.loads(u["limites"])}
    if soma("user_id", uid, inicio_dia())[0] >= l["tokens_dia"]: return "Seu limite diário de tokens foi atingido."
    if soma("user_id", uid, inicio_mes())[0] >= l["tokens_mes"]: return "Seu limite mensal de tokens foi atingido."
    return None
