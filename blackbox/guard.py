"""Garde d'isolation : le moteur ne doit jamais voir les réponses cachées.

Un hook d'audit Python (irréversible pour la durée du processus) interdit :
- l'ouverture, le listage et l'import de `sut/`, `reference/` et `evaluation/` ;
- le lancement d'un sous-processus dont les arguments visent `reference/` ou `evaluation/` ;
- toute connexion socket vers une adresse non-loopback (aucun service externe).
"""
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FORBIDDEN_DIRS = tuple(os.path.normcase(str(ROOT / d)) for d in ("sut", "reference", "evaluation"))
FORBIDDEN_MODULES = ("sut", "reference", "evaluation")
FORBIDDEN_IN_COMMANDS = ("reference", "evaluation")
LOOPBACK = ("127.0.0.1", "::1", "localhost")

_installed = False
violations: list[str] = []


class IsolationViolation(RuntimeError):
    pass


def _is_forbidden_path(path) -> bool:
    if isinstance(path, int):
        return False
    try:
        p = os.path.normcase(os.path.abspath(os.fsdecode(path)))
    except (TypeError, ValueError):
        return False
    return any(p == d or p.startswith(d + os.sep) for d in FORBIDDEN_DIRS)


def _deny(message: str):
    violations.append(message)
    raise IsolationViolation(message)


def _hook(event, args):
    if event == "open" and args and _is_forbidden_path(args[0]):
        _deny(f"lecture interdite : {args[0]}")
    elif event in ("os.listdir", "os.scandir") and args and args[0] is not None and _is_forbidden_path(args[0]):
        _deny(f"listage interdit : {args[0]}")
    elif event == "import" and args and str(args[0]).split(".")[0] in FORBIDDEN_MODULES:
        _deny(f"import interdit : {args[0]}")
    elif event == "subprocess.Popen" and len(args) > 1:
        cmd = args[1]
        if isinstance(cmd, (str, bytes)):  # sous Windows, la ligne de commande est déjà aplatie
            cmd = os.fsdecode(cmd).split()
        elif not isinstance(cmd, (list, tuple)):
            cmd = [cmd]
        for part in cmd:
            if isinstance(part, (str, bytes, os.PathLike)) and _references_hidden(os.fsdecode(part).strip('"\'')):
                _deny(f"commande interdite : {cmd}")
    elif event == "socket.connect" and len(args) > 1:
        address = args[1]
        host = address[0] if isinstance(address, tuple) else None
        if host is not None and host not in LOOPBACK:
            _deny(f"connexion externe interdite : {address}")


def _references_hidden(text: str) -> bool:
    norm = text.replace("\\", "/")
    return any(norm == f or norm.startswith(f + "/") or f"/{f}/" in norm
               or norm.startswith(f + ".") for f in FORBIDDEN_IN_COMMANDS)


def install() -> None:
    global _installed
    if not _installed:
        sys.addaudithook(_hook)
        _installed = True
