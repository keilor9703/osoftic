"""Acceso a datos sobre el Excel.

- Lee con openpyxl (misma librería que escribe) detectando encabezados reales.
- Escribe SOLO las celdas modificadas, conservando hojas, columnas y formatos.
- Escritura segura: bloqueo, control de concurrencia por versión de fila,
  respaldo previo, archivo temporal + reemplazo atómico y verificación de
  integridad antes de reemplazar el original.
"""
import hashlib
import json
import os
import shutil
import threading
from contextlib import contextmanager
from datetime import date, datetime
from pathlib import Path

import openpyxl

from ..core.errors import Conflict, IntegrityError, NotFound, SinArchivo, ValidationFailed


def clean(v):
    """Normaliza un valor de celda: texto vacío/espacios -> None, enteros reales, strip."""
    if v is None:
        return None
    if isinstance(v, str):
        v = v.strip()
        return v or None
    if isinstance(v, float) and v.is_integer():
        return int(v)
    if isinstance(v, datetime):
        return v
    return v


def to_json(v):
    if isinstance(v, (datetime, date)):
        return v.date().isoformat() if isinstance(v, datetime) else v.isoformat()
    return v


try:  # bloqueo de archivo multiplataforma
    import fcntl

    def _lock_fh(fh):
        fcntl.flock(fh, fcntl.LOCK_EX)

    def _unlock_fh(fh):
        fcntl.flock(fh, fcntl.LOCK_UN)
except ImportError:  # Windows
    import msvcrt

    def _lock_fh(fh):
        fh.write("0"); fh.flush(); fh.seek(0)
        msvcrt.locking(fh.fileno(), msvcrt.LK_LOCK, 1)

    def _unlock_fh(fh):
        fh.seek(0)
        msvcrt.locking(fh.fileno(), msvcrt.LK_UNLCK, 1)


