"""Telemetria da CLI. O contador por execução substitui o snapshot anterior.
A tabela consumo continua a única fonte de totais e cotas próprias do Hub.
Nenhum prompt, identificador de sessão da CLI ou resposta bruta é persistido.
"""
import json
import time
from datetime import datetime, timedelta

import db
import limites


def inicia():
    with db.tx() as c:
        c.execute("""CREATE TABLE IF NOT EXISTS medicao_cli(
            execucao TEXT PRIMARY KEY REFERENCES execucoes(token) ON DELETE CASCADE,
            consumo_id INTEGER UNIQUE, modelo TEXT, contexto INTEGER, janela_contexto INTEGER,
            em REAL NOT NULL, fechada INTEGER NOT NULL)""")
        c.execute("""CREATE TABLE IF NOT EXISTS cota_cli(
            agente_id TEXT REFERENCES agentes(id) ON DELETE CASCADE, user_id INTEGER,
            conexao TEXT, slot TEXT, minutos INTEGER, usado REAL, reset REAL, em REAL,
            PRIMARY KEY(agente_id,slot))""")
        c.execute("CREATE INDEX IF NOT EXISTS i_exec_tarefa ON execucoes(tarefa_id,agente_id,inicio)")
        c.execute("CREATE INDEX IF NOT EXISTS i_tarefa_uid ON tarefas(user_id,projeto_id)")


def _fallback(ad, cotas):
    if isinstance(cotas, dict):
        for slot in ("primary", "secondary"):
            w = cotas.get(slot)
            if isinstance(w, dict) and slot not in ad.janelas:
                ad.janela(slot, w.get("window_minutes"), w.get("used_percent"), w.get("resets_at"))


def _salva_cotas(c, agente_id, user_id, conexao, ad):
    for slot, w in ad.janelas.items():
        c.execute("""INSERT INTO cota_cli VALUES(?,?,?,?,?,?,?,?) ON CONFLICT(agente_id,slot)
                  DO UPDATE SET user_id=excluded.user_id,conexao=excluded.conexao,minutos=excluded.minutos,
                  usado=excluded.usado,reset=excluded.reset,em=excluded.em WHERE cota_cli.em<excluded.em""",
                  (agente_id,user_id,conexao,slot,w["minutos"],w["usado"],w["reset"],w["em"]))


def verificacao(a, ad, cotas=None):
    """Reutiliza a chamada normal de validação da conexão, sem cobrar uma tarefa no Hub."""
    _fallback(ad, cotas)
    if not ad.janelas: return
    with db.tx() as c:
        if db.um("SELECT id FROM agentes WHERE id=? AND dono=? AND conectado=1 AND conectado_em IS ?",
                 a["id"],a["dono"],a["conectado_em"]):
            _salva_cotas(c, a["id"], a["dono"], a["conectado_em"], ad)


def registra(token, ad, cotas=None, finalizar=False):
    """Uma linha de consumo por execução, inclusive na interrupção do worker."""
    if not finalizar and not ad.novidade:
        return
    if finalizar: _fallback(ad, cotas)
    total = sum(ad.uso) if ad.medido else None
    with db.tx() as c:
        r = db.um("""SELECT e.agente_id,e.tarefa_id,e.inicio,t.user_id,t.projeto_id,a.conectado_em,a.conectado,
                      m.consumo_id,m.fechada FROM execucoes e JOIN tarefas t ON t.id=e.tarefa_id
                      LEFT JOIN agentes a ON a.id=e.agente_id AND a.dono=t.user_id
                      LEFT JOIN medicao_cli m ON m.execucao=e.token WHERE e.token=?""", token)
        if not r or r["fechada"]:
            return total
        agora = time.time()
        cid = r["consumo_id"]
        if ad.medido:
            if cid is None:
                cid = c.execute("""INSERT INTO consumo(tarefa_id,user_id,projeto_id,agente_id,tok_in,tok_cache,tok_out,usd,em)
                                   VALUES(?,?,?,?,?,?,?,0,?)""",
                                (r["tarefa_id"], r["user_id"], r["projeto_id"], r["agente_id"], *ad.uso, agora)).lastrowid
            else:
                c.execute("UPDATE consumo SET tok_in=?,tok_cache=?,tok_out=? WHERE id=?", (*ad.uso, cid))
        c.execute("""INSERT INTO medicao_cli VALUES (?,?,?,?,?,?,?) ON CONFLICT(execucao) DO UPDATE SET
            consumo_id=excluded.consumo_id, modelo=excluded.modelo, contexto=excluded.contexto,
            janela_contexto=excluded.janela_contexto, em=excluded.em, fechada=excluded.fechada""",
                  (token, cid, ad.modelo, ad.contexto, ad.janela_contexto, agora, int(finalizar)))
        if r["conectado"] and not _anterior(r):
            _salva_cotas(c, r["agente_id"], r["user_id"], r["conectado_em"], ad)
    ad.novidade = False
    return total


