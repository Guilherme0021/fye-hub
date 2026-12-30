"""Tradução dos eventos oficiais de cada CLI para uma interface comum.
Cada adaptador recebe uma linha JSON e devolve [(tipo, texto)], guardando sessão, resposta final e erro."""
import json, re, time
from datetime import datetime, timedelta, timezone

TESTE = re.compile(r"\b(test|pytest|jest|vitest|phpunit|lint|node --check|npm run build)\b")


def _curto(t, n=300):
    t = " ".join(str(t or "").split())
    return t if len(t) <= n else t[:n - 1] + "…"


def _cmd(c):
    """O comando como o agente pediu, sem o invólucro "bash -lc" da CLI."""
    if isinstance(c, list): c = " ".join(map(str, c))
    c = str(c or "").strip(); m = re.fullmatch(r"(?:/usr)?(?:/bin/)?(?:ba|z)?sh -l?c (['\"])(.*)\1", c, re.S)
    return (m[2].replace("'\\''", "'") if m else c)[:2000]


def _saida(t, codigo=0):
    """Fim da saída de um comando: o bastante para acompanhar, sem guardar arquivos inteiros."""
    t = re.sub(r"\x1b\[[0-9;?]*[A-Za-z]|\r(?!\n)", "", str(t or "")).rstrip()
    if t == "(Bash completed with no output)": t = ""
    if len(t) > 6000: t = "[…]\n" + t[-6000:].split("\n", 1)[-1]
    if codigo: return [("falhou", (t + "\n" if t else "") + f"código de saída {codigo}")]
    return [("saida", t)] if t else [("saida", "(sem saída)")]


def _msg(t):   # o Codex repassa o corpo JSON do erro do provedor
    try: return json.loads(t)["error"]["message"]
    except (ValueError, KeyError, TypeError): return t


COTA = re.compile(r"(hit|reached|exceeded) your .{0,40}limit|usage limit|out of (extra )?usage|usage credits", re.I)
LOGIN = re.compile(r"/login|not logged in|log ?in again|sign in again|authentication_|oauth|refresh token|token (has )?(expired|revoked)|\b401\b", re.I)


def renovacao(t):
    """Hora da renovação escrita na mensagem do provedor (UTC, como o contêiner); sem ela, tenta de novo em 30 minutos."""
    m = re.search(r"at (?:([A-Z][a-z]{2}) (\d{1,2})(?:st|nd|rd|th)?,? (\d{4}),? )?(\d{1,2}):(\d{2}) ([AP]M)", t or "")
    if m:
        ag = datetime.now(timezone.utc); h = int(m[4]) % 12 + (12 if m[6] == "PM" else 0)
        try:
            d = datetime.strptime(f"{m[1]} {m[2]} {m[3]}", "%b %d %Y").replace(tzinfo=timezone.utc) if m[1] else ag
            d = d.replace(hour=h, minute=int(m[5]), second=0, microsecond=0) + timedelta(minutes=1)
            if not m[1] and d < ag: d += timedelta(days=1)
            return min(max(d.timestamp(), time.time() + 5), time.time() + 32 * 86400)
        except ValueError: pass
    s = sum(int(n) * {"d": 86400, "h": 3600, "m": 60}[u[0].lower()] for n, u in re.findall(r"(\d+)\s*(days?|hours?|hrs?|h|minutes?|mins?|m|d)\b", t or "", re.I))
    return time.time() + min(max(s, 1800), 8 * 86400)


def _tokens(n):
    return n if type(n) is int and 0 <= n <= 10**12 else None


def _epoca(n):
    return n if type(n) in (int, float) and 0 < n < 253402300800 else None


