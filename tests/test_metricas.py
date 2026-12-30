"""Contratos reproduzíveis offline, sem login ou consumo dos provedores."""
import json
import os
import subprocess
import sys
import threading
import tempfile
import time
from pathlib import Path

try:
    import pytest
except ModuleNotFoundError:  # execução isolada mínima na VPS, sem instalar dependências
    from contextlib import contextmanager

    class _PytestCompat:
        @staticmethod
        def fixture(*args, **kwargs):
            if args and callable(args[0]):
                return args[0]
            return lambda fn: fn

        @staticmethod
        @contextmanager
        def raises(tipo):
            try:
                yield
            except tipo:
                return
            raise AssertionError(f"era esperado {tipo.__name__}")

    pytest = _PytestCompat()

BASE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BASE / "hub"))
import adaptadores
import db
import limites
import metricas


@pytest.fixture
def ambiente(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "_l", threading.local())
    monkeypatch.setattr(db, "DADOS", str(tmp_path))
    monkeypatch.setattr(db, "ARQ", str(tmp_path / "hub.db"))
    db.inicia()
    db.inicia()
    agora = time.time()
    for uid in (1, 2):
        p, v, t, a = [f"{k}{uid}" for k in "pvta"]
        db.exe("""INSERT INTO users(id,nome,usuario,senha,criado,perms,limites)
                  VALUES(?,?,?,'-',?,'{"agente_proprio":true}','{}')""", uid,a,a,agora)
        db.exe("""INSERT INTO projetos(id,nome,dono,origem,previa_token,criado)
                  VALUES(?,?,?,'local',?,?)""",p,p,uid,p,agora)
        db.exe("INSERT INTO user_projetos(user_id,projeto_id) VALUES(?,?)",uid,p)
        db.exe("INSERT INTO conversas(id,user_id,projeto_id,titulo,criado) VALUES(?,?,?,?,?)",v,uid,p,v,agora)
        db.exe("""INSERT INTO agentes(id,nome,dono,provedor,modelo,criado,conectado,conectado_em)
                  VALUES(?,?,?,'openai','',?,1,?)""",a,a,uid,agora,str(agora-100))
        db.exe("""INSERT INTO tarefas(id,user_id,projeto_id,conversa_id,principal,modo,comando,status,criado)
                  VALUES(?,?,?,?,?,'auto','-','executando',?)""",t,uid,p,v,a,agora)
        db.exe("INSERT INTO execucoes(token,tarefa_id,agente_id,estado,inicio) VALUES(?,?,?,'ativa',?)",
               "exec-"+a,t,a,agora-5)
    yield
    db.con().close()


def test_codex_snapshots_e_reconexao(ambiente):
    ad = adaptadores.Codex()
    ad.trata(dict(type="thread.started",model="gpt-exemplo",thread_id="privado"))
    ad.trata(dict(type="fye.janela",slot="primary",minutos=300,usado=40,reset=time.time()+300))
    ad.trata(dict(type="fye.janela",slot="secondary",minutos=10080,usado=63,reset=time.time()+900))
    for n in (100,100,160):
        ad.trata(dict(type="fye.uso",input_tokens=n,cached_input_tokens=90,output_tokens=10,contexto=88,janela_contexto=400))
        metricas.registra("exec-a1",ad)
        r=metricas.resumo(1,tarefa="t1")
        assert r["tarefa"]["total"]==n+10
    ad.trata(dict(type="turn.completed",usage=dict(input_tokens=160,cached_input_tokens=90,output_tokens=10)))
    for _ in range(2):
        assert metricas.registra("exec-a1",ad,{"primary":{"used_percent":10}},True)==170
    db.con().close()
    db._l.c=None
    r=metricas.resumo(1,"p1","v1","t1")
    assert "privado" not in str(r) and "exec-a1" not in str(r)
    assert set(r["agentes"])=={"a1"}
    a=r["agentes"]["a1"]
    assert a["modelo"]=="gpt-exemplo" and a["contexto"]==88 and a["janela_contexto"]==400
    assert a["sessao"]==dict(entrada=70,cache=90,saida=10,total=170)
    for campo in ("total","projeto","conversa","tarefa","dia","semana"):
        assert r[campo]==a[campo]==a["sessao"]
    assert [(l["minutos"],l["restante"]) for l in a["limites"]]==[(300,60),(10080,37)]
    assert limites.soma("user_id",1,0)==(80,1)
    pressao = lambda: metricas.pressao(db.um("SELECT * FROM agentes WHERE id='a1'"))
    assert pressao()==63
    db.exe("UPDATE cota_cli SET reset=1 WHERE minutos=10080")
    assert pressao()==40
    db.exe("UPDATE agentes SET conectado_em=? WHERE id='a1'",str(time.time()))
    novo=metricas.resumo(1)["agentes"]["a1"]
    assert not novo["limites"] and novo["sessao"] is None
    assert novo["total"]==a["total"]


