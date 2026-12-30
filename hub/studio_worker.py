"""Fila de montagem do AI Studio: um vídeo por vez, em serviço separado, para o FFmpeg nunca derrubar a API nem os agentes."""
import json, os, shutil, signal, threading, time, traceback
import db, media_render, studio

parar = threading.Event()


def situacao(pid): return db.um("SELECT status,pausado,cancelar FROM studio WHERE id=?", pid)


def segue(pid):
    x = situacao(pid)
    return bool(x) and x["status"] == studio.RENDER and not x["pausado"] and not x["cancelar"]


def monta(r):
    pid, p, ultimo = r["id"], json.loads(r["dados"]), [0.0, True]
    def interrompe():   # consulta o banco no máximo duas vezes por segundo
        if time.monotonic() - ultimo[0] > .5: ultimo[:] = [time.monotonic(), segue(pid)]
        return parar.is_set() or not ultimo[1]
    def anda(i, estado):
        if estado == "rendering": return
        with db.tx():
            x = db.um("SELECT * FROM studio WHERE id=?", pid)
            if x and x["status"] == studio.RENDER:
                q = json.loads(x["dados"]); q["progress"] = i; db.exe("UPDATE studio SET dados=? WHERE id=?", json.dumps(q, ensure_ascii=False), pid)
    d = studio.raiz(pid); d.mkdir(parents=True, exist_ok=True); erro = None
    for sobra in d.glob("tmp*"): shutil.rmtree(sobra, ignore_errors=True)   # de uma montagem interrompida pelo desligamento
    if not p["technical"]:
        for i in range(len(p["scenes"]) + 1, 61):
            for pasta in ("videos", "vozes", "efeitos"):
                for f in (d / pasta).glob(f"cena_{i:03}.*"): f.unlink()
    try:
        final = media_render.render(d, p["scenes"], technical=p["technical"], subtitles=p.get("subtitles", True), progress=anda, cancelled=interrompe)
        media_render.verify(final, sum(c["duration"] for c in p["scenes"]))
    except InterruptedError: return   # pausada, cancelada ou serviço parando: os clipes prontos ficam guardados
    except BlockingIOError: return
    except ValueError as e: erro = str(e)
    except Exception: traceback.print_exc(); erro = "Falha interna na montagem; o administrador pode consultar os registros."
    with db.tx():
        x = db.um("SELECT * FROM studio WHERE id=?", pid)
        if not x or x["status"] != studio.RENDER: return
        q = json.loads(x["dados"]); q["error"] = erro
        if erro: studio.nota(q, "Montagem falhou: " + erro)
        else:
            q["final"] = {"file": "final/final.mp4", "at": time.time()}; q["burned"] = bool(q.get("subtitles", True) and media_render.burns())
            studio.nota(q, "Vídeo final conferido: 1080x1920, 30 fps, H.264, AAC" + ("" if q["burned"] or not q.get("subtitles", True) else ". Legenda só no arquivo SRT"))
        studio.grava(x, q, studio.FALHOU if erro else studio.CONCLUIDO)
    studio.materializa(x, q)


def pulsa():
    while not parar.is_set():
        studio.BASE.mkdir(parents=True, exist_ok=True); studio.PULSO.touch(); parar.wait(10)


def principal():
    db.inicia(); signal.signal(signal.SIGTERM, lambda *_: parar.set()); threading.Thread(target=pulsa, daemon=True).start()
    while not parar.is_set():
        r = db.um("SELECT * FROM studio WHERE status=? AND pausado=0 AND cancelar=0 ORDER BY em LIMIT 1", studio.RENDER)
        if r: monta(r)
        parar.wait(1)


if __name__ == "__main__": principal()
