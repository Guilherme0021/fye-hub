"""IVC DIGITAL AI Studio: produções de vídeo e imagem. A geração acontece nas plataformas do próprio usuário, pelo navegador;
aqui ficam roteiro, cenas, importação conferida e montagem local. Nenhuma API paga é chamada por este módulo."""
import json, mimetypes, pathlib, re, secrets, shutil, subprocess, threading, time, wave, zipfile
from datetime import datetime
from typing import Literal, Optional
from urllib.parse import quote
from zoneinfo import ZoneInfo
from fastapi import Depends, HTTPException, UploadFile
from fastapi.responses import FileResponse, StreamingResponse
from pydantic import BaseModel, Field
import db, media_render, orquestrador, seg, storyboard, triagem
from seg import usuario

PRONTO = "Preparação concluída — Pronto para gerar"
RECURSOS, PLANEJANDO, RENDER, CONCLUIDO, FALHOU = "Aguardando recursos", "Planejando", "Renderizando", "Concluído", "Falhou"
ATIVO = (PLANEJANDO, RENDER)
BASE = pathlib.Path(db.DADOS) / "productions"
PASTA = {"video": "videos", "image": "imagens", "end": "imagens", "voice": "vozes", "sound": "efeitos", "ref": "personagens"}
MAXIMO = {"video": 200, "image": 20, "end": 20, "voice": 40, "sound": 40, "ref": 20}   # MB por arquivo
PARTE = 8 * 2**20                                                         # envio em pedaços: passa pelo limite do nginx sem mudar nada nele
COTA, RESERVA = 3 * 2**30, 3 * 2**30                                       # produções de um usuário; espaço livre que nunca é consumido
EQUIPE = ["Roteirista\nEscreva roteiro, falas curtas e a divisão em cenas.", "Diretor de fotografia\nDefina personagens, cenários, câmera e os prompts em inglês de cada cena.",
          "Supervisor\nConfira continuidade, durações e o storyboard.json."]


PULSO = BASE / ".fila"


def fila_viva():
    try: return time.time() - PULSO.stat().st_mtime < 60
    except OSError: return False


def raiz(pid): return BASE / pid / "capitulo-01"
def ferramentas(): return {f: bool(shutil.which(f)) for f in ("ffmpeg", "ffprobe")}
def nota(p, texto): p["history"] = ([datetime.now(ZoneInfo("America/Sao_Paulo")).strftime("%d/%m %H:%M") + " · " + texto] + p.get("history", []))[:60]


def linha(u, pid):
    r = db.um("SELECT * FROM studio WHERE id=? AND user_id=?", pid, u["id"]) if re.fullmatch(r"[0-9a-f]{16}", pid) else None
    if not r: raise HTTPException(404, "Produção não encontrada.")
    return r


def grava(r, p, status=None, **cols):
    """Grava dentro de db.tx(); toda mudança do usuário troca a versão, para uma aba antiga não sobrescrever a nova."""
    cols = {"status": status or r["status"], "dados": json.dumps(p, ensure_ascii=False), "versao": r["versao"] + 1, "em": time.time(), **cols}
    db.exe("UPDATE studio SET " + ",".join(k + "=?" for k in cols) + " WHERE id=?", *cols.values(), r["id"]); r.update(cols)


def estado(p):
    falta = [i for i, c in enumerate(p["scenes"], 1) if not c["visual"].strip()]
    return RECURSOS if falta else PRONTO


