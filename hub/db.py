"""Banco do FYE HUB (SQLite WAL, isolado dos bancos dos outros sites)."""
import hashlib, json, os, sqlite3, threading, time
from contextlib import contextmanager

DADOS = os.environ.get("FYEHUB_DADOS", "/var/lib/fyehub")
ARQ = os.path.join(DADOS, "hub.db")
_l = threading.local()
_escrita = threading.RLock()

PERMS = {  # permissões por usuário: tudo negado por padrão
    "terminal_interativo": False, "monitorar_servidor": False, "agente_proprio": False, "dois_agentes": False, "ver_projetos": True, "modificar": False, "criar_sites": False,
    "criar_bancos": False, "enviar_arquivos": False, "executar_testes": False, "publicar": False,
    "criar_backups": False, "restaurar": False, "dominios": False}
LIMITES = {"projetos": 3, "agentes_proprios": 1, "tarefas_simultaneas": 1, "tokens_dia": 500_000, "tokens_mes": 5_000_000,
           "armazenamento_mb": 300, "cpu": 1.0, "memoria_mb": 1024, "tempo_min": 20}
TETO = {"projetos": 50, "agentes_proprios": 10, "tarefas_simultaneas": 3, "tokens_dia": 10**9, "tokens_mes": 10**10,
        "armazenamento_mb": 5000, "cpu": 2.0, "memoria_mb": 2048, "tempo_min": 120}

COTA_MIN, COTA_TETO = 100, 20000   # MB por projeto; o painel também respeita o disco livre da VPS

