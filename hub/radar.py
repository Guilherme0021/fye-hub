"""Global Intelligence. Uma área privada por usuário e projeto. Sem chamadas a modelos."""
import hashlib
import json
import logging
import re
import time
from datetime import datetime
from zoneinfo import ZoneInfo

import db
import limites
import radar_sources

TZ = ZoneInfo("America/Sao_Paulo")
HOURS = [6, 9, 12, 15, 18, 21]
DEFAULT = [25, 20, 15, 15, 10, 10, 5]
LIMIT = 30


def initial():
    sources = dict.fromkeys(("Muse Spark", "vidIQ MCP", "Meta Ads Library", "Instagram Reels",
                             "Facebook", "TikTok Shop", "YouTube Shorts", "Product Hunt", "Reddit"),
                            "Configuração necessária")
    sources.update(dict.fromkeys(("Muse App", "TikTok Creative Center", "Google Trends",
                                  "GitHub Trending", "Google Play"), "Indisponível"))
    sources.update(apple="Desconectado", github="Desconectado")
    return dict(sources=sources, schedule=[False]*6, weights=DEFAULT, alerts=[False]*7,
                items=[], notifications=[], cache={}, queries=[], runs={}, used=0, day="")


def read(uid, pid):
    row = db.um("SELECT data FROM radar WHERE uid=? AND pid=?", uid, pid)
    return json.loads(row["data"]) if row else initial()


def public(d):
    return {k: d[k] for k in ("sources", "schedule", "weights", "alerts", "items",
                              "notifications", "used", "day", "queries")}


def write(uid, pid, d):
    db.exe("INSERT INTO radar VALUES(?,?,?) ON CONFLICT(uid,pid) DO UPDATE SET data=excluded.data",
           uid, pid, json.dumps(d, ensure_ascii=False))


def vector(values, size, kind=int):
    if not isinstance(values, list) or len(values) != size or any(
            type(n) is not kind or not 0 <= n <= 100 for n in values):
        raise ValueError("Confira a quantidade e a faixa dos valores.")
    return values


def notify(d, text):
    d["notifications"] = [text] + d["notifications"][:79]


def score(d, item):
    metrics = item["metrics"]
    item["score"] = None
    item["confidence"] = "Insuficiente"
    if metrics and item["evidence"].strip():
        item["score"] = round(sum(x*y for x, y in zip(metrics, d["weights"]))/100, 2)
        item["confidence"] = "Avaliação manual • sem verificação independente"


def change(uid, pid, body):
    action = body.get("action")
    if action == "search":
        return collect(uid, pid, body)
    with db.tx():
        d = read(uid, pid)
        if action == "config":
            d["weights"] = vector(body.get("weights"), 7)
            if sum(d["weights"]) != 100:
                raise ValueError("Os pesos devem somar 100.")
            d["schedule"] = vector(body.get("schedule"), 6, bool)
            d["alerts"] = vector(body.get("alerts"), 7, bool)
            for i in d["items"]:
                score(d, i)
        elif action == "item":
            i = next((x for x in d["items"] if x["id"] == body.get("id")), None)
            if not i:
                raise ValueError("Oportunidade não encontrada.")
            for key in ("monitor", "saved"):
                if key in body:
                    if type(body[key]) is not bool:
                        raise ValueError("Opção inválida.")
                    i[key] = body[key]
            if "evidence" in body:
                i["evidence"] = str(body["evidence"] or "")[:3000]
            if "metrics" in body:
                i["metrics"] = vector(body["metrics"], 7) if body["metrics"] else []
            if i["metrics"] and not i["evidence"].strip():
                raise ValueError("Documente a fonte e a justificativa das notas.")
            old = i["score"] or 0
            score(d, i)
            if d["alerts"][0] and (i["score"] or 0) > 90 >= old:
                notify(d, "Acima de 90 • " + i["title"])
        else:
            raise ValueError("Ação inválida.")
        write(uid, pid, d)
        return public(d)


def observe(item, hit, d):
    if "stars" not in hit:
        return
    samples = item.setdefault("samples", [])
    now = time.time()
    n = hit["stars"]
    if samples and now - samples[-1][0] < 60:
        return
    if len(samples) >= 2 and item["monitor"] and d["alerts"][2]:
        (a, x), (b, y) = samples[-2:]
        if b > a and n-y >= 5 and (n-y)/(now-b) > 2*max(0, (y-x)/(b-a)):
            notify(d, "Aceleração de estrelas no GitHub • " + item["title"])
    samples.append([now, n])
    item["stars"] = n
    item["samples"] = samples[-90:]


