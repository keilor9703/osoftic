"""Formaciones (pasar lista en vivo). SQLite aparte: no toca la estructura del Excel."""
import sqlite3
import threading
from datetime import datetime, timezone
from pathlib import Path

_SCHEMA = """
CREATE TABLE IF NOT EXISTS formaciones (
  id INTEGER PRIMARY KEY AUTOINCREMENT, nombre TEXT NOT NULL, fecha TEXT NOT NULL, descripcion TEXT,
  estado TEXT NOT NULL DEFAULT 'abierta', filtros TEXT, creada_por TEXT, creada_en TEXT, cerrada_en TEXT);
CREATE TABLE IF NOT EXISTS formacion_personas (
  formacion_id INTEGER NOT NULL, funcionario_id TEXT NOT NULL, nombre TEXT, grado TEXT, categoria TEXT,
  grupo TEXT, turno TEXT, novedad TEXT, tipo_novedad TEXT, rango INTEGER, fila INTEGER,
  origen TEXT NOT NULL, presente INTEGER NOT NULL DEFAULT 0, hora TEXT, marcado_por TEXT,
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

    def _c(self):
        c = sqlite3.connect(self.path, timeout=15)
        c.row_factory = sqlite3.Row
        return c

    def crear(self, nombre, fecha, descripcion, filtros_json, usuario, personas: list[dict]) -> int:
        with self._lock, self._c() as c:
            cur = c.execute("INSERT INTO formaciones(nombre,fecha,descripcion,filtros,creada_por,creada_en) VALUES (?,?,?,?,?,?)",
                            (nombre, fecha, descripcion, filtros_json, usuario, ahora()))
            fid = cur.lastrowid
            c.executemany(
                "INSERT INTO formacion_personas(formacion_id,funcionario_id,nombre,grado,categoria,grupo,turno,novedad,tipo_novedad,rango,fila,origen)"
                " VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                [(fid, p["funcionario_id"], p["nombre"], p["grado"], p["categoria"], p["grupo"], p["turno"], p["novedad"],
                  p["tipo_novedad"], p["rango"], p["fila"], p["origen"]) for p in personas])
        return fid

    def listar(self):
        with self._c() as c:
            return [dict(r) for r in c.execute("""
              SELECT f.*, 
                (SELECT COUNT(*) FROM formacion_personas p WHERE p.formacion_id=f.id AND p.origen='esperado') esperados,
                (SELECT COUNT(*) FROM formacion_personas p WHERE p.formacion_id=f.id AND p.origen='esperado' AND p.presente=1) presentes_esperados,
                (SELECT COUNT(*) FROM formacion_personas p WHERE p.formacion_id=f.id AND p.presente=1) presentes
              FROM formaciones f ORDER BY f.fecha DESC, f.id DESC""")]

    def obtener(self, fid: int):
        with self._c() as c:
            f = c.execute("SELECT * FROM formaciones WHERE id=?", (fid,)).fetchone()
            if not f:
                return None, []
            ps = c.execute("SELECT * FROM formacion_personas WHERE formacion_id=? ORDER BY rango, fila", (fid,)).fetchall()
        return dict(f), [dict(p) for p in ps]

    def marcar(self, fid, funcionario_id, presente: bool, usuario) -> int:
        with self._lock, self._c() as c:
            cur = c.execute("UPDATE formacion_personas SET presente=?, hora=?, marcado_por=? WHERE formacion_id=? AND funcionario_id=?",
                            (int(presente), ahora() if presente else None, usuario if presente else None, fid, funcionario_id))
            return cur.rowcount

    def adicionar(self, fid, p: dict, usuario):
        with self._lock, self._c() as c:
            c.execute(
                "INSERT OR IGNORE INTO formacion_personas(formacion_id,funcionario_id,nombre,grado,categoria,grupo,turno,novedad,tipo_novedad,rango,fila,origen,presente,hora,marcado_por)"
                " VALUES (?,?,?,?,?,?,?,?,?,?,?,'adicional',1,?,?)",
                (fid, p["funcionario_id"], p["nombre"], p["grado"], p["categoria"], p["grupo"], p["turno"], p["novedad"],
                 p["tipo_novedad"], p["rango"], p["fila"], ahora(), usuario))
            c.execute("UPDATE formacion_personas SET presente=1, hora=COALESCE(hora,?), marcado_por=COALESCE(marcado_por,?) WHERE formacion_id=? AND funcionario_id=?",
                      (ahora(), usuario, fid, p["funcionario_id"]))

    def estado(self, fid, estado: str):
        with self._lock, self._c() as c:
            c.execute("UPDATE formaciones SET estado=?, cerrada_en=? WHERE id=?", (estado, ahora() if estado == "cerrada" else None, fid))

    def eliminar(self, fid):
        with self._lock, self._c() as c:
            c.execute("DELETE FROM formacion_personas WHERE formacion_id=?", (fid,))
            c.execute("DELETE FROM formaciones WHERE id=?", (fid,))
