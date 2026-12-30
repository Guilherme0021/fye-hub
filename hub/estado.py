"""Amostras do host somente para quem recebeu a permissão correspondente."""
import shutil
import threading
import time
from pathlib import Path

import db

_lock = threading.Lock()
_ultima = None
_cpu = None


def amostra():
    global _ultima, _cpu
    ram = disco = cpu = None
    try:
        campos = [int(n) for n in Path('/proc/stat').read_text().splitlines()[0].split()[1:9]]
        total, ocioso = sum(campos), campos[3] + campos[4]
        with _lock:
            agora = time.monotonic()
            if _ultima is None or agora - _ultima[0] >= 1:
                if _ultima and total > _ultima[1] and agora - _ultima[0] < 90:
                    _cpu = round(100 * (1 - (ocioso - _ultima[2]) / (total - _ultima[1])), 1)
                else:
                    _cpu = None
                _ultima = agora, total, ocioso
            cpu = _cpu
        mem = {k: int(v.split()[0]) for k, v in (l.split(':', 1) for l in Path('/proc/meminfo').read_text().splitlines())}
        ram = round(100 * (1 - mem['MemAvailable'] / mem['MemTotal']), 1)
    except (OSError, ValueError, KeyError, IndexError, ZeroDivisionError):
        pass
    try:
        uso = shutil.disk_usage(db.DADOS)
        disco = round(100 * uso.used / (uso.used + uso.free), 1)
    except (OSError, ZeroDivisionError):
        pass
    return dict(cpu=cpu, ram=ram, disco=disco)
