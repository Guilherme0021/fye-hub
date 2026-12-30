"""Cliente do provisionador restrito."""
import json, os, socket, time
SOCK = os.environ.get("FYEHUB_SOCK", "/run/fyehub-broker/broker.sock")


class ErroBroker(Exception):
    pass


class Queda(ErroBroker):
    """O provisionador caiu ou não respondeu: a operação pode ser refeita do zero."""


def chama(op, linha=None, espera=900, **q):
    with socket.socket(socket.AF_UNIX) as s:
        s.settimeout(espera); fim = time.time() + min(20, espera)
        while True:   # reinício do provisionador leva poucos segundos; nada foi enviado ainda, então insistir é seguro
            try: s.connect(SOCK); break
            except OSError:
                if time.time() > fim: raise Queda("provisionador indisponível")
                time.sleep(.5)
        s.sendall((json.dumps({"op": op, **q}, ensure_ascii=False) + "\n").encode())
        with s.makefile("rb") as f:
            try:
                for l in f:
                    x = json.loads(l)
                    if "erro" in x: raise ErroBroker(x["erro"])
                    if "fim" in x: return x["fim"]
                    if linha: linha(x["linha"])
            except (TimeoutError, ConnectionError):
                raise Queda("tempo esgotado no provisionador")
    raise Queda("provisionador encerrou a conexão")
