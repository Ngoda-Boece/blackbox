"""Persistance d'une exécution : journal JSONL + base SQLite (scénarios, exécutions, constats)."""
import json
import sqlite3
import sys
import threading
import traceback
from datetime import datetime, timezone
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE IF NOT EXISTS journal (
    id INTEGER PRIMARY KEY, ts TEXT, level TEXT, kind TEXT, message TEXT, data TEXT);
CREATE TABLE IF NOT EXISTS scenarios (
    id TEXT PRIMARY KEY, title TEXT, strategy TEXT, criteria TEXT, origin TEXT,
    spec TEXT, status TEXT DEFAULT 'pending', reason TEXT);
CREATE TABLE IF NOT EXISTS executions (
    id INTEGER PRIMARY KEY, scenario_id TEXT, attempt INTEGER, outcome TEXT,
    duration_s REAL, failed_checks TEXT, result TEXT);
CREATE TABLE IF NOT EXISTS findings (
    id TEXT PRIMARY KEY, scenario_id TEXT, criterion TEXT, endpoint TEXT, status TEXT,
    title TEXT, expected TEXT, observed TEXT, repro TEXT, regression_test TEXT, data TEXT);
"""


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


class RunStore:
    def __init__(self, run_dir: Path, echo: bool = True):
        self.run_dir = Path(run_dir)
        self.run_dir.mkdir(parents=True, exist_ok=True)
        self.echo = echo
        self._lock = threading.Lock()
        self._jsonl = open(self.run_dir / "journal.jsonl", "a", encoding="utf-8")
        self.db = sqlite3.connect(self.run_dir / "blackbox.db", check_same_thread=False)
        self.db.executescript(SCHEMA)

    # ---------------------------------------------------------------- journal
    def log(self, kind: str, message: str, level: str = "info", **data):
        entry = {"ts": now(), "level": level, "kind": kind, "message": message, "data": data}
        line = json.dumps(entry, ensure_ascii=False, default=str)
        with self._lock:
            self._jsonl.write(line + "\n")
            self._jsonl.flush()
            self.db.execute("INSERT INTO journal (ts, level, kind, message, data) VALUES (?,?,?,?,?)",
                            (entry["ts"], level, kind, message, json.dumps(data, default=str)))
            self.db.commit()
        if self.echo:
            stream = sys.stderr if level == "error" else sys.stdout
            print(f"[{level:5}] {kind:10} {message}", file=stream, flush=True)

    def error(self, kind: str, message: str, exc: BaseException | None = None, **data):
        if exc is not None:
            data["exception"] = "".join(traceback.format_exception(exc)).strip()
        self.log(kind, message, level="error", **data)

    # ------------------------------------------------------------------- data
    def set_meta(self, key: str, value):
        self.db.execute("INSERT OR REPLACE INTO meta VALUES (?, ?)", (key, json.dumps(value, default=str)))
        self.db.commit()

    def add_scenario(self, s: dict):
        self.db.execute(
            "INSERT OR REPLACE INTO scenarios (id, title, strategy, criteria, origin, spec) VALUES (?,?,?,?,?,?)",
            (s["id"], s["title"], s["strategy"], ",".join(s["criteria"]), s.get("origin", "generator"),
             json.dumps(s, ensure_ascii=False)))
        self.db.commit()

    def set_scenario_status(self, sid: str, status: str, reason: str = ""):
        self.db.execute("UPDATE scenarios SET status = ?, reason = ? WHERE id = ?", (status, reason, sid))
        self.db.commit()

    def add_execution(self, sid: str, attempt: int, result: dict):
        self.db.execute(
            "INSERT INTO executions (scenario_id, attempt, outcome, duration_s, failed_checks, result)"
            " VALUES (?,?,?,?,?,?)",
            (sid, attempt, result["outcome"], result.get("duration_s"),
             ",".join(c["id"] for c in result.get("checks", []) if c["verdict"] == "failed"),
             json.dumps(result, ensure_ascii=False, default=str)))
        self.db.commit()

    def add_finding(self, f: dict):
        self.db.execute(
            "INSERT OR REPLACE INTO findings VALUES (?,?,?,?,?,?,?,?,?,?,?)",
            (f["id"], f["scenario_id"], f["criterion"], f["endpoint"], f["status"], f["title"],
             f["expected"], f["observed"], json.dumps(f["repro"], ensure_ascii=False),
             f.get("regression_test"), json.dumps(f, ensure_ascii=False, default=str)))
        self.db.commit()

    def close(self):
        self._jsonl.close()
        self.db.close()
