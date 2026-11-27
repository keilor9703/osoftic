"""Contenedor de dependencias (repositorios + reglas) y acceso a registros enriquecidos."""
import json
import os
from datetime import date

from ..core.config import Settings
from ..core.errors import NotFound, ValidationFailed
from ..repositories.audit_repository import AuditRepository
from ..repositories.excel_repository import ExcelRepository
from .enrich import enriquecer
from .reglas import Reglas, load_reglas


class Context:
    def __init__(self, s: Settings):
        self.settings = s
        self.reglas: Reglas = load_reglas(s.reglas_path)
        self.overrides_path = s.overrides_path or s.excel_path.parent / "reglas_novedades.json"
        self.formaciones_db = s.formaciones_db or s.audit_db.parent / "formaciones.db"
        self.reglas.overrides = self.leer_overrides()
        self.repo = ExcelRepository(s.excel_path, self.reglas.hoja, s.backup_dir, s.max_backups,
                                    self.reglas.columnas_fecha, self.reglas.columnas_no_editables)
        self.audit = AuditRepository(s.audit_db)
        if self.repo.path.exists():
            self._validar_columnas()

    def _validar_columnas(self):
        """Todas las columnas configuradas deben existir realmente en el Excel."""
        reales = set(self.repo.snapshot()["columns"])
        faltan = [v for v in self.reglas.columnas.values() if v not in reales]
        if faltan:
            raise ValidationFailed(f"Columnas configuradas que no existen en el Excel: {faltan}")

    @property
    def columnas(self) -> list[str]:
        return self.repo.snapshot()["columns"]

    def leer_overrides(self) -> dict:
        try:
            return json.loads(self.overrides_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}

    def guardar_overrides(self, overrides: dict) -> None:
        self.overrides_path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.overrides_path.with_suffix(".tmp")
        tmp.write_text(json.dumps(overrides, ensure_ascii=False, indent=1), encoding="utf-8")
        os.replace(tmp, self.overrides_path)
        self.reglas.overrides = overrides

    def registros(self, hoy: date | None = None, reglas: Reglas | None = None) -> list[dict]:
        hoy = hoy or date.today()
        reglas = reglas or self.reglas
        snap = self.repo.snapshot()
        c = self.reglas.columnas
        out = [enriquecer(r, rec, reglas, hoy) for r, rec in snap["rows"]
               if rec.get(c["nombre"]) is not None or rec.get(c["grado"]) is not None]
        # Orden institucional por jerarquía; dentro del grado, el orden del Excel
        out.sort(key=lambda r: (r["rango"], r["_row"]))
        return out

    def obtener(self, id_: str, hoy: date | None = None) -> dict:
        for r in self.registros(hoy):
            if r["id"] == id_:
                return r
        raise NotFound(f"Funcionario no encontrado: {id_}")

    def nombre_de(self, reg: dict) -> str:
        return reg["datos"].get(self.reglas.columnas["nombre"]) or ""
