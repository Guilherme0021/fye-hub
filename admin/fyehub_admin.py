"""Seção FYE HUB do painel /admin: repassa ao serviço do HUB, mantendo a autenticação administrativa existente."""
import os
import httpx
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import Response
from app.security import require_admin_key

router = APIRouter()
URL = os.environ.get("FYEHUB_URL", "http://127.0.0.1:8020")
CHAVE = os.environ.get("FYEHUB_ADMIN_KEY_FILE", "/etc/fyehub-admin.key")


@router.api_route("/admin/api/fyehub/{cam:path}", methods=["GET", "POST", "PUT", "DELETE"], dependencies=[Depends(require_admin_key)], include_in_schema=False)
async def fyehub(cam: str, request: Request):
    if ".." in cam or not cam.replace("/", "").replace("-", "").isalnum():
        raise HTTPException(404)
    try:
        with open(CHAVE) as f:
            segredo = f.read().strip()
        async with httpx.AsyncClient(timeout=300, trust_env=False) as c:
            r = await c.request(request.method, f"{URL}/interno/{cam}", params=request.query_params, content=await request.body(),
                                headers={"x-fyehub-interno": segredo, "content-type": "application/json"})
    except (OSError, httpx.HTTPError):
        raise HTTPException(503, "O FYE HUB está indisponível.")
    return Response(r.content, r.status_code, media_type="application/json", headers={"Cache-Control": "no-store"})