class Base:
    """limite: hora em que o provedor renova a cota; login: a conta precisa ser reconectada; extra: o provedor passaria a cobrar uso adicional."""
    def __init__(self):
        self.sessao, self.final, self.erro, self.limite, self.login, self.extra, self.uso = None, "", None, None, False, False, [0, 0, 0]
        self.bash, self.janelas = set(), {}
        self.modelo = self.contexto = self.janela_contexto = None
        self.medido = self.novidade = False
        self.mensagens = {}

    def modelo_atual(self, valor):
        if isinstance(valor, str) and re.fullmatch(r"[a-zA-Z0-9_.:/@-]{1,96}", valor) and not valor.startswith(("sk-", "fye_", "eyJ")):
            self.modelo = valor
            self.novidade = True

    def janela(self, slot, minutos, usado, reset):
        if slot not in ("primary", "secondary", "five_hour", "seven_day", "geral"): return
        reset = _epoca(reset)
        if type(usado) not in (int, float) or not 0 <= usado <= 100: usado = None
        if not reset and usado is None: return
        self.janelas[slot] = {"minutos": _tokens(minutos) or None, "usado": usado, "reset": reset, "em": time.time()}
        self.novidade = True

    def medicao(self, valores):
        if all(_tokens(n) is not None for n in valores):
            self.uso = valores
            self.medido = self.novidade = True

    def falhou(self, t):
        self.erro = _curto(t, 400)
        if COTA.search(self.erro): self.limite = self.limite or renovacao(self.erro)
        elif LOGIN.search(self.erro): self.login = True

    def linha(self, l):
        try: d = json.loads(l)
        except ValueError: return []
        # propaganda de plano e de créditos do provedor não vai para a conversa; o HUB avisa do limite por conta própria
        return [(k, t) for k, t in (self.trata(d) if isinstance(d, dict) else []) if not (k in ("aviso", "mensagem") and len(t) < 400 and COTA.search(t))]


class Claude(Base):
    ACAO = {"Read": "analisando", "Glob": "analisando", "Grep": "analisando", "Write": "criando", "Edit": "programando"}

    def trata(self, d):
        t, out = d.get("type"), []
        self.sessao = d.get("session_id") or self.sessao
        if t == "system" and d.get("subtype") == "init":
            self.modelo_atual(d.get("model"))
        elif t == "rate_limit_event":
            i = d.get("rate_limit_info") or {}
            tipo = i.get("rateLimitType")
            fracao = i.get("utilization")
            pct = round(fracao * 100, 3) if type(fracao) in (int, float) and 0 <= fracao <= 1 else None
            if tipo in ("five_hour", "seven_day", None):
                self.janela(tipo or "geral", {"five_hour":300, "seven_day":10080}.get(tipo), pct, i.get("resetsAt"))
            if i.get("isUsingOverage"): self.extra = True
            if i.get("status") == "rejected" or self.extra: self.limite = _epoca(i.get("resetsAt")) or time.time() + 1800
        elif t == "stream_event":
            e = d.get("event") or {}
            if e.get("type") == "message_start": out.append(("parcial0", ""))
            elif e.get("type") == "content_block_delta" and (e.get("delta") or {}).get("type") == "text_delta": out.append(("parcial", e["delta"].get("text") or ""))
        elif t == "assistant":
            msg = d.get("message") or {}
            self.modelo_atual(msg.get("model"))
            # Um mesmo id aparece em vários blocos de ferramentas. Substitua o
            # contador daquele id até receber o total oficial do evento result.
            mid = msg.get("id")
            uso = self.contagem(msg.get("usage"))
            if isinstance(mid, str) and mid and uso and not getattr(self, "resultado", False):
                self.mensagens[mid] = uso
                self.medicao([sum(c) for c in zip(*self.mensagens.values())])
            for b in (d.get("message") or {}).get("content") or []:
                if b.get("type") == "text" and b.get("text", "").strip():
                    out.append(("mensagem", b["text"]))
                elif b.get("type") == "tool_use":
                    n, i = b.get("name", ""), b.get("input") or {}
                    if n == "Bash":
                        c = _cmd(i.get("command")); self.bash.add(b.get("id"))
                        out += [("estado", "testando" if TESTE.search(c) else "programando"), ("comando", c)]
                    else:
                        alvo = str(i.get("file_path") or i.get("pattern") or "").replace("/trabalho/", "")
                        out += [("estado", self.ACAO.get(n, "analisando")), ("arquivo" if n in ("Write", "Edit") else "leitura", f"{n} {_curto(alvo, 160)}")]
        elif t == "user":
            c = (d.get("message") or {}).get("content")
            for b in c if isinstance(c, list) else []:
                if b.get("type") == "tool_result" and b.get("tool_use_id") in self.bash:
                    x = b.get("content"); x = x if isinstance(x, str) else "\n".join(y.get("text", "") for y in x or [] if isinstance(y, dict))
                    m = re.match(r"Exit code (\d+)\n?", x) if b.get("is_error") else None
                    out += _saida(x[m.end():] if m else x, m[1] if m else "1" if b.get("is_error") else 0)
        elif t == "system" and d.get("subtype") == "api_retry":
            out.append(("aviso", f"Provedor instável ({d.get('error_status') or 'sem resposta'}); nova tentativa {d.get('attempt')}."))
        elif t == "result":
            self.final = d.get("result") or self.final
            uso = self.contagem(d.get("usage"))
            if uso:
                self.medicao(uso)
                self.resultado = True
            por_modelo = d.get("modelUsage") or {}
            m = por_modelo.get(self.modelo) if isinstance(por_modelo, dict) else None
            if isinstance(m, dict): self.janela_contexto = _tokens(m.get("contextWindow"))
            if d.get("is_error") or d.get("subtype") != "success": self.falhou(d.get("result") or d.get("subtype"))
        return out

    @staticmethod
    def contagem(u):
        if not isinstance(u, dict): return None
        entrada, saida = _tokens(u.get("input_tokens")), _tokens(u.get("output_tokens"))
        escrita, leitura = _tokens(u.get("cache_creation_input_tokens", 0)), _tokens(u.get("cache_read_input_tokens", 0))
        if None not in (entrada, saida, escrita, leitura): return [entrada + escrita, leitura, saida]