def materializa(r, p):
    """Pasta da produção com os documentos de cada etapa; a mídia entra nela pela importação."""
    d = raiz(r["id"])
    docs = {"briefing/briefing.md": p["command"], "personagens/personagens.json": p["characters"], "cenarios/cenarios.json": list(dict.fromkeys(c["setting"] for c in p["scenes"] if c["setting"])),
            "roteiro/roteiro.md": f"# {p['title']}\n\n" + "\n\n".join(f"## Cena {i} — {c['title'] or 'sem título'} ({c['duration']} s)\n{c['visual']}\n\n{c['dialogue']}".strip() for i, c in enumerate(p["scenes"], 1)),
            "timeline/storyboard.json": {k: p[k] for k in ("title", "characters", "scenes")},
            "manifest.json": {"id": r["id"], "status": r["status"], "versao": r["versao"], "duracao": sum(c["duration"] for c in p["scenes"]), "formato": "1080x1920, 9:16, 30 fps, MP4 H.264, AAC", "teste_tecnico": p["technical"], "final": p.get("final")}}
    for nome, c in docs.items():
        f = d / nome; f.parent.mkdir(parents=True, exist_ok=True); t = f.with_name(f.name + ".tmp")
        t.write_text(c if isinstance(c, str) else json.dumps(c, ensure_ascii=False, indent=2), encoding="utf-8"); t.replace(f)


def url(pid, m): return f"/fyehub/api/studio/{pid}/files/{quote(m['file'])}?v={int(m['at'])}" if m else None


def publico(r, eventos=True):
    p = json.loads(r["dados"]); pid = r["id"]
    p.update(id=pid, status=r["status"], version=r["versao"], paused=bool(r["pausado"]), duration=sum(c["duration"] for c in p["scenes"]), final=url(pid, p.get("final")), spent=round(sum(c.get("cost") or 0 for c in p["scenes"]), 2))
    for c in p["scenes"]:
        m = c.pop("media", {}); c.update({k: url(pid, m.get(k)) for k in ("video", "image", "end", "voice", "sound", "frame")}, info={k: v for k, v in (m.get("video") or {}).items() if k in ("seconds", "audio")})
    for c in p["characters"]: c["image"] = url(pid, c.pop("ref", None))
    if eventos and r["tarefa"]:
        p["agents"] = [json.loads(e["texto"]) for e in db.todos("SELECT texto FROM eventos WHERE tarefa_id=? AND tipo='agency' ORDER BY id", r["tarefa"])][-60:]
    return p


def acompanha(r):
    """Planejamento feito pelos agentes: só vira storyboard quando a tarefa termina com o arquivo validado."""
    if r["status"] != PLANEJANDO: return r
    t = db.um("SELECT * FROM tarefas WHERE id=?", r["tarefa"])
    if t and t["status"] not in orquestrador.ENCERRADAS: return r
    erro, novo = None, None
    if not t: erro = "A tarefa de planejamento não existe mais."
    elif t["status"] == "concluida" and t["final"]:
        f = pathlib.Path(db.DADOS) / "ws" / t["projeto_id"] / "previa" / t["final"] / "storyboard.json"
        try: novo = storyboard.confere(f.read_bytes(), storyboard.total_pedido(t["comando"]))
        except (OSError, ValueError) as e: erro = f"Storyboard não aproveitado: {e}" if isinstance(e, ValueError) else "O storyboard.json não foi encontrado na entrega."
    else: erro = t["erro"] or ("Planejamento cancelado." if t["status"] == "cancelada" else "O planejamento não foi concluído.")
    with db.tx():
        r = db.um("SELECT * FROM studio WHERE id=?", r["id"])
        if not r or r["status"] != PLANEJANDO: return r
        p = json.loads(r["dados"]); p["error"] = erro
        if novo:
            refs = {c["name"]: c.get("ref") for c in p["characters"]}
            p.update(title=novo["title"] or p["title"], characters=[{**c, **({"ref": refs[c["name"]]} if refs.get(c["name"]) else {})} for c in novo["characters"]], scenes=[nova(c) for c in novo["scenes"]])
            p["plan"] = seg.censura(t["resumo"] or "")[:8000]; nota(p, f"Agentes entregaram o storyboard com {len(p['scenes'])} cenas")
        else: nota(p, erro)
        grava(r, p, estado(p) if novo or t and t["status"] == "cancelada" else FALHOU)
    if novo: materializa(r, p)
    return r


def nova(c): return {**c, "status": "Pendente", "approved": False, "platform": "", "attempts": 0, "cost": 0, "media": {}}


# ---------------------------------------------------------------- mídia recebida
UM = threading.Lock()   # uma leitura por vez: o FFmpeg divide a memória com a API


