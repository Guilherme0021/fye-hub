"""Saída dos agentes. O contêiner só alcança os dois sockets deste processo:
- gw.sock: leitura do registro público do npm;
- tunel.sock: túnel cifrado (CONNECT) da CLI original até o provedor dela, liberado só durante uma execução autorizada.
O HUB não vê o login nem o conteúdo, e api.openai.com (API paga) não está entre os destinos."""
import asyncio, base64, contextlib, os, re, time
import httpx
from starlette.applications import Starlette
from starlette.responses import JSONResponse, Response
from starlette.routing import Route
import db, limites, seg

DESTINOS = {"anthropic": {"api.anthropic.com", "platform.claude.com", "registry.npmjs.org"}, "openai": {"chatgpt.com", "auth.openai.com"}}
TUNEL = os.environ.get("FYEHUB_TUNEL", "/run/fyehub-gw/tunel.sock")
npm = httpx.AsyncClient(timeout=60, follow_redirects=False, trust_env=False)


def nega(st, msg):
    return JSONResponse({"type": "error", "error": {"type": "permission_error", "message": msg}}, st)


def autorizado(tok):
    """Execução ativa, tarefa não cancelada e agente ainda liberado. Devolve o provedor."""
    e = db.um("SELECT e.agente_id, t.user_id, t.cancelar FROM execucoes e JOIN tarefas t ON t.id=e.tarefa_id WHERE e.token=? AND e.estado='ativa'", seg.h(tok)) if tok else None
    a = e and not e["cancelar"] and limites.agente_do_usuario(e["user_id"], e["agente_id"])
    if a: return a["provedor"]
    t = tok and db.um("SELECT a.provedor FROM testes t JOIN agentes a ON a.id=t.agente_id WHERE t.token=? AND t.em>? AND a.bloqueado=0", seg.h(tok), time.time() - 180)   # teste de conexão
    return t["provedor"] if t else None


async def tunel(r, w):
    u = None
    try:
        cab = (await asyncio.wait_for(r.readuntil(b"\r\n\r\n"), 15)).decode("latin-1").split("\r\n")
        m = re.fullmatch(r"CONNECT ([a-z0-9.-]{4,80}):443 HTTP/1\.[01]", cab[0])
        aut = next((l.split(":", 1)[1].strip() for l in cab[1:] if l.lower().startswith("proxy-authorization:")), "")
        try: tok = base64.b64decode(aut.removeprefix("Basic ")).decode().partition(":")[2]
        except ValueError: tok = ""
        prov = autorizado(tok)
        if not prov or not m or m[1] not in DESTINOS[prov]:
            w.write(b"HTTP/1.1 " + (b"403 Forbidden" if prov else b"407 Proxy Authentication Required") + b"\r\nContent-Length: 0\r\nConnection: close\r\n\r\n"); await w.drain(); return
        try:
            ur, u = await asyncio.wait_for(asyncio.open_connection(m[1], 443), 15)
        except (OSError, asyncio.TimeoutError):
            w.write(b"HTTP/1.1 502 Bad Gateway\r\nContent-Length: 0\r\nConnection: close\r\n\r\n"); await w.drain(); return
        w.write(b"HTTP/1.1 200 Connection Established\r\n\r\n"); await w.drain()

        async def passa(a, b):
            while d := await a.read(65536):
                b.write(d); await b.drain()

        async def vigia():   # revogação, cancelamento ou fim da execução derrubam o túnel aberto
            while autorizado(tok): await asyncio.sleep(3)
        ts = [asyncio.create_task(x) for x in (passa(r, u), passa(ur, w), vigia())]
        await asyncio.wait(ts, return_when=asyncio.FIRST_COMPLETED)
        for t in ts: t.cancel()
        await asyncio.gather(*ts, return_exceptions=True)
    except (OSError, asyncio.IncompleteReadError, asyncio.LimitOverrunError, asyncio.TimeoutError):
        pass
    finally:
        for x in (u, w):
            if x: x.close()


@contextlib.asynccontextmanager
async def vida(_):
    with contextlib.suppress(FileNotFoundError): os.unlink(TUNEL)
    s = await asyncio.start_unix_server(tunel, TUNEL); os.chmod(TUNEL, 0o666)   # o acesso exige o token da execução
    async with s: yield


PACOTE = re.compile(r"(@[a-z0-9._~-]+(/|%2[fF]))?[a-z0-9._~-]+(/-/[A-Za-z0-9._@+~-]+\.tgz)?\Z")


async def pacotes(req):
    """Leitura do registro público do npm: só metadados e pacotes, sem parâmetros nem envio de dados."""
    cam = req.url.path.removeprefix("/npm/")
    if not PACOTE.match(cam) or req.url.query or len(cam) > 250:
        return nega(403, "Pacote não permitido.")
    try:
        r = await npm.get("https://registry.npmjs.org/" + cam.replace("%2F", "/").replace("%2f", "/"), headers={"accept": req.headers.get("accept", "*/*")})
    except httpx.HTTPError:
        return nega(502, "Registro npm inacessível.")
    c = r.content
    if "json" in r.headers.get("content-type", ""):
        c = c.replace(b"https://registry.npmjs.org/", b"http://127.0.0.1:8787/npm/")
    return Response(c, r.status_code, media_type=r.headers.get("content-type"))


rotas = [Route("/npm/{cam:path}", pacotes, methods=["GET"])]
if os.environ.get("FYEHUB_SIMULA") == "1":   # instância de testes: provedor simulado no lugar do túnel
    sim = httpx.AsyncClient(timeout=600, trust_env=False)

    async def simulado(req):
        from starlette.responses import StreamingResponse
        r = await sim.send(sim.build_request("POST", "http://127.0.0.1:8029/" + req.path_params["cam"], content=await req.body(), headers={k: req.headers[k] for k in ("authorization", "content-type") if k in req.headers}), stream=True)
        return StreamingResponse(r.aiter_bytes(), r.status_code, media_type=r.headers.get("content-type"), headers={k: v for k, v in r.headers.items() if k.startswith("anthropic-") or k == "retry-after"})
    rotas.append(Route("/sim/{prov}/{cam:path}", simulado, methods=["POST"]))
app = Starlette(routes=rotas, lifespan=vida)