SCHEMA = """
CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY, nome TEXT NOT NULL, usuario TEXT NOT NULL UNIQUE COLLATE NOCASE, email TEXT,
 senha TEXT NOT NULL, ativo INTEGER NOT NULL DEFAULT 1, criado REAL NOT NULL, ultimo_acesso REAL, perms TEXT NOT NULL, limites TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS sessoes(hash TEXT PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
 csrf TEXT NOT NULL, criado REAL NOT NULL, ultimo REAL NOT NULL, expira REAL NOT NULL, ip TEXT);
CREATE TABLE IF NOT EXISTS falhas(chave TEXT NOT NULL, em REAL NOT NULL);
CREATE TABLE IF NOT EXISTS agency_delivery(tid TEXT PRIMARY KEY REFERENCES tarefas(id) ON DELETE CASCADE,data TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS studio(id TEXT PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE, status TEXT NOT NULL, dados TEXT NOT NULL,
 versao INTEGER NOT NULL DEFAULT 1, tarefa TEXT, pausado INTEGER NOT NULL DEFAULT 0, cancelar INTEGER NOT NULL DEFAULT 0, criado REAL NOT NULL, em REAL NOT NULL);
CREATE TABLE IF NOT EXISTS agency_steps(tid TEXT REFERENCES tarefas(id) ON DELETE CASCADE,
 idx INTEGER, result TEXT NOT NULL, PRIMARY KEY(tid,idx));
CREATE TABLE IF NOT EXISTS agency_control(tid TEXT PRIMARY KEY REFERENCES tarefas(id) ON DELETE CASCADE,
 paused INTEGER NOT NULL DEFAULT 0, manual INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS radar(uid INTEGER REFERENCES users(id) ON DELETE CASCADE,
 pid TEXT REFERENCES projetos(id) ON DELETE CASCADE, data TEXT NOT NULL, PRIMARY KEY(uid,pid));
CREATE TABLE IF NOT EXISTS agency_config(user_id INTEGER REFERENCES users(id) ON DELETE CASCADE,
 projeto_id TEXT REFERENCES projetos(id) ON DELETE CASCADE, dados TEXT NOT NULL, PRIMARY KEY(user_id,projeto_id));
CREATE INDEX IF NOT EXISTS i_falhas ON falhas(chave, em);
CREATE TABLE IF NOT EXISTS agentes(id TEXT PRIMARY KEY, nome TEXT NOT NULL, icone TEXT, provedor TEXT NOT NULL, modelo TEXT NOT NULL,
 cred BLOB, cred_fim TEXT, dono INTEGER REFERENCES users(id) ON DELETE CASCADE, ativo INTEGER NOT NULL DEFAULT 1, manutencao INTEGER NOT NULL DEFAULT 0,
 bloqueado INTEGER NOT NULL DEFAULT 0, prioridade INTEGER NOT NULL DEFAULT 5, concorrencia INTEGER NOT NULL DEFAULT 1,
 tokens_dia INTEGER NOT NULL DEFAULT 2000000, usd_mes REAL NOT NULL DEFAULT 50, preco_in REAL NOT NULL DEFAULT 0, preco_cache REAL NOT NULL DEFAULT 0,
 preco_out REAL NOT NULL DEFAULT 0, ultimo_ok REAL, ultimo_erro TEXT, erro_em REAL, limite_ate REAL, criado REAL NOT NULL);
CREATE TABLE IF NOT EXISTS user_agentes(user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE, agente_id TEXT NOT NULL REFERENCES agentes(id) ON DELETE CASCADE, PRIMARY KEY(user_id,agente_id));
CREATE TABLE IF NOT EXISTS projetos(id TEXT PRIMARY KEY, nome TEXT NOT NULL, descricao TEXT, dominio TEXT, dir_prod TEXT, tecnologia TEXT,
 dono INTEGER REFERENCES users(id), status TEXT NOT NULL DEFAULT 'ativo', origem TEXT NOT NULL, previa_token TEXT NOT NULL UNIQUE, versao TEXT, criado REAL NOT NULL);
CREATE TABLE IF NOT EXISTS user_projetos(user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE, projeto_id TEXT NOT NULL REFERENCES projetos(id) ON DELETE CASCADE,
 modificar INTEGER NOT NULL DEFAULT 0, publicar INTEGER NOT NULL DEFAULT 0, PRIMARY KEY(user_id,projeto_id));
CREATE TABLE IF NOT EXISTS conversas(id TEXT PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE, projeto_id TEXT NOT NULL REFERENCES projetos(id), titulo TEXT NOT NULL, criado REAL NOT NULL);
CREATE TABLE IF NOT EXISTS tarefas(id TEXT PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id), projeto_id TEXT NOT NULL REFERENCES projetos(id), conversa_id TEXT NOT NULL REFERENCES conversas(id),
 principal TEXT NOT NULL, colaborador TEXT, modo TEXT NOT NULL, papeis TEXT, comando TEXT NOT NULL, anexos TEXT NOT NULL DEFAULT '[]', status TEXT NOT NULL, erro TEXT, criado REAL NOT NULL,
 inicio REAL, fim REAL, base TEXT, final TEXT, resumo TEXT, arquivos TEXT, cancelar INTEGER NOT NULL DEFAULT 0, tentativas INTEGER NOT NULL DEFAULT 0);
CREATE INDEX IF NOT EXISTS i_tarefas ON tarefas(status, criado);
CREATE TABLE IF NOT EXISTS execucoes(token TEXT PRIMARY KEY, tarefa_id TEXT NOT NULL REFERENCES tarefas(id), agente_id TEXT NOT NULL, estado TEXT NOT NULL, atividade TEXT NOT NULL DEFAULT 'analisando', inicio REAL NOT NULL, fim REAL);
CREATE TABLE IF NOT EXISTS eventos(id INTEGER PRIMARY KEY AUTOINCREMENT, tarefa_id TEXT NOT NULL REFERENCES tarefas(id), agente_id TEXT, tipo TEXT NOT NULL, texto TEXT NOT NULL, em REAL NOT NULL);
CREATE INDEX IF NOT EXISTS i_eventos ON eventos(tarefa_id, id);
CREATE TABLE IF NOT EXISTS parciais(tarefa_id TEXT PRIMARY KEY, agente_id TEXT, texto TEXT NOT NULL, em REAL NOT NULL);
CREATE TABLE IF NOT EXISTS saidas(tarefa_id TEXT NOT NULL, agente_id TEXT NOT NULL, texto TEXT NOT NULL, em REAL NOT NULL, PRIMARY KEY(tarefa_id,agente_id));
CREATE TABLE IF NOT EXISTS conexoes(agente_id TEXT PRIMARY KEY, estado TEXT NOT NULL, url TEXT, codigo TEXT, erro TEXT, em REAL NOT NULL);
CREATE TABLE IF NOT EXISTS testes(agente_id TEXT PRIMARY KEY, token TEXT NOT NULL, em REAL NOT NULL);
CREATE TABLE IF NOT EXISTS pulso(id INTEGER PRIMARY KEY CHECK(id=1), em REAL NOT NULL);
CREATE TABLE IF NOT EXISTS consumo(id INTEGER PRIMARY KEY, tarefa_id TEXT, user_id INTEGER, projeto_id TEXT, agente_id TEXT NOT NULL, tok_in INTEGER NOT NULL, tok_cache INTEGER NOT NULL, tok_out INTEGER NOT NULL, usd REAL NOT NULL, em REAL NOT NULL);
CREATE INDEX IF NOT EXISTS i_consumo ON consumo(user_id, em);
CREATE INDEX IF NOT EXISTS i_consumo_ag ON consumo(agente_id, em);
CREATE TABLE IF NOT EXISTS aprovacoes(id INTEGER PRIMARY KEY, tipo TEXT NOT NULL, projeto_id TEXT NOT NULL, tarefa_id TEXT, user_id INTEGER, dados TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'pendente', criado REAL NOT NULL, decidido REAL);
CREATE TABLE IF NOT EXISTS versoes(id INTEGER PRIMARY KEY, projeto_id TEXT NOT NULL REFERENCES projetos(id), versao TEXT NOT NULL, tarefa_id TEXT, tipo TEXT NOT NULL, backup TEXT, em REAL NOT NULL);
CREATE TABLE IF NOT EXISTS auditoria(id INTEGER PRIMARY KEY AUTOINCREMENT, em REAL NOT NULL, ator TEXT NOT NULL, acao TEXT NOT NULL, alvo TEXT, dados TEXT, ant TEXT NOT NULL, hash TEXT NOT NULL);
CREATE TRIGGER IF NOT EXISTS aud_u BEFORE UPDATE ON auditoria BEGIN SELECT RAISE(ABORT,'auditoria imutável'); END;
CREATE TRIGGER IF NOT EXISTS aud_d BEFORE DELETE ON auditoria BEGIN SELECT RAISE(ABORT,'auditoria imutável'); END;
"""