def roda(args, tempo=90):
    try:
        with UM: r = subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-max_alloc", "134217728", "-y", "-threads", "2", "-filter_threads", "1", *map(str, args)], stdin=subprocess.DEVNULL, capture_output=True, timeout=tempo)
    except FileNotFoundError: raise HTTPException(503, "FFmpeg não está instalado no servidor.")
    except subprocess.TimeoutExpired: raise HTTPException(422, "O arquivo demorou demais para ser lido.")
    if r.returncode: raise HTTPException(422, "Arquivo corrompido ou em formato não aceito.")


def confere_video(f):
    if f.open("rb").read(12)[4:8] != b"ftyp": raise HTTPException(422, "Envie um vídeo MP4.")
    try: v, a, segundos, _ = media_render._probe(f, lambda: False, voice=True)
    except ValueError as e: raise HTTPException(422, str(e)) from e
    if max(v["width"], v["height"]) > 1920: raise HTTPException(422, "Baixe o vídeo em até 1080p; a montagem final é 1080x1920.")
    return {"seconds": round(min(segundos, float(v["duration"])), 2), "audio": bool(a), "size": f"{v['width']}x{v['height']}"}


def confere_imagem(f):
    ini = f.open("rb").read(12)
    ext, dem = (".png", "png_pipe") if ini.startswith(b"\x89PNG\r\n\x1a\n") else (".jpg", "jpeg_pipe") if ini.startswith(b"\xff\xd8\xff") else (None, None)
    if not ext: raise HTTPException(422, "Envie uma imagem PNG ou JPEG.")
    roda(["-protocol_whitelist", "file", "-f", dem, "-i", f, "-frames:v", "1", "-f", "null", "-"], 20)
    return ext


def converte_audio(f, dest):
    """MP3, M4A ou WAV das plataformas viram o WAV PCM que a montagem usa."""
    ini = f.open("rb").read(12)
    dem = "wav" if ini[:4] == b"RIFF" and ini[8:] == b"WAVE" else "mov" if ini[4:8] == b"ftyp" else "mp3" if ini[:3] == b"ID3" or (ini[:1] == b"\xff" and ini[1] & 0xE0 == 0xE0) else None
    if not dem: raise HTTPException(422, "Envie o áudio em WAV, MP3 ou M4A.")
    roda(["-protocol_whitelist", "file", "-f", dem, "-i", f, "-map", "0:a:0", "-vn", "-t", "290", "-ar", "48000", "-ac", "2", "-c:a", "pcm_s16le", "-f", "wav", dest])
    with wave.open(str(dest)) as w: return round(w.getnframes() / w.getframerate(), 2)


def ocupado(uid):
    total = 0
    for x in db.todos("SELECT id FROM studio WHERE user_id=?", uid):
        total += sum(f.stat().st_size for f in (BASE / x["id"]).rglob("*") if f.is_file())
    return total


def recebe(u, r, chave, parte, total, arquivo, limite):
    """Junta os pedaços em ordem. Devolve o arquivo completo ou None se ainda faltar."""
    if not re.fullmatch(r"[0-9a-f]{16}", chave) or not 0 <= parte < total <= 60: raise HTTPException(422, "Envio inválido.")
    d = BASE / r["id"] / "envios"; d.mkdir(parents=True, exist_ok=True); f = d / chave; c = arquivo.file.read(PARTE + 1)
    if not c or len(c) > PARTE: raise HTTPException(413, "Pedaço de arquivo inválido.")
    if parte == 0:
        for x in d.iterdir():
            if x.stat().st_mtime < time.time() - 3600: x.unlink(missing_ok=True)
        if shutil.disk_usage(BASE).free < RESERVA + limite: raise HTTPException(507, "O servidor está com pouco espaço em disco. Exclua produções antigas.")
        if ocupado(u["id"]) + limite > COTA: raise HTTPException(507, "Suas produções já ocupam o limite de 3 GB. Exclua uma produção antiga.")
        f.write_bytes(c)
    else:
        if not f.exists() or f.stat().st_size != parte * PARTE: raise HTTPException(409, "O envio foi interrompido. Importe o arquivo de novo.")
        with f.open("ab") as s: s.write(c)
    if f.stat().st_size > limite: f.unlink(); raise HTTPException(413, f"Arquivo maior que {limite // 2**20} MB.")
    return f if parte == total - 1 else None