def pressao(a):
    """Ordenação apenas. Uma medição ausente não comprova nem bloqueio nem disponibilidade."""
    agora = time.time()
    r = db.um("""SELECT max(usado) pct FROM cota_cli WHERE agente_id=? AND user_id=?
                AND conexao IS ? AND em>? AND (reset IS NULL OR reset>?)""",
              a["id"], a["dono"], a["conectado_em"], agora-900, agora)
    return r["pct"] if r["pct"] is not None else 50


def _anterior(r):
    try:
        return r["inicio"] < float(r["conectado_em"] or 0)
    except (TypeError, ValueError):
        # Contas antigas podem ter "?" no arquivo de data da conexão.
        return False


def _escopo(uid, projeto, conversa, tarefa):
    u = db.um("SELECT perms FROM users WHERE id=? AND ativo=1", uid)
    if not u:
        raise PermissionError
    perms = {**db.PERMS, **json.loads(u["perms"])}
    if not perms["ver_projetos"]:
        raise PermissionError
    if tarefa is not None:
        t = db.um("SELECT conversa_id FROM tarefas WHERE id=? AND user_id=?", tarefa, uid)
        if not t or (conversa is not None and conversa != t["conversa_id"]):
            raise PermissionError
        conversa = t["conversa_id"]
    if conversa is not None:
        v = db.um("SELECT projeto_id FROM conversas WHERE id=? AND user_id=?", conversa, uid)
        if not v or (projeto is not None and projeto != v["projeto_id"]):
            raise PermissionError
        projeto = v["projeto_id"]
    ids = [r["id"] for r in db.todos("""SELECT p.id FROM projetos p WHERE p.status='ativo'
        AND ((p.origem='agency' AND p.dono=?) OR (p.origem NOT IN ('agency','agency_config') AND
        EXISTS (SELECT 1 FROM user_projetos up WHERE up.user_id=? AND up.projeto_id=p.id)))""", uid, uid)]
    if projeto is not None and projeto not in ids:
        raise PermissionError
    return perms["agente_proprio"], ids, projeto, conversa


def _medida(entrada, cache, saida):
    if entrada is not None:
        return {"entrada":entrada, "cache":cache, "saida":saida, "total":entrada + cache + saida}


def resumo(uid, projeto=None, conversa=None, tarefa=None):
    """Escopo verificado na mesma leitura WAL dos contadores. Semana civil local, não a cota semanal."""
    con = db.con()
    if con.in_transaction:
        return _resumo(uid, projeto, conversa, tarefa)
    con.execute("BEGIN")
    try:
        return _resumo(uid, projeto, conversa, tarefa)
    finally:
        con.rollback()


