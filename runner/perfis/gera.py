"""Gera o seccomp dos contêineres dos agentes: padrão do Docker + só as chamadas que o bubblewrap usa para criar o segundo sandbox."""
import json, sys
d = json.load(open(sys.argv[1]))
assert d["defaultAction"] == "SCMP_ACT_ERRNO"
d["syscalls"].append({"names": ["clone", "unshare", "mount", "umount2", "pivot_root"], "action": "SCMP_ACT_ALLOW", "comment": "FYE HUB: bubblewrap das CLIs em user namespace"})
json.dump(d, open(sys.argv[2], "w"), indent=1)