class Codex(Base):
    def trata(self, d):
        t, i, out = d.get("type"), d.get("item") or {}, []
        if t == "thread.started":
            self.sessao = d.get("thread_id")
            self.modelo_atual(d.get("model"))
        elif t == "fye.janela": self.janela(d.get("slot"), d.get("minutos"), d.get("usado"), d.get("reset"))
        elif t == "fye.delta":
            if d.get("item") != getattr(self, "item", None): self.item = d.get("item"); out.append(("parcial0", ""))
            out.append(("parcial", d.get("text") or ""))
        elif t == "fye.saida": out.append(("escrevendo", d.get("text") or ""))
        elif t == "turn.failed": self.falhou(_msg((d.get("error") or {}).get("message")) or "falha na execução")
        elif t in ("fye.uso", "turn.completed"):
            u = d if t == "fye.uso" else d.get("usage") or {}
            if isinstance(u, dict):
                entrada = _tokens(u.get("input_tokens"))
                c = _tokens(u.get("cached_input_tokens", 0))
                if entrada is not None and c is not None and entrada >= c:
                    self.medicao([entrada - c, c, u.get("output_tokens")])
            if t == "fye.uso":
                self.contexto = _tokens(d.get("contexto"))
                self.janela_contexto = _tokens(d.get("janela_contexto"))
        elif t == "error": out.append(("aviso", _curto(_msg(d.get("message")), 300)))
        elif t in ("item.started", "item.completed"):
            k = i.get("type")
            if k == "agent_message" and t == "item.completed":
                self.final = i.get("text") or ""
                out.append(("mensagem", self.final))
            elif k == "command_execution" and t == "item.started":
                c = _cmd(i.get("command"))
                out += [("estado", "testando" if TESTE.search(c) else "programando"), ("comando", c)]
            elif k == "command_execution": out += _saida(i.get("aggregated_output"), i.get("exit_code") or 0)
            elif k == "file_change" and t == "item.completed":
                for c in i.get("changes") or []:
                    cam = str(c.get("path", "")).replace("/trabalho/", "")
                    out += [("estado", "criando" if c.get("kind") == "add" else "programando"), ("arquivo", f"{c.get('kind', '')} {_curto(cam, 160)}")]
        return out


NOVO = {"anthropic": Claude, "openai": Codex}


def ultimo_json(t):
    """Último objeto JSON da resposta (bloco ```json ou objeto solto). None quando não houver."""
    for b in reversed(re.findall(r"```(?:json)?\s*(\{.*?\})\s*```", t or "", re.S)):
        try: return json.loads(b)
        except ValueError: pass
    i, dec = (t or "").find("{"), json.JSONDecoder()
    while i >= 0:
        try:
            d, _ = dec.raw_decode(t[i:])
            if isinstance(d, dict): return d
        except ValueError: pass
        i = t.find("{", i + 1)
    return None
