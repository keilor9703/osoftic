"""Contenedor de dependencias (repositorios + reglas) y acceso a registros enriquecidos."""
import json
import os
from datetime import date

from ..core.clock import hoy as hoy_local

from ..core.config import Settings
from ..core.errors import NotFound, ValidationFailed
from ..repositories.audit_repository import AuditRepository
from ..repositories.excel_repository import ExcelRepository
from ..repositories.inactivos_repository import InactivosStore
from .enrich import enriquecer
from .reglas import Reglas, load_reglas


class Context:
    def __init__(self, s: Settings):
        self.settings = s
        self.reglas: Reglas = load_reglas(s.reglas_path)
        self.overrides_path = s.overrides_file
        self.formaciones_db = s.formaciones_file
        self.syncer = None
        self.inactivos = InactivosStore(s.inactivos_file)
        self.reglas.overrides, self.reglas.tipos_cfg = self.leer_editables()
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

    def leer_editables(self) -> tuple[dict, dict]:
        try:
            d = json.loads(self.overrides_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}, {}
        if "novedades" in d or "tipos" in d:
            return d.get("novedades", {}), d.get("tipos", {})
        return d, {}          # formato anterior: solo excepciones por texto

    def guardar_editables(self, overrides: dict, tipos_cfg: dict) -> None:
        self.overrides_path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.overrides_path.with_suffix(".tmp")
        tmp.write_text(json.dumps({"novedades": overrides, "tipos": tipos_cfg}, ensure_ascii=False, indent=1), encoding="utf-8")
        os.replace(tmp, self.overrides_path)
        self.reglas.overrides, self.reglas.tipos_cfg = overrides, tipos_cfg

    def registros(self, hoy: date | None = None, reglas: Reglas | None = None, inactivos: str = "no") -> list[dict]:
        """inactivos: 'no' (por defecto: solo personal activo), 'solo' o 'todos'."""
        hoy = hoy or hoy_local()
        reglas = reglas or self.reglas
        snap = self.repo.snapshot()
        c = self.reglas.columnas
        out = [enriquecer(r, rec, reglas, hoy) for r, rec in snap["rows"]
               if rec.get(c["nombre"]) is not None or rec.get(c["grado"]) is not None]
        # Orden institucional por jerarquía; dentro del grado, el orden del Excel
        out.sort(key=lambda r: (r["rango"], r["_row"]))
        baja = self.inactivos.todos()
        for r in out:
            r["activo"] = r["id"] not in baja
            r["baja"] = baja.get(r["id"])
        if inactivos == "no":
            return [r for r in out if r["activo"]]
        if inactivos == "solo":
            return [r for r in out if not r["activo"]]
        return out

    def obtener(self, id_: str, hoy: date | None = None) -> dict:
        for r in self.registros(hoy, inactivos="todos"):
            if r["id"] == id_:
                return r
        raise NotFound(f"Funcionario no encontrado: {id_}")

    def nombre_de(self, reg: dict) -> str:
        return reg["datos"].get(self.reglas.columnas["nombre"]) or ""
