"""Pure, offline contract checks for dynamic workspace planning/allocation.

Only the ordens module is loaded; its DB/adaptor imports are stubbed so this
check does not need FastAPI, SQLite, a broker, CLI or provider connection.
Run with: python3 tests/workspace_orchestration.py
"""
from pathlib import Path
import ast
import json
import threading
import sys
from types import ModuleType

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "hub"))
# These pure helper tests do not call persistence or sanitization functions.
for name in ("db", "limites", "seg", "triagem"):
    sys.modules[name] = ModuleType(name)
sys.modules["seg"].censura = lambda value: value
sys.modules["triagem"].limpo = lambda value: value
import ordens


def check_allocation():
    one = ordens.donos(["codex-a"], paralela=True)
    assert one == {"a": "codex-a", "b": None, "revisao": "codex-a", "paralela": False}

    two = ordens.donos(["claude-a", "codex-b"], paralela=True)
    assert two == {"a": "claude-a", "b": "codex-b", "revisao": "codex-b", "paralela": True}

    three = ordens.donos(["codex-a", "claude-b", "codex-c"], paralela=True)
    assert three == {"a": "codex-a", "b": "claude-b", "revisao": "codex-c", "paralela": True}

    # Duplicate or invalid ids cannot create a self-collaboration.
    assert ordens.donos(["codex-a", "codex-a", None], paralela=True) == {
        "a": "codex-a", "b": None, "revisao": "codex-a", "paralela": False
    }
    assert ordens.donos([], paralela=True) == {
        "a": None, "b": None, "revisao": None, "paralela": False
    }


def check_independent_file_ownership():
    valid = {
        "independentes": True,
        "a": {"tarefa": "Implementar backend", "arquivos": ["hub/service.py"]},
        "b": {"tarefa": "Implementar interface", "arquivos": ["web/app.js"]},
    }
    plano = ordens.divisao(valid)
    assert plano and set(plano) == {"a", "b"}

    # Parallel work is declined for overlapping, parent/child or empty scopes.
    for a, b in (
        (["src/app.py"], ["src/app.py"]),
        (["src"], ["src/app.py"]),
        (["hub"], []),
        (["../outside.py"], ["web/app.js"]),
        ([".env"], ["web/app.js"]),
    ):
        invalid = {
            "independentes": True,
            "a": {"tarefa": "A", "arquivos": a},
            "b": {"tarefa": "B", "arquivos": b},
        }
        assert ordens.divisao(invalid) is None

    assert ordens.divisao({"independentes": False}) is None
    assert ordens.divisao({"a": valid["a"], "b": valid["b"]}) is None


def check_public_order_redaction():
    internal = {
        "id": "a" * 16, "tarefa_id": "b" * 16, "etapa": "implementacao",
        "estado": "executando", "descricao": "Revisar serviço",
        "resultado": "feito", "arquivos": ["hub/main.py", ".env", "../fora"],
        "dependencias": ["c" * 16, "../../fora"], "tokens": 37,
        "prompt": "segredo prompt", "raw_response": "resposta privada",
        "session_id": "nao-publicar", "future_sensitive_field": "nao-publicar",
    }
    public = ordens.publica(internal)
    assert "prompt" not in public and "raw_response" not in public
    assert "session_id" not in public and "future_sensitive_field" not in public
    assert public["arquivos"] == ["hub/main.py"]
    assert public["dependencias"] == ["c" * 16]
    assert public["tokens"] == 37
    encoded = json.loads(ordens.publica_json(json.dumps(internal)))
    assert encoded == public
    assert ordens.publica_json("not-json") == "{}"


def check_sse_cap_under_concurrency():
    # Load the exact production helper definitions with isolated state and a
    # compatible HTTPException, avoiding FastAPI and all application startup.
    source = (Path(__file__).resolve().parents[1] / "hub" / "main.py").read_text()
    tree = ast.parse(source)
    names = {"_sse_adquire", "_sse_libera"}
    definitions = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name in names]
    assert len(definitions) == 2

    class HTTPException(Exception):
        def __init__(self, status_code, detail):
            self.status_code, self.detail = status_code, detail

    env = {"threading": threading, "secrets": __import__("secrets"),
           "HTTPException": HTTPException, "_SSE_LOCK": threading.Lock(),
           "_SSE_LEASES": {}, "_SSE_MAX_POR_USUARIO": 2}
    module = ast.Module(body=definitions, type_ignores=[])
    exec(compile(module, "hub/main.py#sse-lease-helpers", "exec"), env)
    acquired, barrier = [], threading.Barrier(3)

    def acquire():
        barrier.wait()
        acquired.append(env["_sse_adquire"]("user-test"))

    workers = [threading.Thread(target=acquire) for _ in range(2)]
    for worker in workers:
        worker.start()
    barrier.wait()
    for worker in workers:
        worker.join(timeout=2)
        assert not worker.is_alive()
    assert len(acquired) == 2 and len(set(acquired)) == 2
    try:
        env["_sse_adquire"]("user-test")
        raise AssertionError("third concurrent SSE lease should be rejected")
    except HTTPException as exc:
        assert exc.status_code == 429
    env["_sse_libera"]("user-test", acquired[0])
    replacement = env["_sse_adquire"]("user-test")
    assert len(env["_SSE_LEASES"]["user-test"]) == 2
    env["_sse_libera"]("user-test", acquired[1])
    env["_sse_libera"]("user-test", replacement)
    env["_sse_libera"]("user-test", replacement)  # repeated close is idempotent
    assert "user-test" not in env["_SSE_LEASES"]

    # The response generator must release in finally as well as on response close.
    route = next(n for n in tree.body if isinstance(n, ast.AsyncFunctionDef) and n.name == "eventos")
    renew = next(n for n in ast.walk(route) if isinstance(n, ast.FunctionDef) and n.name == "novos")
    normalized = ast.unparse(renew)
    assert "if not perms(v)['ver_projetos']" in normalized
    assert "raise HTTPException(403, 'Acesso ao workspace revogado.')" in normalized
    cleanup_finally = [n for n in ast.walk(route) if isinstance(n, ast.Try)
                       and n.finalbody and any(isinstance(c, ast.Call)
                       and isinstance(c.func, ast.Name) and c.func.id == "_sse_libera"
                       for statement in n.finalbody for c in ast.walk(statement))]
    assert cleanup_finally
    assert any(isinstance(n, ast.Call) and isinstance(n.func, ast.Name)
               and n.func.id == "BackgroundTask" for n in ast.walk(route))


if __name__ == "__main__":
    check_allocation()
    check_independent_file_ownership()
    check_public_order_redaction()
    check_sse_cap_under_concurrency()
    print("OK allocation 1/2/3, dependency scope, public-order redaction, SSE concurrency cap, revocation and cleanup")