def con():
    c = getattr(_l, "c", None)
    if c is None:
        c = _l.c = sqlite3.connect(ARQ, timeout=20, isolation_level=None)
        c.row_factory = sqlite3.Row
        c.execute("PRAGMA journal_mode=WAL"); c.execute("PRAGMA foreign_keys=ON"); c.execute("PRAGMA synchronous=NORMAL")
    return c


@contextmanager
def tx():
    with _escrita:
        c = con()
        if c.in_transaction:
            yield c
            return
        c.execute("BEGIN IMMEDIATE")
        try:
            yield c
            c.execute("COMMIT")
        except BaseException:
            c.execute("ROLLBACK")
            raise


def um(sql, *a):
    r = con().execute(sql, a).fetchone()
    return dict(r) if r else None


def todos(sql, *a):
    return [dict(r) for r in con().execute(sql, a).fetchall()]


def exe(sql, *a):
    with tx() as c:
        return c.execute(sql, a)


def auditar(ator, acao, alvo="", **dados):
    with tx() as c:
        r = c.execute("SELECT hash FROM auditoria ORDER BY id DESC LIMIT 1").fetchone()
        ant, em, d = (r[0] if r else "0" * 64), time.time(), json.dumps(dados, ensure_ascii=False, sort_keys=True)
        h = hashlib.sha256("|".join((ant, repr(em), ator, acao, str(alvo), d)).encode()).hexdigest()
        c.execute("INSERT INTO auditoria(em,ator,acao,alvo,dados,ant,hash) VALUES(?,?,?,?,?,?,?)", (em, ator, acao, str(alvo), d, ant, h))


def auditoria_integra():
    ant = "0" * 64
    for r in con().execute("SELECT * FROM auditoria ORDER BY id"):
        h = hashlib.sha256("|".join((ant, repr(r["em"]), r["ator"], r["acao"], r["alvo"], r["dados"])).encode()).hexdigest()
        if r["ant"] != ant or r["hash"] != h:
            return False
        ant = h
    return True


def evento(tarefa, tipo, texto, agente=None):
    exe("INSERT INTO eventos(tarefa_id,agente_id,tipo,texto,em) VALUES(?,?,?,?,?)", tarefa, agente, tipo, texto[:20000], time.time())


