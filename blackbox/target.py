"""Déploiement d'instances isolées de la cible (un processus + une base neuve par instance)."""
import os
import socket
import subprocess
import sys
import tempfile
import time
import tomllib
import urllib.request
from dataclasses import dataclass, field
from decimal import Decimal
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parents[1]


@dataclass
class Spec:
    tax_rate: Decimal
    min_nights: int
    max_nights: int
    promo_codes: dict[str, Decimal]


@dataclass
class Target:
    path: Path
    name: str
    command: list[str]
    cwd: Path
    health_path: str
    startup_timeout_s: float
    allowed_hosts: list[str]
    spec: Spec
    raw: dict = field(repr=False, default_factory=dict)


def load_target(path) -> Target:
    path = Path(path).resolve()
    raw = tomllib.loads(path.read_text(encoding="utf-8"))
    s = raw["spec"]
    return Target(
        path=path,
        name=raw["name"],
        command=raw["launch"]["command"],
        cwd=(ROOT / raw["launch"].get("cwd", ".")).resolve(),
        health_path=raw["launch"].get("health_path", "/"),
        startup_timeout_s=float(raw["launch"].get("startup_timeout_s", 20)),
        allowed_hosts=raw["scope"]["allowed_hosts"],
        spec=Spec(Decimal(s["tax_rate"]), int(s["min_nights"]), int(s["max_nights"]),
                  {k.upper(): Decimal(v) for k, v in s.get("promo_codes", {}).items()}),
        raw=raw,
    )


def is_allowed_url(url: str, allowed_hosts) -> bool:
    host = urlparse(url).hostname
    return host is None or host in allowed_hosts


def free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class AppInstance:
    """Contexte : démarre la cible sur un port libre avec une base SQLite temporaire."""

    def __init__(self, target: Target, log_path: Path | None = None):
        self.target = target
        self.log_path = log_path
        self.proc = None
        self.tmp = None
        self._log = None
        self.base_url = None

    def __enter__(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="blackbox-", ignore_cleanup_errors=True)
        port = free_port()
        values = {"python": sys.executable, "port": str(port),
                  "db": str(Path(self.tmp.name) / "app.db")}
        cmd = [part.format(**values) for part in self.target.command]
        self.base_url = f"http://127.0.0.1:{port}"
        self._log = open(self.log_path, "w", encoding="utf-8") if self.log_path else subprocess.DEVNULL
        self.proc = subprocess.Popen(cmd, cwd=self.target.cwd, stdout=self._log, stderr=subprocess.STDOUT,
                                     env=os.environ.copy())
        deadline = time.monotonic() + self.target.startup_timeout_s
        while time.monotonic() < deadline:
            if self.proc.poll() is not None:
                self.__exit__(None, None, None)
                raise RuntimeError(f"la cible s'est arrêtée au démarrage (code {self.proc.returncode})")
            try:
                with urllib.request.urlopen(self.base_url + self.target.health_path, timeout=1) as r:
                    if r.status == 200:
                        return self
            except OSError:
                time.sleep(0.1)
        self.__exit__(None, None, None)
        raise TimeoutError("la cible n'a pas répondu au contrôle de santé")

    def __exit__(self, *exc):
        if self.proc and self.proc.poll() is None:
            self.proc.terminate()
            try:
                self.proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                self.proc.kill()
        if self._log not in (None, subprocess.DEVNULL):
            self._log.close()
        if self.tmp:
            self.tmp.cleanup()
        return False
