"""Confere se arquivos locais citados nos HTML existem. O que já estava quebrado antes da tarefa é avisado, mas não reprova."""
import pathlib, subprocess, sys
from html.parser import HTMLParser
from urllib.parse import unquote, urlsplit
ruins, n, raiz = [], 0, pathlib.Path(".").resolve()
class P(HTMLParser):
    def handle_starttag(self, tag, attrs):
        global n
        for k, v in attrs:
            if not v or (tag, k) not in {("a", "href"), ("link", "href"), ("script", "src"), ("img", "src")}: continue
            u = urlsplit(v)
            if u.scheme or u.netloc or not u.path or "{" in v or "<?" in v: continue
            n += 1
            alvo = (raiz / unquote(u.path).lstrip("/")) if u.path.startswith("/") else (self.f.parent / unquote(u.path))
            if not alvo.exists(): ruins.append((self.f, v, alvo))
for f in raiz.rglob("*.html"):
    if "node_modules" in f.parts: continue
    p = P(); p.f = f; p.feed(f.read_text("utf-8", "replace"))
def git(*a): return subprocess.run(["git", "-c", "safe.directory=*", "-c", "core.fsmonitor=false", *a], capture_output=True)
antes = None
def antigo(f, v, alvo):
    """A mesma referência já existia, com o alvo já ausente, na versão de onde a tarefa partiu (origin/HEAD do clone)."""
    global antes
    if antes is None:
        antes = set()
        for x in git("ls-tree", "-r", "-z", "--name-only", "origin/HEAD").stdout.decode("utf-8", "replace").split("\0"):
            p = pathlib.PurePosixPath(x); antes |= {str(p), *map(str, p.parents)}
    try: r, a = str(f.relative_to(raiz)), str(alvo.resolve().relative_to(raiz))
    except ValueError: a = None; r = str(f.relative_to(raiz))
    return r in antes and a not in antes and v in vistos(r)
def vistos(r, _c={}):
    if r not in _c:
        _c[r] = set(); q = HTMLParser(); q.handle_starttag = lambda t, at: _c[r].update(v for _, v in at if v)
        q.feed(git("show", "origin/HEAD:" + r).stdout.decode("utf-8", "replace"))
    return _c[r]
velhas = [x for x in ruins if antigo(*x)]; novas = [x for x in ruins if x not in velhas]
print(f"▶ HTML: {n} referências locais, {len(novas)} quebradas" + (f"; {len(velhas)} já estavam quebradas antes desta tarefa" if velhas else ""))
print(*[f"{f}: {v}" for f, v, _ in (novas + velhas)[:30]], sep="\n")
sys.exit(1 if novas else 0)