def cota(p, limites_usuario):
    """Cota de armazenamento em vigor: a do projeto, definida no painel; sem ela, a padrão do usuário."""
    return p["cota_mb"] or int({**LIMITES, **json.loads(limites_usuario)}["armazenamento_mb"])


def parcial(tarefa, agente, texto):
    """Resposta que ainda está sendo escrita; some quando a mensagem completa entra em eventos."""
    if texto: exe("INSERT INTO parciais VALUES(?,?,?,?) ON CONFLICT(tarefa_id) DO UPDATE SET agente_id=excluded.agente_id, texto=excluded.texto, em=excluded.em", tarefa, agente, texto[-20000:], time.time())
    else: exe("DELETE FROM parciais WHERE tarefa_id=?", tarefa)


def saida(tarefa, agente, texto):
    """Saída de um comando que ainda está rodando; some quando a saída completa entra em eventos."""
    if texto: exe("INSERT INTO saidas VALUES(?,?,?,?) ON CONFLICT(tarefa_id,agente_id) DO UPDATE SET texto=excluded.texto, em=excluded.em", tarefa, agente, texto, time.time())
    else: exe("DELETE FROM saidas WHERE tarefa_id=? AND agente_id=?", tarefa, agente)


def inicia():
    os.makedirs(DADOS, exist_ok=True)
    con().executescript(SCHEMA)
    import metricas, ordens
    con().executescript(ordens.SCHEMA)
    metricas.inicia()
    with tx():
        if "favorita" not in {r["name"] for r in todos("PRAGMA table_info(conversas)")}:
            exe("ALTER TABLE conversas ADD COLUMN favorita INTEGER NOT NULL DEFAULT 0")
        exe("""CREATE TABLE IF NOT EXISTS envios(
            user_id INTEGER NOT NULL, chave TEXT NOT NULL, assinatura TEXT NOT NULL,
            tarefa_id TEXT NOT NULL REFERENCES tarefas(id) ON DELETE CASCADE, PRIMARY KEY(user_id,chave))""")
        exe("CREATE INDEX IF NOT EXISTS i_tarefas_usuario ON tarefas(user_id, criado)")
    tem = {r["name"] for r in todos("PRAGMA table_info(agentes)")}
    for c, d in (("conectado", "INTEGER NOT NULL DEFAULT 0"), ("plano", "TEXT"), ("conta", "TEXT"), ("conectado_em", "TEXT"), ("reconectar", "INTEGER NOT NULL DEFAULT 0"),
                 ("verificado", "INTEGER NOT NULL DEFAULT 1")):   # 0: conexão nova em teste; 2: não passou no teste
        if c not in tem: exe(f"ALTER TABLE agentes ADD COLUMN {c} {d}")
    if "cota_mb" not in {r["name"] for r in todos("PRAGMA table_info(projetos)")}: exe("ALTER TABLE projetos ADD COLUMN cota_mb INTEGER")
    pc = {r["name"] for r in todos("PRAGMA table_info(projetos)")}
    if "deploy_auto" not in pc: exe("ALTER TABLE projetos ADD COLUMN deploy_auto INTEGER NOT NULL DEFAULT 1")   # vale para quem tem destino de produção; o dono pediu ligado em todos, atuais e futuros
    if "paginas" not in pc: exe("ALTER TABLE projetos ADD COLUMN paginas TEXT NOT NULL DEFAULT ''")   # endereços extras conferidos depois de publicar
    if "tipo" not in {r["name"] for r in todos("PRAGMA table_info(tarefas)")}: exe("ALTER TABLE tarefas ADD COLUMN tipo TEXT NOT NULL DEFAULT 'trabalho'")   # conversa: só leitura, sem cópia do projeto
    if "arquivada" not in {r["name"] for r in todos("PRAGMA table_info(conversas)")}: exe("ALTER TABLE conversas ADD COLUMN arquivada REAL")
    for i, nome, ic, prov, modelo in (("claude", "Claude", "✳", "anthropic", "claude-sonnet-5-6"),
                                      ("codex-1", "Codex 1", "◈", "openai", ""), ("codex-2", "Codex 2", "◇", "openai", "")):
        exe("INSERT OR IGNORE INTO agentes(id,nome,icone,provedor,modelo,ativo,criado) VALUES(?,?,?,?,?,0,?)", i, nome, ic, prov, modelo, time.time())