def _resumo(uid, projeto, conversa, tarefa):
    ver_agentes, ids, projeto, conversa = _escopo(uid, projeto, conversa, tarefa)
    agora = time.time()
    dia = datetime.fromtimestamp(agora, limites.BR).replace(hour=0, minute=0, second=0, microsecond=0)
    semana = dia - timedelta(days=dia.weekday())
    filtros = {"total":"1", "dia":"c.em>=:dia", "semana":"c.em>=:semana", "projeto":"c.projeto_id=:projeto",
               "conversa":"t.conversa_id=:conversa", "tarefa":"c.tarefa_id=:tarefa"}
    vazio = dict.fromkeys(filtros)
    agentes = {}
    if ver_agentes:
        for a in db.todos("""SELECT id, modelo FROM agentes WHERE dono=? AND conectado=1
                           AND bloqueado=0 AND reconectar=0""", uid):
            agentes[a["id"]] = {**vazio, "modelo":a["modelo"] or None, "contexto":None, "janela_contexto":None,
                                "limites":[], "em":None, "segundos":0, "inicio":None, "sessao":None}
        for w in db.todos("""SELECT c.agente_id,c.minutos,c.usado,c.reset,c.em FROM cota_cli c
                             JOIN agentes a ON a.id=c.agente_id AND a.dono=c.user_id
                             WHERE c.user_id=? AND c.conexao IS a.conectado_em ORDER BY c.minutos""", uid):
            a = agentes.get(w.pop("agente_id"))
            if a is None: continue
            w["restante"] = round(100-w["usado"], 3) if w["usado"] is not None else None
            w["desatualizada"] = w["em"] < agora-900 or bool(w["reset"] and w["reset"] <= agora)
            a["limites"].append(w)
    resultado = {**vazio, "em":agora, "agentes":agentes}
    if not ids: return resultado
    campos = ",".join(f"sum(CASE WHEN {expr} THEN c.tok_{k} END) AS {nome}_{k}"
                      for nome, expr in filtros.items() for k in ("in","cache","out"))
    projetos = ",".join(f":p{i}" for i in range(len(ids)))
    args = dict(uid=uid, tarefa=tarefa, projeto=projeto, conversa=conversa, dia=dia.timestamp(),
                semana=semana.timestamp(), **{f"p{i}":pid for i, pid in enumerate(ids)})
    # O histórico de uso permanece após excluir a conversa. Não exigimos a presença da tarefa.
    for row in db.con().execute(f"""SELECT c.agente_id, {campos} FROM consumo c
            LEFT JOIN tarefas t ON t.id=c.tarefa_id AND t.user_id=c.user_id
            WHERE c.user_id=:uid AND c.projeto_id IN ({projetos}) GROUP BY c.agente_id""", args):
        a = agentes.get(row["agente_id"])
        for nome in filtros:
            valor = _medida(*(row[f"{nome}_{k}"] for k in ("in","cache","out")))
            if valor is None: continue
            if a is not None: a[nome] = valor
            if resultado[nome] is None:
                resultado[nome] = valor.copy()
            else:
                for k in valor: resultado[nome][k] += valor[k]
    if not agentes: return resultado
    # Uma sessão nova por execução da CLI neste runner. Após reconexão nunca
    # associar contexto, modelo ou contadores da sessão antiga ao login novo.
    for row in db.con().execute(f"""WITH sessoes AS (
        SELECT e.agente_id,e.inicio,e.token,a.conectado_em,
               max(CASE WHEN e.estado='ativa' THEN e.inicio END) OVER (PARTITION BY e.agente_id) AS ativa,
               sum(max(0,e.fim-e.inicio)) OVER (PARTITION BY e.agente_id) AS segundos,
               row_number() OVER (PARTITION BY e.agente_id ORDER BY e.inicio DESC,e.rowid DESC) AS n
        FROM tarefas t JOIN execucoes e ON e.tarefa_id=t.id JOIN agentes a ON a.id=e.agente_id AND a.dono=t.user_id
        WHERE t.user_id=:uid AND t.projeto_id IN ({projetos}))
        SELECT s.*,m.modelo,m.contexto,m.janela_contexto,m.em,c.tok_in,c.tok_cache,c.tok_out
        FROM sessoes s LEFT JOIN medicao_cli m ON m.execucao=s.token
        LEFT JOIN consumo c ON c.id=m.consumo_id AND c.user_id=:uid WHERE s.n=1""", args):
        a = agentes.get(row["agente_id"])
        if a is None: continue
        a["segundos"] = round(row["segundos"] or 0)
        if _anterior(row): continue
        a.update(inicio=row["ativa"],modelo=row["modelo"] or a["modelo"],contexto=row["contexto"],
                 janela_contexto=row["janela_contexto"],em=row["em"],
                 sessao=_medida(row["tok_in"],row["tok_cache"],row["tok_out"]))
    return resultado
