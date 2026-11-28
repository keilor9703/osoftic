"""Auditoría append-only en SQLite (independiente del Excel: no altera su estructura)."""
import sqlite3
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path

_SCHEMA = """
CREATE TABLE IF NOT EXISTS auditoria (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  lote TEXT NOT NULL,
  ts TEXT NOT NULL,
  usuario TEXT NOT NULL,
  accion TEXT NOT NULL,
  funcionario_id TEXT,
  funcionario TEXT,
  campo TEXT,
  valor_anterior TEXT,
  valor_nuevo TEXT
);
CREATE INDEX IF NOT EXISTS ix_aud_ts ON auditoria(ts);
CREATE INDEX IF NOT EXISTS ix_aud_func ON auditoria(funcionario_id);
"""


class AuditRepository:
    def __init__(self, path: Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        with self._conn() as c:
            c.executescript(_SCHEMA)

    def _conn(self):
        c = sqlite3.connect(self.path)
        c.row_factory = sqlite3.Row
        return c

    @staticmethod
    def _s(v):
        if isinstance(v, datetime):
            return v.isoformat(timespec="minutes") if (v.hour or v.minute) else v.date().isoformat()
        return None if v is None else str(v)

    def registrar(self, usuario: str, accion: str, funcionario_id: str, funcionario: str, diffs: list[dict]):
        lote, ts = uuid.uuid4().hex[:12], datetime.now(timezone.utc).isoformat(timespec="seconds")
        with self._lock, self._conn() as c:
            c.executemany(
                "INSERT INTO auditoria(lote,ts,usuario,accion,funcionario_id,funcionario,campo,valor_anterior,valor_nuevo)"
                " VALUES (?,?,?,?,?,?,?,?,?)",
                [(lote, ts, usuario, accion, funcionario_id, funcionario, d["campo"],
                  self._s(d["anterior"]), self._s(d["nuevo"])) for d in diffs])

    def listar(self, funcionario_id=None, usuario=None, campo=None, page=1, size=50):
        where, args = [], []
        for col, val in (("funcionario_id", funcionario_id), ("usuario", usuario), ("campo", campo)):
            if val:
                where.append(f"{col}=?"); args.append(val)
        w = ("WHERE " + " AND ".join(where)) if where else ""
        with self._conn() as c:
            total = c.execute(f"SELECT COUNT(*) FROM auditoria {w}", args).fetchone()[0]
            rows = c.execute(f"SELECT * FROM auditoria {w} ORDER BY id DESC LIMIT ? OFFSET ?",
                             args + [size, (page - 1) * size]).fetchall()
        return total, [dict(r) for r in rows]

    def cambios_novedad_por_dia(self, campo: str):
        with self._conn() as c:
            rows = c.execute(
                "SELECT substr(ts,1,10) d, COUNT(*) n FROM auditoria WHERE campo=? GROUP BY d ORDER BY d", (campo,)
            ).fetchall()
        return [(r["d"], r["n"]) for r in rows]