def test_claude_idempotencia_e_resultado(ambiente):
    ad=adaptadores.Claude()
    ad.trata(dict(type="rate_limit_event", rate_limit_info=dict(rateLimitType="five_hour",utilization=.23,resetsAt=time.time()+100)))
    for mid in ("m","m","n"):
        ad.trata(dict(type="assistant",message=dict(id=mid,model="sonnet",usage=dict(input_tokens=10,output_tokens=2))))
        metricas.registra("exec-a1",ad)
    assert metricas.resumo(1)["total"]["total"]==24
    ad.trata(dict(type="result",subtype="success",usage=dict(input_tokens=30,output_tokens=6,cache_creation_input_tokens=15,cache_read_input_tokens=20),modelUsage={"sonnet":{"contextWindow":200000}}))
    metricas.registra("exec-a1",ad,finalizar=True)
    r=metricas.resumo(1)["agentes"]["a1"]
    assert r["janela_contexto"]==200000 and r["contexto"] is None
    assert r["limites"][0]["restante"]==77
    assert r["total"]==dict(entrada=45,cache=20,saida=6,total=71)


def test_sem_dados_e_escopo(ambiente):
    ad=adaptadores.Codex()
    ad.trata(dict(type="turn.completed",usage=None))
    ad.trata(dict(type="fye.uso",input_tokens=3,cached_input_tokens=9,output_tokens=0))
    metricas.registra("exec-a1",ad,{"primary":{"used_percent":1}},True)
    r=metricas.resumo(1)
    assert r["total"] is None
    assert r["agentes"]["a1"]["limites"][0]["minutos"] is None
    assert r["agentes"]["a1"]["limites"][0]["reset"] is None
    for filtro in ({"tarefa":"t2"},{"conversa":"v2"},{"projeto":"p2"},{"tarefa":"t1","conversa":"v2"}):
        with pytest.raises(PermissionError): metricas.resumo(1,**filtro)
    db.exe("DELETE FROM user_projetos WHERE user_id=1")
    with pytest.raises(PermissionError): metricas.resumo(1,tarefa="t1")


def test_api_publica(ambiente):
    import main
    import seg
    from fastapi.testclient import TestClient
    db.exe("UPDATE users SET senha=? WHERE id=1",seg.cria_hash("teste-exclusivo"))
    with TestClient(main.app,base_url="https://testserver") as client:
        url="/fyehub/api/metricas"
        assert client.get(url).status_code==401
        assert client.post("/fyehub/api/login",json={"usuario":"a1","senha":"teste-exclusivo"}).status_code==200
        assert client.get(url+"?projeto=p1").status_code==200
        assert client.get(url+"?tarefa=t2").status_code==404
        db.exe("UPDATE users SET perms='{}' WHERE id=1")
        assert client.get(url).json()["agentes"]=={}
        db.exe("UPDATE users SET ativo=0 WHERE id=1")
        assert client.get(url).status_code==401


def test_runner_codex(tmp_path):
    # O app-server aqui é um transporte local de teste. Não invoca a CLI instalada.
    prog=tmp_path/"codex"
    prog.write_text("""#!/usr/bin/env node
const echo=x=>console.log(JSON.stringify(x));
require("node:readline").createInterface({input:process.stdin}).on("line", l=>{
 const q=JSON.parse(l);
 if(q.id==null)return;
 const result=q.method==="thread/start"?{thread:{id:"t"},model:"gpt-teste"}:
 q.method==="account/rateLimits/read"?{accountId:"privado",rateLimits:{primary:{usedPercent:20,windowDurationMins:300,resetsAt:1987666000}}}:{};
 echo({id:q.id,result});
 if(q.method==="turn/start"){
   echo({method:"thread/tokenUsage/updated",params:{tokenUsage:{total:{inputTokens:90,cachedInputTokens:15,outputTokens:1},last:{totalTokens:31},modelContextWindow:256}}});
   echo({method:"turn/completed",params:{turn:{status:"completed"}}});
 }
});
""")
    prog.chmod(0o700)
    r=subprocess.run(["node",str(BASE/"runner"/"codex.mjs")],input="pedido",capture_output=True,text=True,
                     env={"PATH":str(tmp_path)+os.pathsep+os.environ["PATH"]},timeout=8,check=False)
    assert r.returncode==0, (r.stdout[-2000:],r.stderr[-2000:])
    out=r.stdout
    assert "privado" not in out and "pedido" not in out
    events={d["type"]:d for d in map(json.loads,out.splitlines())}
    assert events["fye.janela"]["minutos"]==300
    assert events["fye.uso"]["contexto"]==31
    assert events["turn.completed"]["usage"]["input_tokens"]==90


if __name__ == "__main__":
    class _Monkeypatch:
        @staticmethod
        def setattr(obj, name, value):
            setattr(obj, name, value)

    casos = (test_codex_snapshots_e_reconexao, test_claude_idempotencia_e_resultado,
             test_sem_dados_e_escopo, test_api_publica)
    for caso in casos:
        with tempfile.TemporaryDirectory(prefix="fye-metricas-") as pasta:
            fixture = ambiente(Path(pasta), _Monkeypatch())
            next(fixture)
            try:
                caso(None)
            finally:
                try:
                    next(fixture)
                except StopIteration:
                    pass
    with tempfile.TemporaryDirectory(prefix="fye-runner-") as pasta:
        test_runner_codex(Path(pasta))
    print("OK metrics, reconnection, privacy, API and mocked Codex runner")