# ---------------------------------------------------------------- rotas
class Nova(BaseModel):
    command: str = Field("", max_length=20000)
    team: list[str] = Field([], max_length=10)
    mode: str = Field("executar", max_length=20)
    motor: str = Field("", max_length=40)
    attachments: list[str] = Field([], max_length=10)
    duration: int = Field(30, ge=1, le=storyboard.TOTAL)
    clip: int = Field(6, ge=1, le=120)
    source: Optional[str] = Field(None, max_length=32)
    technical: bool = False
    budget: float = Field(0, ge=0, le=1_000_000)
    kind: Literal["video", "image"] = "video"
    count: int = Field(1, ge=1, le=20)
    style: str = Field("", max_length=20)


class Acao(BaseModel):
    action: Literal["save", "render", "cancel", "pause", "resume", "approve", "reopen", "plan", "delete", "sent"]
    version: int
    index: int = Field(1, ge=1, le=60)
    title: Optional[str] = Field(None, max_length=120)
    scenes: Optional[list[dict]] = Field(None, max_length=60)
    characters: Optional[list[dict]] = Field(None, max_length=20)
    budget: Optional[float] = Field(None, ge=0, le=1_000_000)
    subtitles: Optional[bool] = None
    style: Optional[str] = Field(None, max_length=20)
    platform: str = Field("", max_length=60)
    motor: str = Field("", max_length=40)
    team: list[str] = Field([], max_length=10)
    attachments: list[str] = Field([], max_length=10)


