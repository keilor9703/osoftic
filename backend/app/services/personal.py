"""Consulta y edición del personal."""
from ..core.errors import ValidationFailed
from .context import Context
from .reglas import norm


def _sort_key(v):
    if v is None:
        return (1, "")
    return (0, v if isinstance(v, (int, float)) else norm(v))


def listar(ctx: Context, registros: list[dict], *, q=None, grado=None, categoria=None, grupo=None,
           aptitud=None, turno=None, novedad=None, novedad_tipo=None, disponible=None,
           estado_novedad=None, sort=None, order="asc", page=1, size=25) -> dict:
    c = ctx.reglas.columnas
    out = registros
    if q:
        t = norm(q)
        out = [r for r in out if t in norm(r["datos"].get(c["nombre"])) or t in norm(r["datos"].get(c["cedula"]))]
    def eq(col, val):
        return lambda r: norm(r["datos"].get(col)) == norm(val)
    for col, val in (("grado", grado), ("grupo", grupo), ("aptitud", aptitud), ("turno", turno)):
        if val:
            out = list(filter(eq(c[col], val), out))
    if categoria:
        out = [r for r in out if r["categoria"] == categoria]
    if novedad == "con":
        out = [r for r in out if r["novedad"]["texto"]]
    elif novedad == "sin":
        out = [r for r in out if not r["novedad"]["texto"]]
    elif novedad:
        out = [r for r in out if norm(r["novedad"]["texto"]) == norm(novedad)]
    if novedad_tipo:
        out = [r for r in out if r["novedad"]["tipo"] == novedad_tipo]
    if estado_novedad:
        out = [r for r in out if r["novedad"]["estado"] == estado_novedad]
    if disponible is not None:
        out = [r for r in out if r["disponible"] == disponible]
    if sort:
        if sort not in ctx.columnas:
            raise ValidationFailed(f"No se puede ordenar por '{sort}'")
        if sort == c["grado"]:  # el grado se ordena por jerarquía, no alfabéticamente
            out = sorted(out, key=lambda r: (r["rango"], r["_row"]), reverse=(order == "desc"))
        else:
            out = sorted(out, key=lambda r: _sort_key(r["datos"].get(sort)), reverse=(order == "desc"))
    total = len(out)
    size = max(1, min(size, 500))
    ini = (max(page, 1) - 1) * size
    return {"total": total, "page": page, "size": size, "items": out[ini:ini + size]}


def facetas(ctx: Context, registros: list[dict]) -> dict:
    c = ctx.reglas.columnas
    def vals(col, jerarquico=False):
        s = {}
        for r in registros:
            v = r["datos"].get(col)
            if v is not None:
                s[v] = s.get(v, 0) + 1
        items = s.items() if jerarquico else sorted(s.items(), key=lambda x: str(x[0]))  # registros ya vienen en jerarquía
        return [{"valor": k, "cantidad": n} for k, n in items]
    novs = {}
    for r in registros:
        if r["novedad"]["texto"]:
            novs[r["novedad"]["texto"]] = novs.get(r["novedad"]["texto"], 0) + 1
    return {
        "grado": vals(c["grado"], True), "grupo": vals(c["grupo"]), "aptitud": vals(c["aptitud"]),
        "turno": vals(c["turno"]),
        "novedad": [{"valor": k, "cantidad": n} for k, n in sorted(novs.items())],
        "novedad_tipo": [{"valor": t["id"], "nombre": t["nombre"]} for t in ctx.reglas.tipos.values()],
        "categoria": [{"valor": k.id, "nombre": k.nombre} for k in ctx.reglas.categorias],
        "columnas": ctx.columnas,
    }


def _validar_lote(ctx: Context, id_actual: str):
    c = ctx.reglas.columnas
    def v(after: dict):
        ceds = [str(r.get(c["cedula"])) for r in after.values() if r.get(c["cedula"]) is not None]
        if len(ceds) != len(set(ceds)):
            raise ValidationFailed("La cédula ya existe en otro funcionario (no se permiten duplicados)")
        for r in after.values():
            if r.get(c["nombre"]) is None and r.get(c["grado"]) is not None:
                raise ValidationFailed("El nombre del funcionario no puede quedar vacío")
    return v


def actualizar(ctx: Context, id_: str, version: str | None, cambios: dict, usuario: str, accion="edicion") -> dict:
    reg = ctx.obtener(id_)
    diffs = ctx.repo.apply_changes([{"row": reg["_row"], "version": version, "set": cambios}],
                                   validator=_validar_lote(ctx, id_))
    if diffs:
        ctx.audit.registrar(usuario, accion, reg["id"], ctx.nombre_de(reg), diffs)
    nuevo_id = id_
    if ctx.reglas.columnas["cedula"] in cambios:
        nuevo_id = str(cambios[ctx.reglas.columnas["cedula"]]).strip() or id_
    return {"cambios": len(diffs), "funcionario": ctx.obtener(nuevo_id)}
