"""Execute em processo próprio com python tests/workspace_api.py. Nenhuma chamada de provedor."""
import asyncio
import concurrent.futures
import json
import os
from pathlib import Path
import secrets
import sys
import tempfile
import time
from fastapi.testclient import TestClient

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root / "hub"))
pasta = tempfile.TemporaryDirectory()
os.environ.update(FYEHUB_DADOS=pasta.name, FYEHUB_SOCK=pasta.name+"/sem-broker", FYEHUB_INTERNO=pasta.name+"/sem-chave")
import main, db, seg, ordens
BASE = "/fyehub/api"
senha = secrets.token_urlsafe(20)


def inicializa():
    for uid in [1, 2]:
        pr = dict(db.PERMS, agente_proprio=True, modificar=True, dois_agentes=True, terminal_interativo=True)
        db.exe("INSERT INTO users(id,nome,usuario,senha,criado,perms,limites) VALUES(?,?,?,?,?,?,?)",
               uid, "Equipe "+str(uid), "equipe"+str(uid), seg.cria_hash(senha), time.time(), json.dumps(pr), "{}")
        pid = "projeto"+str(uid)
        db.exe("""INSERT INTO projetos(id,nome,origem,dono,previa_token,criado) VALUES(?,?,?,?,?,?)""",
               pid, "Estúdio "+str(uid), "novo", uid, secrets.token_hex(16), time.time())
        db.exe("INSERT INTO user_projetos VALUES(?,?,1,0)", uid,pid)
        db.exe("UPDATE agentes SET dono=?, ativo=1, conectado=1 WHERE id=?",uid,"codex-"+str(uid))
    db.exe("INSERT INTO pulso VALUES(1,?)",time.time())


def cliente(uid):
    c = TestClient(main.app, base_url="https://testserver")
    r = c.post(BASE+"/login",json=dict(usuario="equipe"+str(uid),senha=senha))
    assert r.status_code == 200 and "secure" in r.headers["set-cookie"].lower()
    assert c.post(BASE+"/tarefas",json={}).status_code == 403
    c.headers["X-CSRF"] = r.json()["csrf"]
    return c


def teste():
    inicializa()
    a,b = cliente(1),cliente(2)
    pedido = dict(projeto_id="projeto1",modo="automatico",comando="Como está o projeto?",requisicao=secrets.token_hex(16))
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        rs = list(pool.map(lambda _: a.post(BASE+"/tarefas",json=pedido),range(4)))
    assert all(r.status_code==200 for r in rs), [(r.status_code,r.text[:100]) for r in rs]
    t = rs[0].json()
    assert all(r.json()==t for r in rs)
    assert db.um("SELECT COUNT(*) n FROM tarefas")["n"]==1
    assert a.post(BASE+"/tarefas",json=dict(pedido,comando="Outro")).status_code==409
    assert b.post(BASE+"/tarefas",json=pedido).status_code==404
    for modo in ["manual","economico","colaborativo","paralelo","revisao","automatico"]:
        assert a.post(BASE+"/tarefas",json=dict(pedido,modo=modo,principal="codex-2",requisicao=secrets.token_hex(16))).status_code==409
    cid,tid = t["conversa_id"],t["id"]
    cv = BASE+"/conversas/"+cid
    console = BASE+"/tarefas/"+tid+"/console"
    assert a.post(cv+"/favorita",json={"favorita":True}).json()["favorita"]
    assert b.post(cv+"/favorita",json={"favorita":True}).status_code==404
    assert b.get(cv).status_code==404
    assert b.get(BASE+"/metricas?tarefa="+tid).status_code==404
    assert a.get(BASE+"/metricas?tarefa="+tid).status_code==200
    assert b.post(console,json={"comando":"status"}).status_code==404
    assert a.post(console,json={"comando":"ls"}).status_code==422
    assert a.get(BASE+"/estado").json()["disco"] is None
    tarefa = db.um("SELECT * FROM tarefas WHERE id=?",tid)
    assert tarefa["tipo"]=="conversa"
    o = ordens.criar(tarefa,"inicial","codex-1","analise","Analisar",[])
    ordens.gravar(o,"enviada",origem="fye",destino="codex-1")
    db.evento(tid,"teste","token=NAO_EXIBIR", "codex-1")
    assert "NAO_EXIBIR" not in a.post(console,json={"comando":"testes"}).text
    assert "NAO_EXIBIR" not in a.get(BASE+"/terminal").text
    db.inicia()
    assert a.get(cv).json()["tarefas"][0]["ordens"][0]["estado"]=="enviada"
    assert a.get(cv).json()["favorita"]
    assert b.get(BASE+"/terminal").json()==[]
    assert db.um("PRAGMA integrity_check")["integrity_check"]=="ok"
    db.exe("UPDATE users SET perms=? WHERE id=1",json.dumps(dict(db.PERMS,ver_projetos=True)))
    assert a.post(console,json={"comando":"status"}).status_code==403
    db.exe("DELETE FROM user_projetos WHERE user_id=1")
    for url in [cv,BASE+"/metricas?tarefa="+tid]:
        assert a.get(url).status_code==404
    assert a.get(BASE+"/centro").json()["tarefas"]==[]
    assert a.get(BASE+"/terminal").json()==[]
    db.exe("DELETE FROM sessoes")
    assert a.get(BASE+"/estado").status_code==401
    print("OK API, concorrência, isolamento, idempotência, CSRF, ordens, censura, retomada e revogação")


if __name__ == "__main__":
    teste()