def collect(uid, pid, body):
    source, days = body.get("source"), body.get("days")
    country = str(body.get("country", "")).upper()
    query = str(body.get("query", "")).strip()
    category = str(body.get("category", ""))[:80]
    if source not in ("apple", "github") or days not in (1, 3, 7, 15, 30, 90):
        raise ValueError("Fonte ou período inválido.")
    if not 2 <= len(query) <= 80 or not re.fullmatch(r"[\w .+#-]+", query):
        raise ValueError("Use de 2 a 80 caracteres em uma consulta pública, sem URLs ou credenciais.")
    if (source == "apple" and not re.fullmatch("[A-Z]{2}", country)) or (source == "github" and country):
        raise ValueError("Escolha um mercado para App Store ou pesquisa global para GitHub.")
    spec = dict(source=source, days=days, query=query, country=country, category=category)
    key = hashlib.sha256(json.dumps(spec, sort_keys=True).encode()).hexdigest()
    day = datetime.now(TZ).date().isoformat()
    with db.tx():
        d = read(uid, pid)
        if d["day"] != day:
            d.update(day=day, used=0, cache={})
        if time.time()-d["cache"].get(key, 0) < 1800:
            return public(d)
        if d["used"] >= LIMIT:
            d["sources"][source] = "Limite atingido"
            write(uid, pid, d)
            return public(d)
        d["used"] += 1
        d["cache"][key] = time.time()
        write(uid, pid, d)
    # Nunca manter uma transação aberta durante a consulta externa.
    try:
        results = radar_sources.search(source, query, country, days)
        status = "Conectado"
    except Exception as error:
        status = "Limite atingido" if "limite" in str(error).lower() else "Indisponível"
        results = []
    with db.tx():
        d = read(uid, pid)
        d["sources"][source] = status
        if status != "Conectado":
            d["cache"].pop(key, None)
            notify(d, source + " • " + status)
        else:
            d["queries"] = [spec] + [v for v in d["queries"] if v != spec][:11]
        seen = {i["id"]: i for i in d["items"]}
        new = 0
        for hit in results[:40]:
            ident = hashlib.sha256((source+country+hit["url"]).encode()).hexdigest()[:24]
            if ident in seen:
                seen[ident]["last"] = time.time()
                observe(seen[ident], hit, d)
                continue
            item = dict(hit, id=ident, category=category, found=time.time(), saved=False,
                        monitor=False, evidence="", metrics=[], spec=spec)
            score(d, item)
            observe(item, hit, d)
            seen[ident] = item
            d["items"].insert(0, item)
            new += 1
        if new and ((country and country != "BR" and d["alerts"][1]) or
                    (source == "apple" and d["alerts"][5])):
            notify(d, f"{new} novos resultados • {query} • {country} (sem confirmação de crescimento)")
        d["items"] = [i for n, i in enumerate(d["items"]) if n < 300 or i["saved"] or i["monitor"]]
        write(uid, pid, d)
        return public(d)


def run(uid, pid, now):
    if now.hour not in HOURS:
        return
    slot = HOURS.index(now.hour)
    day = now.date().isoformat()
    with db.tx():
        d = read(uid, pid)
        if not d["schedule"][slot] or d["runs"].get(str(slot)) == day:
            return
        d["runs"][str(slot)] = day
        write(uid, pid, d)
    if slot == 5:
        with db.tx():
            d = read(uid, pid)
            scored = sorted((i for i in d["items"] if i["score"] is not None and
                             datetime.fromtimestamp(i["found"], TZ).date() == now.date()),
                            key=lambda i: -i["score"])
            for label, test in [("Brasil", lambda i: i["country"] == "BR"),
                                ("Gringa", lambda i: i["country"] and i["country"] != "BR"),
                                ("Desenvolvimento", lambda i: i["platform"].lower().startswith("github"))]:
                top = [f'{i["title"]} ({i["score"]})' for i in scored if test(i)][:10]
                notify(d, day+" • Top 10 "+label+" • "+(", ".join(top) or "Dados indisponíveis"))
            notify(d, day+" • Conteúdo viral e produtos em ascensão • Dados indisponíveis")
            write(uid, pid, d)
        return
    categories = ("Internacional", "Brasil", "Produtos", "Aplicativos", "Criativos")
    # Repetir apenas pesquisas explicitamente feitas pelo usuário.
    specs = [i["spec"] for i in d["items"] if i["monitor"]] + d["queries"]
    done = []
    for spec in specs:
        if spec in done:
            continue
        if slot < 2 and (spec["country"] == "BR") != (slot == 1):
            continue
        if slot >= 2 and not re.search(("produto|oferta", "saas|aplicativo|automa", "criativo|viral")[slot-2], spec["category"], re.I):
            continue
        collect(uid, pid, spec)
        done.append(spec)
        if len(done) == 4:
            break
    with db.tx():
        d = read(uid, pid)
        notify(d, f"{day} • {categories[slot]} • {len(done)} consultas selecionadas")
        write(uid, pid, d)


def worker():
    while True:
        try:
            for r in db.todos("SELECT uid,pid FROM radar"):
                p = limites.projeto_do_usuario(r["uid"], r["pid"])
                if p and p["modificar"]:
                    run(r["uid"], r["pid"], datetime.now(TZ))
        except Exception:
            logging.error("Falha na rotina de inteligência. Verifique a configuração local.")
        time.sleep(60)
