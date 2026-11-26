"""Filtros combinables compartidos por panel, personal, novedades y partes.

Semántica: varios valores dentro de un campo se combinan con O (A|B = turno A o B);
campos distintos se combinan con Y (grupo GUSOF Y turno A Y categoría oficiales ...).
Los valores múltiples se separan con '|' (las novedades pueden contener comas).
"""
from dataclasses import dataclass, field

from .reglas import Reglas, norm

CAMPOS = ("grado", "categoria", "grupo", "aptitud", "turno", "novedad", "novedad_tipo", "estado_novedad")


def _lista(v: str | None) -> list[str]:
    return [x.strip() for x in v.split("|") if x.strip()] if v else []


@dataclass
class Filtros:
    q: str | None = None
    disponible: bool | None = None
    valores: dict = field(default_factory=dict)  # campo -> [valores]

    def activos(self) -> dict:
        d = {k: v for k, v in self.valores.items() if v}
        if self.q:
            d["q"] = self.q
        if self.disponible is not None:
            d["disponible"] = self.disponible
        return d


def construir(q=None, grado=None, categoria=None, grupo=None, aptitud=None, turno=None, novedad=None,
              novedad_tipo=None, estado_novedad=None, disponible=None) -> Filtros:
    disp = None
    if disponible in ("true", "false"):
        disp = disponible == "true"
    vals = {"grado": grado, "categoria": categoria, "grupo": grupo, "aptitud": aptitud, "turno": turno,
            "novedad": novedad, "novedad_tipo": novedad_tipo, "estado_novedad": estado_novedad}
    return Filtros(q=q or None, disponible=disp, valores={k: _lista(v) for k, v in vals.items()})


def aplicar(registros: list[dict], f: Filtros, reglas: Reglas) -> list[dict]:
    c = reglas.columnas
    out = registros
    if f.q:
        t = norm(f.q)
        out = [r for r in out if t in norm(r["datos"].get(c["nombre"])) or t in norm(r["datos"].get(c["cedula"]))]
    for campo in ("grado", "grupo", "aptitud", "turno"):
        vs = {norm(v) for v in f.valores.get(campo, [])}
        if vs:
            col = c[campo]
            out = [r for r in out if norm(r["datos"].get(col)) in vs]
    if f.valores.get("categoria"):
        vs = set(f.valores["categoria"])
        out = [r for r in out if r["categoria"] in vs]
    nov = f.valores.get("novedad")
    if nov:
        textos = {norm(v) for v in nov if v not in ("con", "sin")}
        con, sin = "con" in nov, "sin" in nov
        out = [r for r in out if (con and r["novedad"]["texto"]) or (sin and not r["novedad"]["texto"])
               or norm(r["novedad"]["texto"]) in textos]
    if f.valores.get("novedad_tipo"):
        vs = set(f.valores["novedad_tipo"])
        out = [r for r in out if r["novedad"]["tipo"] in vs]
    if f.valores.get("estado_novedad"):
        vs = set(f.valores["estado_novedad"])
        out = [r for r in out if r["novedad"]["estado"] in vs]
    if f.disponible is not None:
        out = [r for r in out if r["disponible"] == f.disponible]
    return out
