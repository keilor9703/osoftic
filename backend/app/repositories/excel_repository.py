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
    """Fecha sola -> 'AAAA-MM-DD'. Fecha con hora -> 'AAAA-MM-DDTHH:MM' (no se pierde la hora)."""
    if isinstance(v, datetime):
        return v.isoformat(timespec="minutes") if (v.hour or v.minute) else v.date().isoformat()
    if isinstance(v, date):
        return v.isoformat()
    return v


def parse_fecha_hora(v) -> datetime | None:
    """Acepta 'AAAA-MM-DD', 'AAAA-MM-DDTHH:MM' o 'AAAA-MM-DD HH:MM'. Devuelve None si está vacío; ValueError si es inválido."""
    if v is None or (isinstance(v, str) and not v.strip()):
        return None
    if isinstance(v, datetime):
        return v.replace(second=0, microsecond=0)
    if isinstance(v, date):
        return datetime(v.year, v.month, v.day)
    s = str(v).strip().replace(" ", "T")
    if len(s) == 10:
        return datetime.fromisoformat(s)
    return datetime.fromisoformat(s[:16]).replace(second=0, microsecond=0)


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
            try:
                return parse_fecha_hora(valor)
            except ValueError:
                raise ValidationFailed(f"'{columna}' debe ser una fecha AAAA-MM-DD o AAAA-MM-DD HH:MM (recibido: {valor!r})")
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

    # ----------------------------------------------------------- filas completas
    def _guardar_con_verificacion(self, wb, snap, sheets_before, plan, delta_filas, esperado=None):
        tmp = self.path.with_name(f".{self.path.stem}.tmp{self.path.suffix}")
        wb.save(tmp)
        wb.close()
        try:
            self._verify(tmp, snap, sheets_before, plan, delta_filas, esperado)
            try:
                os.replace(tmp, self.path)
            except PermissionError:
                raise IntegrityError("No se pudo guardar: el archivo Excel está abierto en otro programa. Ciérrelo e intente de nuevo.")
        finally:
            tmp.unlink(missing_ok=True)

    def append_row(self, values: dict, validator=None) -> int:
        """Agrega un registro al final del bloque de datos, con el formato de la fila anterior. No altera columnas."""
        from copy import copy
        with self._file_lock():
            self._cache = None
            snap = self.snapshot()
            cols = set(snap["columns"])
            for c in values:
                if c not in cols:
                    raise ValidationFailed(f"La columna '{c}' no existe en el Excel")
            vals = {c: self.coerce(c, v) for c, v in values.items()}
            vals = {c: v for c, v in vals.items() if v is not None}
            last = max(r for r, _ in snap["rows"])
            nueva = last + 1
            if validator:
                after = {r: dict(rec) for r, rec in snap["rows"]}
                after[nueva] = {c: vals.get(c) for c in snap["columns"]}
                validator(after)
            self._backup()
            wb = openpyxl.load_workbook(self.path)
            ws = wb[self.hoja]
            _, idx, _ = self._parse(wb)
            sheets_before = [(s.title, s.sheet_state) for s in wb.worksheets]
            for nombre, ci in idx.items():
                src, dst = ws.cell(last, ci), ws.cell(nueva, ci)
                if src.has_style:
                    dst._style = copy(src._style)
                dst.value = vals.get(nombre)
                if isinstance(dst.value, datetime):
                    self._formato_fecha(dst, dst.value, ws, ci, snap["header_row"])
            plan = [(nueva, c, v) for c, v in vals.items()]
            self._guardar_con_verificacion(wb, snap, sheets_before, plan, +1)
            self._cache = None
            return nueva

    def delete_row(self, row: int, version: str | None, numerar: str | None = None) -> dict:
        """Elimina un registro: los siguientes suben una fila (solo valores; el formato y rangos no cambian)."""
        with self._file_lock():
            self._cache = None
            snap = self.snapshot()
            by_row = {r: rec for r, rec in snap["rows"]}
            if row not in by_row:
                raise NotFound(f"La fila {row} ya no existe en el Excel")
            if version and version != self.row_version(by_row[row]):
                raise Conflict("El registro fue modificado por otro usuario o en el Excel. Recargue e intente de nuevo.", row=row)
            eliminado = dict(by_row[row])
            self._backup()
            wb = openpyxl.load_workbook(self.path)
            ws = wb[self.hoja]
            _, idx, _ = self._parse(wb)
            sheets_before = [(s.title, s.sheet_state) for s in wb.worksheets]
            last = max(by_row)
            for r in range(row, last):
                for nombre, ci in idx.items():
                    v = ws.cell(r + 1, ci).value
                    if nombre == numerar and isinstance(v, (int, float)) and not isinstance(v, bool):
                        v = int(v) - 1                      # la numeración sigue continua
                    ws.cell(r, ci).value = v
            for ci in idx.values():
                ws.cell(last, ci).value = None
            resto = [{k: v for k, v in rec.items() if k != numerar} for r, rec in snap["rows"] if r != row]

            def esperado(rows_after):
                got = [{k: v for k, v in rec.items() if k != numerar} for _, rec in rows_after]
                return [{k: clean(v) for k, v in d.items()} for d in got] == [{k: clean(v) for k, v in d.items()} for d in resto]
            self._guardar_con_verificacion(wb, snap, sheets_before, [], -1, esperado)
            self._cache = None
            return eliminado

    def _formato_fecha(self, cell, valor: datetime, ws, ci, header_row):
        """Fecha sola: conserva el formato de la columna. Fecha con hora: 'dd/mm/yyyy hh:mm' para que la hora se vea."""
        fmt = cell.number_format
        por_defecto = fmt in ("General", "yyyy-mm-dd h:mm:ss")     # openpyxl pone el segundo al asignar un datetime
        if valor.hour or valor.minute:
            if por_defecto or "h" not in fmt.lower():
                cell.number_format = "dd/mm/yyyy hh:mm"
        elif por_defecto:
            cell.number_format = self._date_format(ws, ci, header_row)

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
            if isinstance(nuevo, datetime):
                self._formato_fecha(cell, nuevo, ws, cols[col], snap["header_row"])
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

    def _verify(self, tmp, snap, sheets_before, plan, delta_filas=0, esperado=None):
        """Integridad: mismas hojas/estado, mismos encabezados, mismo nº de filas y valores esperados."""
        wb = openpyxl.load_workbook(tmp, data_only=True)
        try:
            if [(s.title, s.sheet_state) for s in wb.worksheets] != sheets_before:
                raise IntegrityError("La estructura de hojas cambió; se canceló la escritura")
            header_row, cols, rows = self._parse(wb)
            if list(cols) != snap["columns"] or header_row != snap["header_row"]:
                raise IntegrityError("Los encabezados cambiaron; se canceló la escritura")
            if len(rows) != len(snap["rows"]) + delta_filas:
                raise IntegrityError("El número de registros no es el esperado; se canceló la escritura")
            if esperado is not None and esperado(rows) is False:
                raise IntegrityError("Los datos no coinciden con lo esperado tras la operación; se canceló la escritura")
            got = {r: rec for r, rec in rows}
            for row, col, nuevo in plan:
                if clean(got[row][col]) != nuevo:
                    raise IntegrityError(f"Verificación fallida en fila {row}, columna {col}")
        finally:
            wb.close()
