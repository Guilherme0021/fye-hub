"""Contratos para saídas exportadas pelo broker. Nunca executa código gerado no host."""
import json
import re
from urllib.parse import quote
import storyboard
import triagem


def validate(folder, command, tested, tid):
    request = triagem.limpo(command)
    items = {}
    for path in folder.rglob("*"):
        relative = path.relative_to(folder)
        if any(p.startswith(".") or p in ("anexos","node_modules","__pycache__") for p in relative.parts):
            continue
        if not path.is_file() or path.is_symlink() or not path.stat().st_size:
            continue
        if path.suffix.lower() in (".key",".pem",".p12",".pfx"):
            continue
        items[str(relative)] = path
    if not items or set(items) <= {"revisao.md","README.md",".gitignore"}:
        raise ValueError("Nenhuma entrega utilizável.")
    if len(items)>2000:
        raise ValueError("Muitos arquivos. Gere um pacote menor.")
    if command.startswith(storyboard.MARCA):
        if "storyboard.json" not in items:
            raise ValueError("Preparação exige storyboard.json na raiz.")
        storyboard.confere(items["storyboard.json"].read_bytes(), storyboard.total_pedido(command))
    preview = None
    def has(words):
        return re.search(r"\b("+words+r")\b",request)
    if command.startswith(storyboard.MARCA):
        pass
    elif has("site|landing page|pagina web|website"):
        preview = next((name for name in ("index.html","dist/index.html","public/index.html") if name in items),None)
        if tested is False or not preview or not re.search(r"<(body|main|div)\b",items[preview].read_text(errors="replace")[:500000],re.I):
            raise ValueError("Site exige index.html com conteúdo e nenhum teste reprovado.")
    elif has("sistema|aplicativo|app|software|programa|bot|api"):
        package = items.get("package.json")
        cmd = json.loads(package.read_text()).get("scripts",{}).get("test") if package else None
        if not tested or not cmd or not any(p.suffix in (".js",".mjs",".ts",".py") for p in items.values()):
            raise ValueError("Sistema exige código e execução bem-sucedida de npm test.")
    elif has("relatorio|pesquisa|pesquise|analise|roteiro|prompts?"):
        if not any(p.suffix in (".md",".txt") and p.name!="revisao.md" and p.stat().st_size>=80 for p in items.values()):
            raise ValueError("Documento ausente, vazio ou incompleto.")
    elif has("video|videos|filme|mininovela|mp4|imagem|imagens"):
        raise ValueError("Mídia requer arquivo validado no AI Studio.")
    return dict(status="Arquivos verificados" if tested else "Arquivos conferidos, sem testes automáticos",preview=preview,files=[
        dict(name=n,url=f"/fyehub/api/delivery/{tid}/"+quote(n)) for n in sorted(items)])
