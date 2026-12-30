"""Senhas, sessões, CSRF e força bruta."""
import base64, hashlib, hmac, os, re, secrets, time
from fastapi import HTTPException, Request
import db

COOKIE = "fyehub_s"
OCIOSO, MAXIMO = 2 * 3600, 12 * 3600
SEGREDO = re.compile(r"(sk-[A-Za-z0-9_\-]{8,}|fye_[A-Za-z0-9_\-]{20,}|eyJ[A-Za-z0-9_\-]{10,}\.[A-Za-z0-9_.\-]+|-----BEGIN [A-Z ]*PRIVATE KEY-----[\s\S]*?(?:-----END [A-Z ]*PRIVATE KEY-----|$))")


CHAVES = re.compile(r"\b(gh[pousr]_[A-Za-z0-9]{20,}|github_pat_\w{20,}|glpat-[\w-]{16,}|AKIA[0-9A-Z]{16}|AIza[\w-]{30,}|xox[abprs]-[\w-]{10,}|[rsp]k_(?:live|test)_\w{10,}|whsec_\w{10,}|npm_[A-Za-z0-9]{30,}|\$2[aby]\$\d\d\$[./A-Za-z0-9]{50,}|APP_USR-[\w-]{10,})")
CAMPO = re.compile(r"""((?:[\w.-]*(?:senha|passwo?r?d|passwd|pwd|secret|segredo|token|api[_-]?key|app[_-]?key|private[_-]?key|access[_-]?key|credencial|credential)[\w.-]*)["']?\s*(?:=>|[:=])\s*)("[^"\n]{3,}"|'[^'\n]{3,}'|[^\s"',;&|)]{3,})""", re.I)
OPCAO = re.compile(r"(--?(?:password|senha|token|secret|api-key)[ =])\S+|(\b(?:mysql|mysqldump|mariadb)\b[^\n|;]*? -p)\S+|(\b(?:Bearer|Basic) )[\w.+/=~-]{8,}", re.I)
URLSENHA = re.compile(r"(\b[a-z][a-z0-9+.-]*://[^\s/:@]*:)[^\s/@]+(@)", re.I)


def limpa(t):
    return SEGREDO.sub("•••", t or "")


def censura(t):
    """Para o terminal: além dos formatos de chave conhecidos, esconde valores de senha, token e segredo em comandos e saídas."""
    t = CHAVES.sub("•••", limpa(t))
    t = URLSENHA.sub(r"\1•••\2", OPCAO.sub(lambda m: (m[1] or m[2] or m[3]) + "•••", t))
    return CAMPO.sub(r"\1•••", t)


def _scrypt(s, sal):
    return hashlib.scrypt(s.encode(), salt=sal, n=2**15, r=8, p=1, maxmem=64 * 1024 * 1024, dklen=32)


def cria_hash(s):
    sal = secrets.token_bytes(16)
    return base64.b64encode(sal).decode() + "$" + base64.b64encode(_scrypt(s, sal)).decode()


def confere(s, h):
    sal, d = (base64.b64decode(x) for x in h.split("$"))
    return hmac.compare_digest(_scrypt(s, sal), d)


FALSO = cria_hash(secrets.token_hex(16))


def h(t):
    return hashlib.sha256(t.encode()).hexdigest()


def ip(req: Request):  # nginx sobrescreve X-Real-IP; atrás do Cloudflare é o IP da borda, por isso também limitamos por usuário
    return req.headers.get("x-real-ip") or (req.client.host if req.client else "?")


def bloqueio(chaves):
    t = time.time()
    db.exe("DELETE FROM falhas WHERE em<?", t - 3600)
    for c, maximo in chaves:
        if db.um("SELECT COUNT(*) n FROM falhas WHERE chave=? AND em>?", c, t - 900)["n"] >= maximo:
            raise HTTPException(429, "Muitas tentativas. Aguarde 15 minutos.")


def entra(req, usuario, senha):
    chaves = [("u:" + usuario.lower()[:64], 6), ("i:" + ip(req), 40)]
    bloqueio(chaves)
    # registra a falha antes de conferir: tentativas em paralelo não escapam do limite
    t = time.time()
    with db.tx() as c:
        c.executemany("INSERT INTO falhas VALUES(?,?)", [(k, t) for k, _ in chaves])
    u = db.um("SELECT * FROM users WHERE usuario=?", usuario)
    ok = confere(senha, u["senha"] if u else FALSO)
    if not (ok and u and u["ativo"]):
        db.auditar("anônimo", "login_falhou", usuario[:64])
        raise HTTPException(401, "Usuário ou senha inválidos.")
    db.exe("DELETE FROM falhas WHERE chave=? OR (chave=? AND em=?)", chaves[0][0], chaves[1][0], t)
    tok, csrf = secrets.token_urlsafe(32), secrets.token_urlsafe(24)
    db.exe("INSERT INTO sessoes VALUES(?,?,?,?,?,?,?)", h(tok), u["id"], csrf, t, t, t + MAXIMO, ip(req))
    db.exe("DELETE FROM sessoes WHERE expira<?", t)
    db.exe("UPDATE users SET ultimo_acesso=? WHERE id=?", t, u["id"])
    db.auditar(u["usuario"], "login", u["id"])
    return tok, csrf


def usuario(req: Request):
    """Dependência: sessão válida e usuário ativo, conferidos a cada requisição (revogação imediata)."""
    tok, t = req.cookies.get(COOKIE, ""), time.time()
    s = db.um("SELECT * FROM sessoes WHERE hash=?", h(tok)) if tok else None
    if not s or s["expira"] < t or s["ultimo"] < t - OCIOSO:
        raise HTTPException(401, "Sessão expirada.")
    u = db.um("SELECT * FROM users WHERE id=? AND ativo=1", s["user_id"])
    if not u:
        raise HTTPException(401, "Acesso bloqueado.")
    if req.method not in ("GET", "HEAD") and not hmac.compare_digest(req.headers.get("x-csrf", ""), s["csrf"]):
        raise HTTPException(403, "Requisição não autorizada (CSRF).")
    if t - s["ultimo"] > 60:
        db.exe("UPDATE sessoes SET ultimo=? WHERE hash=?", t, s["hash"])
    u["csrf"], u["sessao"] = s["csrf"], s["hash"]
    return u