class ExcelRepository:
    def __init__(self, path: Path, hoja: str, backup_dir: Path, max_backups: int = 50,
                 columnas_fecha=(), columnas_no_editables=()):
        self.path, self.hoja = Path(path), hoja
        self.backup_dir, self.max_backups = Path(backup_dir), max_backups
        self.columnas_fecha = set(columnas_fecha)
        self.columnas_no_editables = set(columnas_no_editables)
        self._lock = threading.RLock()
        self._cache = None  # (mtime_ns, size, data)
        self.backup_dir.mkdir(parents=True, exist_ok=True)
        self.path.parent.mkdir(parents=True, exist_ok=True)

    # ------------------------------------------------------------------ lectura
    def _parse(self, wb):
        if self.hoja not in wb.sheetnames:
            raise ValidationFailed(f"La hoja '{self.hoja}' no existe. Hojas: {wb.sheetnames}")
        ws = wb[self.hoja]
        header_row, best = 1, 0
        for r in range(1, min(ws.max_row, 15) + 1):  # encabezado = fila con más textos
            n = sum(1 for c in ws[r] if isinstance(c.value, str) and c.value.strip())
            if n > best:
                header_row, best = r, n
        cols = {}  # nombre real -> índice de columna (1-based)
        for c in ws[header_row]:
            if isinstance(c.value, str) and c.value.strip():
                cols[c.value.strip()] = c.column
        rows = []
        for r in range(header_row + 1, ws.max_row + 1):
            rec = {n: clean(ws.cell(r, i).value) for n, i in cols.items()}
            if not any(v is not None for v in rec.values()):
                continue
            rows.append((r, rec))
        return header_row, cols, rows

    def snapshot(self):
        """Datos vigentes del archivo; se re-leen solo si el archivo cambió."""
        with self._lock:
            if not self.path.exists():
                raise SinArchivo("No hay un archivo Excel cargado. Suba el archivo para comenzar.")
            st = self.path.stat()
            key = (st.st_mtime_ns, st.st_size)
            if self._cache and self._cache[0] == key:
                return self._cache[1]
            wb = openpyxl.load_workbook(self.path, data_only=True)
            header_row, cols, rows = self._parse(wb)
            wb.close()
            data = {"header_row": header_row, "columns": list(cols), "rows": rows,
                    "file_version": f"{st.st_mtime_ns}-{st.st_size}"}
            self._cache = (key, data)
            return data

    @staticmethod
    def row_version(rec: dict) -> str:
        blob = json.dumps({k: to_json(v) for k, v in rec.items()}, sort_keys=True, default=str)
        return hashlib.sha1(blob.encode()).hexdigest()[:12]

    # ----------------------------------------------------------------- escritura
    @contextmanager
    def _file_lock(self):
        lockpath = self.path.with_suffix(".lock")
        with self._lock, open(lockpath, "w") as fh:
            _lock_fh(fh)
            try:
                yield
            finally:
                _unlock_fh(fh)

    def coerce(self, columna: str, valor):
        """Convierte lo recibido por la API al tipo que corresponde a la columna."""
        if valor is None or (isinstance(valor, str) and not valor.strip()):
            return None
        if columna in self.columnas_fecha:
            if isinstance(valor, datetime):
                return valor
            try:
                return datetime.fromisoformat(str(valor).strip()[:10])
            except ValueError:
                raise ValidationFailed(f"'{columna}' debe ser una fecha AAAA-MM-DD (recibido: {valor!r})")
        if isinstance(valor, str):
            return valor.strip()
        return valor

    def apply_changes(self, changes: list[dict], validator=None):
        """Aplica cambios atómicamente.

        changes: [{"row": int, "version": str|None, "set": {col: valor}}]
        Devuelve lista de diffs [{row, campo, anterior, nuevo}].
        `validator(rows_after)` puede lanzar ValidationFailed para rechazar el lote.
        """
        with self._file_lock():
            self._cache = None
            snap = self.snapshot()
            by_row = {r: rec for r, rec in snap["rows"]}
            cols = set(snap["columns"])
            diffs, plan = [], []
            for ch in changes:
                row = ch["row"]
                if row not in by_row:
                    raise NotFound(f"La fila {row} ya no existe en el Excel")
                actual = by_row[row]
                if ch.get("version") and ch["version"] != self.row_version(actual):
                    raise Conflict("El registro fue modificado por otro usuario o en el Excel. Recargue e intente de nuevo.",
                                   row=row)
                for col, val in ch["set"].items():
                    if col not in cols:
                        raise ValidationFailed(f"La columna '{col}' no existe en el Excel")
                    if col in self.columnas_no_editables:
                        raise ValidationFailed(f"La columna '{col}' no es editable")
                    nuevo = self.coerce(col, val)
                    if clean(actual.get(col)) != nuevo:
                        diffs.append({"row": row, "campo": col, "anterior": actual.get(col), "nuevo": nuevo})
                        plan.append((row, col, nuevo))
            if not plan:
                return []
            if validator:
                after = {r: dict(rec) for r, rec in snap["rows"]}
                for row, col, nuevo in plan:
                    after[row][col] = nuevo
                validator(after)
            self._backup()
            self._write(plan, snap)
            self._cache = None
            return diffs

    def _backup(self):
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        shutil.copy2(self.path, self.backup_dir / f"{self.path.stem}_{stamp}{self.path.suffix}")
        backups = sorted(self.backup_dir.glob(f"{self.path.stem}_*{self.path.suffix}"))
        for old in backups[:-self.max_backups]:
            old.unlink(missing_ok=True)

    def _write(self, plan, snap):
        wb = openpyxl.load_workbook(self.path)  # con fórmulas/formatos, no data_only
        ws = wb[self.hoja]
        _, cols, _ = self._parse(wb)
        sheets_before = [(s.title, s.sheet_state) for s in wb.worksheets]
        for row, col, nuevo in plan:
            cell = ws.cell(row, cols[col])
            cell.value = nuevo
            if isinstance(nuevo, datetime) and cell.number_format == "General":
                cell.number_format = self._date_format(ws, cols[col], snap["header_row"])
        tmp = self.path.with_name(f".{self.path.stem}.tmp{self.path.suffix}")
        wb.save(tmp)
        wb.close()
        try:
            self._verify(tmp, snap, sheets_before, plan)
            try:
                os.replace(tmp, self.path)  # reemplazo atómico
            except PermissionError:
                raise IntegrityError("No se pudo guardar: el archivo Excel está abierto en otro programa. Ciérrelo e intente de nuevo.")
        finally:
            tmp.unlink(missing_ok=True)

    @staticmethod
    def _date_format(ws, col_idx, header_row):
        for r in range(header_row + 1, ws.max_row + 1):
            c = ws.cell(r, col_idx)
            if isinstance(c.value, datetime) and c.number_format != "General":
                return c.number_format
        return "yyyy-mm-dd"

    def _verify(self, tmp, snap, sheets_before, plan):
        """Integridad: mismas hojas/estado, mismos encabezados, mismo nº de filas y valores esperados."""
        wb = openpyxl.load_workbook(tmp, data_only=True)
        try:
            if [(s.title, s.sheet_state) for s in wb.worksheets] != sheets_before:
                raise IntegrityError("La estructura de hojas cambió; se canceló la escritura")
            header_row, cols, rows = self._parse(wb)
            if list(cols) != snap["columns"] or header_row != snap["header_row"]:
                raise IntegrityError("Los encabezados cambiaron; se canceló la escritura")
            if len(rows) != len(snap["rows"]):
                raise IntegrityError("El número de registros cambió; se canceló la escritura")
            got = {r: rec for r, rec in rows}
            for row, col, nuevo in plan:
                if clean(got[row][col]) != nuevo:
                    raise IntegrityError(f"Verificación fallida en fila {row}, columna {col}")
        finally:
            wb.close()
