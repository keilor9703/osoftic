"""Formaciones (pase de lista en vivo). SQLite aparte: no toca la estructura del Excel.

Solo se guarda lo que NO sale del personal: criterio de la formación, marcas de llegada y
personas agregadas a mano. Quién debe formar se recalcula en cada consulta con los datos vigentes.
"""
import sqlite3
import threading
from datetime import datetime, timezone
from pathlib import Path

_SCHEMA = """
CREATE TABLE IF NOT EXISTS formaciones (
  id INTEGER PRIMARY KEY AUTOINCREMENT, nombre TEXT NOT NULL, fecha TEXT NOT NULL, descripcion TEXT,
  estado TEXT NOT NULL DEFAULT 'abierta', filtros TEXT, creada_por TEXT, creada_en TEXT, cerrada_en TEXT, snapshot TEXT, hora TEXT NOT NULL DEFAULT '00:00');
CREATE TABLE IF NOT EXISTS formacion_marcas (
  formacion_id INTEGER NOT NULL, funcionario_id TEXT NOT NULL, presente INTEGER NOT NULL DEFAULT 1,
  hora TEXT, marcado_por TEXT, PRIMARY KEY (formacion_id, funcionario_id));
CREATE TABLE IF NOT EXISTS formacion_adicionales (
  formacion_id INTEGER NOT NULL, funcionario_id TEXT NOT NULL, agregado_por TEXT, agregado_en TEXT,
  PRIMARY KEY (formacion_id, funcionario_id));
"""


def ahora() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class FormacionRepository:
    def __init__(self, path: Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        with self._c() as c:
            c.executescript(_SCHEMA)
            cols = {r["name"] for r in c.execute("PRAGMA table_info(formaciones)")}
            if "snapshot" not in cols:
                c.execute("ALTER TABLE formaciones ADD COLUMN snapshot TEXT")
            if "hora" not in cols:
                c.execute("ALTER TABLE formaciones ADD COLUMN hora TEXT NOT NULL DEFAULT '00:00'")
            # migración desde la versión que congelaba la lista
            if c.execute("SELECT 1 FROM sqlite_master WHERE name='formacion_personas'").fetchone():
                c.execute("INSERT OR IGNORE INTO formacion_marcas SELECT formacion_id, funcionario_id, 1, hora, marcado_por FROM formacion_personas WHERE presente=1")
                c.execute("INSERT OR IGNORE INTO formacion_adicionales SELECT formacion_id, funcionario_id, marcado_por, hora FROM formacion_personas WHERE origen='adicional'")
                c.execute("DROP TABLE formacion_personas")

    def _c(self):
        c = sqlite3.connect(self.path, timeout=15)
        c.row_factory = sqlite3.Row
        return c

    def crear(self, nombre, fecha, hora, descripcion, filtros_json, usuario) -> int:
        with self._lock, self._c() as c:
            return c.execute("INSERT INTO formaciones(nombre,fecha,hora,descripcion,filtros,creada_por,creada_en) VALUES (?,?,?,?,?,?,?)",
                             (nombre, fecha, hora, descripcion, filtros_json, usuario, ahora())).lastrowid

    def instante(self, fid, fecha, hora):
        with self._lock, self._c() as c:
            c.execute("UPDATE formaciones SET fecha=?, hora=? WHERE id=?", (fecha, hora, fid))

    def todas(self):
        with self._c() as c:
            return [dict(r) for r in c.execute("SELECT * FROM formaciones ORDER BY fecha DESC, id DESC")]

    def obtener(self, fid: int):
        with self._c() as c:
            f = c.execute("SELECT * FROM formaciones WHERE id=?", (fid,)).fetchone()
            if not f:
                return None, {}, set()
            marcas = {r["funcionario_id"]: dict(r) for r in c.execute("SELECT * FROM formacion_marcas WHERE formacion_id=?", (fid,))}
            ads = {r["funcionario_id"] for r in c.execute("SELECT funcionario_id FROM formacion_adicionales WHERE formacion_id=?", (fid,))}
        return dict(f), marcas, ads

    def marcar(self, fid, funcionario_id, presente: bool, usuario):
        with self._lock, self._c() as c:
            c.execute("INSERT INTO formacion_marcas(formacion_id,funcionario_id,presente,hora,marcado_por) VALUES (?,?,?,?,?) "
                      "ON CONFLICT(formacion_id,funcionario_id) DO UPDATE SET presente=excluded.presente, hora=excluded.hora, marcado_por=excluded.marcado_por",
                      (fid, funcionario_id, int(presente), ahora() if presente else None, usuario if presente else None))

    def adicionar(self, fid, funcionario_id, usuario):
        with self._lock, self._c() as c:
            c.execute("INSERT OR IGNORE INTO formacion_adicionales(formacion_id,funcionario_id,agregado_por,agregado_en) VALUES (?,?,?,?)",
                      (fid, funcionario_id, usuario, ahora()))

    def cerrar(self, fid, snapshot_json: str):
        with self._lock, self._c() as c:
            c.execute("UPDATE formaciones SET estado='cerrada', cerrada_en=?, snapshot=? WHERE id=?", (ahora(), snapshot_json, fid))

    def reabrir(self, fid):
        with self._lock, self._c() as c:
            c.execute("UPDATE formaciones SET estado='abierta', cerrada_en=NULL, snapshot=NULL WHERE id=?", (fid,))

    def eliminar(self, fid):
        with self._lock, self._c() as c:
            for t in ("formacion_marcas", "formacion_adicionales"):
                c.execute(f"DELETE FROM {t} WHERE formacion_id=?", (fid,))
            c.execute("DELETE FROM formaciones WHERE id=?", (fid,))
