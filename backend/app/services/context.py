"""Contenedor de dependencias (repositorios + reglas) y acceso a registros enriquecidos."""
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

    def registros(self, hoy: date | None = None) -> list[dict]:
        hoy = hoy or date.today()
        snap = self.repo.snapshot()
        c = self.reglas.columnas
        out = [enriquecer(r, rec, self.reglas, hoy) for r, rec in snap["rows"]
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
