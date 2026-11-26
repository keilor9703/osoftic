"""Motor de partes: cinco cifras por categoría, calculado dinámicamente."""
from ..core.errors import NotFound, ValidationFailed
from .reglas import Reglas, norm


def contar(registros: list[dict], reglas: Reglas) -> dict:
    cuentas = {c.id: 0 for c in reglas.categorias}
    sin = 0
    for r in registros:
        if r["categoria"] is None:
            sin += 1
        else:
            cuentas[r["categoria"]] += 1
    valores = [cuentas[c.id] for c in reglas.categorias]
    return {
        "texto": "-".join(str(v) for v in valores),
        "valores": valores,
        "categorias": [{"id": c.id, "nombre": c.nombre, "cantidad": cuentas[c.id]} for c in reglas.categorias],
        "total": len(registros),
        "sin_clasificar": sin,  # grados no reconocidos: no entran en las 5 cifras
    }


def criterios(reglas: Reglas) -> list[dict]:
    return [{"id": p["id"], "nombre": p["nombre"], "descripcion": p.get("descripcion"),
             "parametro": p.get("parametro")} for p in reglas.partes.values()]


def _valor_campo(r: dict, campo: str, reglas: Reglas):
    return r["datos"].get(reglas.columnas.get(campo, campo))


def filtrar(registros: list[dict], criterio: dict, valor: str | None, reglas: Reglas) -> list[dict]:
    f = criterio.get("filtros", {})
    out = registros
    if "disponible" in f:
        out = [r for r in out if r["disponible"] == f["disponible"]]
    if "con_novedad" in f:
        out = [r for r in out if r["con_novedad"] == f["con_novedad"]]
    if "tipos" in f:
        t = set(f["tipos"])
        out = [r for r in out if r["con_novedad"] and r["novedad"]["tipo"] in t]
    if criterio.get("parametro"):
        if valor is None:
            raise ValidationFailed(f"El criterio '{criterio['id']}' requiere un valor ({criterio['parametro']})")
        v = norm(valor)
        out = [r for r in out if norm(_valor_campo(r, criterio["parametro"], reglas)) == v]
    return out


def consultar(registros, reglas: Reglas, criterio_id: str, valor: str | None = None) -> dict:
    crit = reglas.partes.get(criterio_id)
    if not crit:
        raise NotFound(f"Criterio de parte desconocido: {criterio_id}")
    sel = filtrar(registros, crit, valor, reglas)
    # Relación agrupada como el parte: por categoría (orden de las 5 cifras) y luego orden del Excel
    orden = {c.id: i for i, c in enumerate(reglas.categorias)}
    sel = sorted(sel, key=lambda r: (orden.get(r["categoria"], 99), r["_row"]))
    parametro = crit.get("parametro")
    valores = None
    if parametro:
        vals = {}
        for r in registros:
            x = _valor_campo(r, parametro, reglas)
            if x is not None:
                vals[x] = vals.get(x, 0) + 1
        valores = sorted(vals.items())
    return {
        "criterio": {"id": crit["id"], "nombre": crit["nombre"], "descripcion": crit.get("descripcion"),
                     "parametro": parametro, "valor": valor},
        "parte": contar(sel, reglas),
        "valores_disponibles": [{"valor": k, "cantidad": n} for k, n in valores] if valores is not None else None,
        "funcionarios": sel,
    }