def liga(pub, cria_tarefa, NovaTarefa, exige):
    def dono(u=Depends(usuario)):
        exige(u, "modificar"); return u

    def planos(u):
        r = db.todos("""SELECT t.id,t.comando,t.resumo FROM tarefas t WHERE t.user_id=? AND t.papeis LIKE 'fye:agency:v1:%' AND t.status='concluida' AND t.comando NOT LIKE '[AI STUDIO]%'
                        AND EXISTS(SELECT 1 FROM agency_steps s WHERE s.tid=t.id) ORDER BY t.criado DESC LIMIT 40""", u["id"])
        return [{"id": t["id"], "title": (storyboard.titulo([t["resumo"] or ""]) or t["comando"])[:90]} for t in r]

    @pub.get("/api/studio")
    def lista(u=Depends(dono)):
        rs = [acompanha(r) for r in db.todos("SELECT * FROM studio WHERE user_id=? ORDER BY em DESC LIMIT 100", u["id"])]
        return {"items": [{k: v for k, v in publico(r, False).items() if k in ("id", "title", "status", "duration", "technical", "kind")} for r in rs if r], "plans": planos(u), "styles": [{k: v for k, v in e.items() if k != "guide"} for e in storyboard.ESTILOS], "tools": {**ferramentas(), "burn": media_render.burns()}}

    @pub.post("/api/studio")
    def cria(d: Nova, u=Depends(dono)):
        if db.um("SELECT COUNT(*) n FROM studio WHERE user_id=?", u["id"])["n"] >= 40: raise HTTPException(409, "Limite de 40 produções. Exclua uma antiga.")
        for t in d.team:
            if len(t) > 6000: raise HTTPException(422, "Instruções de agente longas demais.")
        if d.style and not storyboard.estilo(d.style): raise HTTPException(422, "Categoria desconhecida.")
        base = {"title": "", "characters": [], "scenes": []}; plano = ""; aviso = "Produção criada"
        if d.technical:
            if d.duration > 30: raise HTTPException(422, "O teste técnico vai até 30 segundos.")
            base = {"title": "Teste técnico da montagem", "characters": [], "scenes": [{**c, "title": f"Barras de teste {i}", "visual": "Barras de teste geradas pelo FFmpeg, sem IA.", "dialogue": f"Legenda de teste número {i}."} for i, c in enumerate(storyboard.vazio(d.duration, d.clip), 1)]}
        elif d.source:
            t = db.um("SELECT * FROM tarefas WHERE id=? AND user_id=? AND papeis LIKE 'fye:agency:v1:%'", d.source, u["id"])
            if not t: raise HTTPException(404, "Missão não encontrada.")
            textos = [x["result"] for x in db.todos("SELECT result FROM agency_steps WHERE tid=? ORDER BY idx", t["id"])] or [t["resumo"] or ""]
            plano = "\n\n---\n\n".join(textos)[:60000]; d.command = "\n".join(filter(None, (t["comando"], d.command)))
            achado = storyboard.de_planejamento(textos, d.clip, d.duration); base = achado or {"title": storyboard.titulo(textos), "characters": [], "scenes": storyboard.vazio(d.duration, d.clip)}
            aviso = f"Planejamento reaproveitado em {len(base['scenes'])} cenas" if achado else "O planejamento não tem cenas com tempo marcado; use os agentes ou escreva as cenas"
        elif d.kind == "image":
            if len(d.command.strip()) < 2: raise HTTPException(422, "Descreva a imagem.")
            base["scenes"] = [{**c, "title": f"Imagem {i}", "visual": seg.censura(d.command)[:1000]} for i, c in enumerate(storyboard.vazio(d.count, 1), 1)]
        else:
            if len(d.command.strip()) < 2: raise HTTPException(422, "Descreva a produção.")
            base["scenes"] = storyboard.vazio(d.duration, d.clip); aviso = "Storyboard em branco: planeje com os agentes ou escreva as cenas"
        if len(base["scenes"]) > storyboard.CENAS: raise HTTPException(422, "São mais de 60 cenas. Aumente os segundos por clipe.")
        cmd = seg.censura(d.command)
        p = {"title": base["title"] or " ".join(cmd.split())[:80] or "Sem título", "command": cmd, "technical": d.technical, "kind": "video" if d.technical else d.kind, "budget": d.budget, "team": d.team, "clip": d.clip, "subtitles": True, "style": "" if d.technical or d.kind == "image" else d.style,
             "characters": base["characters"], "scenes": [nova(c) for c in base["scenes"]], "plan": plano, "history": [], "error": None, "progress": 0, "final": None}
        if d.technical:
            for c in p["scenes"]: c.update(approved=True, status="Material de teste")
        nota(p, aviso); r = {"id": secrets.token_hex(8), "user_id": u["id"], "status": estado(p), "versao": 1, "tarefa": None, "pausado": 0, "cancelar": 0}
        db.exe("INSERT INTO studio(id,user_id,status,dados,criado,em) VALUES(?,?,?,?,?,?)", r["id"], u["id"], r["status"], json.dumps(p, ensure_ascii=False), time.time(), time.time())
        r["dados"] = json.dumps(p); materializa(r, p); db.auditar(u["usuario"], "criou_producao", r["id"], tipo=p["kind"], teste=d.technical)
        return publico(r)

    @pub.get("/api/studio/{pid}")
    def le(pid: str, u=Depends(dono)): return publico(acompanha(linha(u, pid)))

    def planeja(u, r, p, d):
        """Agentes escrevem o storyboard.json em um workspace isolado, com a assinatura já conectada."""
        if p["technical"] or p["kind"] != "video": raise HTTPException(422, "Só produções de vídeo passam pelo planejamento dos agentes.")
        if any(c["approved"] or c["media"] for c in p["scenes"]): raise HTTPException(409, "Há cenas com mídia. Um novo planejamento trocaria as cenas; crie outra produção.")
        total = sum(c["duration"] for c in p["scenes"])
        t = cria_tarefa(NovaTarefa(projeto_id="self", principal=d.motor, comando=storyboard.pedido(p["title"], p["command"], total, p["clip"], p["plan"], p.get("style", "")), agency=d.team or p["team"] or EQUIPE, agency_mode="autonomo", anexos=d.attachments), u)
        return t["id"]

    @pub.post("/api/studio/{pid}")
    def age(pid: str, d: Acao, u=Depends(dono)):
        r = acompanha(linha(u, pid)); p = json.loads(r["dados"]); a = d.action
        if a not in ("cancel", "pause") and d.version != r["versao"]: raise HTTPException(409, "A produção mudou em outra aba. Recarregue antes de continuar.")
        if r["status"] in ATIVO and a not in ("cancel", "pause", "resume"): raise HTTPException(409, "Aguarde o trabalho em andamento ou cancele.")
        if a == "plan":
            tid = planeja(u, r, p, d)
            with db.tx():
                r = linha(u, pid); p = json.loads(r["dados"]); p["error"] = None; nota(p, "Agentes começaram o planejamento"); grava(r, p, PLANEJANDO, tarefa=tid)
            return publico(r)
        if a == "delete":
            db.exe("DELETE FROM studio WHERE id=? AND user_id=?", pid, u["id"]); shutil.rmtree(BASE / pid, ignore_errors=True); db.auditar(u["usuario"], "excluiu_producao", pid)
            return {"ok": True}
        with db.tx():
            r = linha(u, pid); p = json.loads(r["dados"])
            if a not in ("cancel", "pause") and d.version != r["versao"]: raise HTTPException(409, "A produção mudou em outra aba. Recarregue antes de continuar.")
            c = p["scenes"][d.index - 1] if d.index <= len(p["scenes"]) else None
            if a in ("approve", "reopen", "sent") and not c: raise HTTPException(404, "Cena não encontrada.")
            if a == "save": salva(p, d); grava(r, p, estado(p) if r["status"] != CONCLUIDO else CONCLUIDO)
            elif a == "sent":   # só registra que o prompt foi levado; não prova que algo foi gerado
                c["platform"] = seg.censura(d.platform); c["sent"] = c.get("sent", 0) + 1; c["status"] = "Prompt enviado" if not c["media"].get(p["kind"]) else c["status"]; grava(r, p)
            elif a == "approve":
                m = c["media"].get(p["kind"])
                if not m or not (raiz(pid) / m["file"]).is_file(): raise HTTPException(409, "Importe " + ("a imagem" if p["kind"] == "image" else "o vídeo") + " desta cena antes de aprovar.")
                if p["kind"] == "video":
                    if m["seconds"] - c.get("trim", 0) < c["duration"] - .3: raise HTTPException(409, f"O vídeo tem {m['seconds'] - c.get('trim', 0):.1f} s úteis e a cena pede {c['duration']} s. Diminua a duração da cena ou gere um clipe maior.".replace(".", ",", 1))
                    if not m["audio"] and not c["media"].get("voice") and not c["mute"]: raise HTTPException(409, "O vídeo não tem som. Importe a narração ou marque “Cena sem som”.")
                c.update(approved=True, status="Aprovada"); nota(p, f"Cena {d.index} aprovada"); grava(r, p)
            elif a == "reopen":
                c.update(approved=False, status="Regenerar"); p["final"] = None; p["error"] = None; nota(p, f"Cena {d.index} reaberta para refazer"); grava(r, p, estado(p))
            elif a == "render":
                if not all(c["approved"] for c in p["scenes"]): raise HTTPException(409, "Aprove todas as cenas antes de montar.")
                if p["kind"] == "image":
                    if any(not (raiz(pid) / c["media"]["image"]["file"]).is_file() for c in p["scenes"]): raise HTTPException(409, "Uma imagem não está mais no servidor.")
                    p["final"] = p["scenes"][0]["media"]["image"]; nota(p, "Imagens conferidas e entregues"); grava(r, p, CONCLUIDO)
                else:
                    if not all(ferramentas().values()): raise HTTPException(503, "FFmpeg e FFprobe precisam estar instalados no servidor.")
                    if not fila_viva(): raise HTTPException(503, "A fila de montagem está parada no servidor (serviço fyehub-studio).")
                    if shutil.disk_usage(BASE).free < RESERVA: raise HTTPException(507, "O servidor está com pouco espaço em disco. Exclua produções antigas.")
                    p.update(error=None, progress=0, final=None); nota(p, "Montagem pedida"); grava(r, p, RENDER, pausado=0, cancelar=0)
            elif a in ("pause", "resume"):
                if r["status"] != RENDER: raise HTTPException(409, "Nada para pausar.")
                grava(r, p, pausado=int(a == "pause"))
            elif a == "cancel":
                if r["status"] == PLANEJANDO:
                    db.exe("UPDATE tarefas SET cancelar=1 WHERE id=? AND user_id=? AND fim IS NULL", r["tarefa"], u["id"]); nota(p, "Planejamento cancelado")
                elif r["status"] == RENDER: nota(p, "Montagem cancelada; os clipes já prontos foram guardados")
                else: raise HTTPException(409, "Nada em andamento.")
                grava(r, p, estado(p), pausado=0, cancelar=1)
        materializa(r, p)
        return publico(r)

    def salva(p, d):
        if d.title is not None and d.title.strip(): p["title"] = storyboard.texto(d.title, 120)
        if d.budget is not None: p["budget"] = d.budget
        if d.subtitles is not None: p["subtitles"] = d.subtitles
        if d.style is not None:
            if d.style and not storyboard.estilo(d.style): raise HTTPException(422, "Categoria desconhecida.")
            p["style"] = d.style
        if d.characters is not None:
            refs = [c.get("ref") for c in p["characters"]]
            p["characters"] = [{**c, **({"ref": refs[i]} if i < len(refs) and refs[i] else {})} for i, c in enumerate(storyboard.personagens(d.characters))]
        if d.scenes is not None:
            if len(d.scenes) != len(p["scenes"]): raise HTTPException(409, "A quantidade de cenas mudou. Recarregue.")
            for i, (velha, veio) in enumerate(zip(p["scenes"], d.scenes), 1):
                if velha["approved"]: continue   # cena aprovada só muda depois de reaberta
                try:
                    for n in ("original_volume", "voice_volume", "effects_volume"): velha.pop(n, None)
                    velha.update(storyboard.cena(veio))
                except ValueError as e: raise HTTPException(422, f"Cena {i}: {e}") from e
                try: velha["cost"] = min(max(float(veio.get("cost") or 0), 0), 1_000_000)
                except (TypeError, ValueError): raise HTTPException(422, f"Cena {i}: custo inválido.") from None
            if sum(c["duration"] for c in p["scenes"]) > storyboard.TOTAL: raise HTTPException(422, "A produção passa de 5 minutos.")

    @pub.post("/api/studio/{pid}/import/{index}/{kind}")
    def importa(pid: str, index: int, kind: Literal["video", "image", "end", "voice", "sound", "ref"], arquivo: UploadFile, key: str, part: int = 0, parts: int = 1, u=Depends(dono)):
        exige(u, "enviar_arquivos"); r = linha(u, pid); p = json.loads(r["dados"]); alvo = p["characters"] if kind == "ref" else p["scenes"]
        def livre(r, p):
            alvo = p["characters"] if kind == "ref" else p["scenes"]
            if r["status"] in ATIVO: raise HTTPException(409, "Aguarde o trabalho em andamento.")
            if not 1 <= index <= len(alvo): raise HTTPException(404, "Cena não encontrada.")
            if p["technical"]: raise HTTPException(409, "O teste técnico usa só material de teste.")
            if kind != "ref" and alvo[index - 1]["approved"]: raise HTTPException(409, "Cena aprovada. Use “Refazer cena” para trocar o arquivo.")
            return alvo[index - 1]
        livre(r, p); f = recebe(u, r, key, part, parts, arquivo, MAXIMO[kind] * 2**20)
        if not f: return {"part": part + 1, "parts": parts}
        pasta = raiz(pid) / PASTA[kind]; pasta.mkdir(parents=True, exist_ok=True); nome = f"{'personagem' if kind == 'ref' else 'imagem_final' if kind == 'end' else 'cena'}_{index:03}"; extra = {}; pronto = f; quadro = None
        try:
            if kind == "video":
                ext = ".mp4"; extra = confere_video(f); quadro = f.with_name(key + ".png")   # último quadro: referência de continuidade para a cena seguinte
                roda(["-protocol_whitelist", "file", "-f", "mov", "-enable_drefs", "0", "-sseof", "-0.4", "-i", f, "-map", "0:v:0", "-vf", "scale=720:-2", "-update", "1", "-f", "image2", quadro])
            elif kind in ("image", "end", "ref"): ext = confere_imagem(f)
            else: ext = ".wav"; pronto = f.with_name(key + ".wav"); extra = {"seconds": converte_audio(f, pronto)}
            with db.tx():
                r = linha(u, pid); p = json.loads(r["dados"]); c = livre(r, p); agora = time.time()
                for velho in pasta.glob(nome + ".*"): velho.unlink()
                pronto.replace(pasta / (nome + ext)); m = {"file": f"{PASTA[kind]}/{nome}{ext}", "at": agora, **extra}
                if kind == "ref": c["ref"] = m
                else:
                    c["media"][kind] = m
                    if quadro and quadro.exists():
                        (raiz(pid) / "imagens").mkdir(exist_ok=True); quadro.replace(raiz(pid) / "imagens" / f"quadro_final_{index:03}.png"); c["media"]["frame"] = {"file": f"imagens/quadro_final_{index:03}.png", "at": agora}
                    if kind == p["kind"]: c["attempts"] = c.get("attempts", 0) + 1; c["status"] = "Conferir"
                nota(p, f"{'Referência' if kind == 'ref' else 'Cena'} {index}: arquivo importado e conferido"); grava(r, p)
        finally:
            for x in (f, pronto, quadro):
                if x and x.parent == f.parent: x.unlink(missing_ok=True)
        materializa(r, p)
        return publico(r)

    PERMITIDO = re.compile(r"(videos|imagens|vozes|efeitos|personagens|final)/[\w.-]+\.(mp4|png|jpg|wav|srt|ass)")

    @pub.get("/api/studio/{pid}/files/{nome:path}")
    def arquivo(pid: str, nome: str, u=Depends(dono)):
        linha(u, pid); f = raiz(pid) / nome
        if not PERMITIDO.fullmatch(nome) or f.is_symlink() or not f.is_file(): raise HTTPException(404, "Arquivo não encontrado.")
        return FileResponse(f, media_type=mimetypes.guess_type(nome)[0] or "application/octet-stream", headers={"Content-Security-Policy": "sandbox; default-src 'none'", "Content-Disposition": f'inline; filename="{f.name}"'})

    @pub.get("/api/studio/{pid}/package")
    def pacote(pid: str, u=Depends(dono)):
        r = linha(u, pid); p = json.loads(r["dados"]); d = raiz(pid)
        fs = [f for f in sorted(d.rglob("*")) if f.is_file() and not f.is_symlink() and not f.name.endswith(".tmp") and not any(x.startswith(".") or x.startswith("tmp") for x in f.relative_to(d).parts)]
        class Saida:   # o ZIP sai enquanto é montado: nada de cópia extra no disco da VPS
            def __init__(s): s.b = bytearray(); s.n = 0
            def write(s, x): s.b += x; s.n += len(x); return len(x)
            def tell(s): return s.n
            def flush(s): pass
            def pega(s): x = bytes(s.b); s.b.clear(); return x
        def corre():
            o = Saida()
            with zipfile.ZipFile(o, "w", zipfile.ZIP_STORED, allowZip64=True) as z:
                for f in fs:
                    try: fonte = f.open("rb")
                    except OSError: continue
                    with fonte, z.open(zipfile.ZipInfo(str(f.relative_to(d)), time.localtime(f.stat().st_mtime)[:6]), "w", force_zip64=True) as s:
                        while b := fonte.read(2**20): s.write(b); yield o.pega()
            yield o.pega()
        nome = re.sub(r"[^\w-]+", "-", triagem.limpo(p["title"])).strip("-")[:60] or "producao"
        return StreamingResponse(corre(), media_type="application/zip", headers={"Content-Disposition": f'attachment; filename="{nome}.zip"'})
