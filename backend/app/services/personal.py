"""Consulta y edición del personal."""
from ..core.errors import ValidationFailed
from .context import Context
from .reglas import norm


def _sort_key(v):
    if v is None:
        return (1, "")
    return (0, v if isinstance(v, (int, float)) else norm(v))


def listar(ctx: Context, registros: list[dict], *, sort=None, order="asc", page=1, size=25) -> dict:
    """Ordena y pagina registros YA filtrados (ver services.filtros). Incluye el parte del conjunto filtrado."""
    c = ctx.reglas.columnas
    out = registros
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
    return {"total": total, "page": page, "size": size, "items": out[ini:ini + size],
            "parte": resumen_partes(ctx, registros)}


def resumen_partes(ctx: Context, registros: list[dict]) -> dict:
    """Los tres partes institucionales calculados sobre el conjunto dado."""
    from . import partes
    R = ctx.reglas
    return {"efectiva": partes.contar(registros, R),
            "disponible": partes.contar([r for r in registros if r["disponible"]], R),
            "novedades": partes.contar([r for r in registros if r["con_novedad"]], R)}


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


def actualizar(ctx: Context, id_: str, version: str | None, cambios: dict, usuario: str, accion="edicion", hoy=None) -> dict:
    reg = ctx.obtener(id_)
    diffs = ctx.repo.apply_changes([{"row": reg["_row"], "version": version, "set": cambios}],
                                   validator=_validar_lote(ctx, id_))
    if diffs:
        ctx.audit.registrar(usuario, accion, reg["id"], ctx.nombre_de(reg), diffs)
    nuevo_id = id_
    if ctx.reglas.columnas["cedula"] in cambios:
        nuevo_id = str(cambios[ctx.reglas.columnas["cedula"]]).strip() or id_
    return {"cambios": len(diffs), "funcionario": ctx.obtener(nuevo_id, hoy)}  # evaluado en la fecha de corte elegida


# ===================================================== alta, baja (desactivar) y eliminación de personal
def _solo_digitos(v):
    s = str(v).strip()
    return int(s) if s.isdigit() else v


def crear(ctx: Context, datos: dict, usuario: str, hoy=None) -> dict:
    """Agrega un funcionario al final del Excel (acción explícita). No agrega ni renombra columnas."""
    c = ctx.reglas.columnas
    datos = {k: (v.strip() if isinstance(v, str) else v) for k, v in datos.items() if v not in (None, "") and not (isinstance(v, str) and not v.strip())}
    faltan = [etq for etq, col in (("grado", c["grado"]), ("nombre", c["nombre"]), ("cédula", c["cedula"])) if not datos.get(col)]
    if faltan:
        raise ValidationFailed(f"Faltan datos obligatorios: {', '.join(faltan)}")
    if not str(datos[c["cedula"]]).isdigit():
        raise ValidationFailed("La cédula debe contener solo números")
    for k in (c["cedula"], "CELULAR"):
        if k in datos:
            datos[k] = _solo_digitos(datos[k])
    datos[c["nombre"]] = str(datos[c["nombre"]]).upper()
    datos[c["grado"]] = str(datos[c["grado"]]).upper()
    num = c.get("numero")
    if num:
        existentes = [r["datos"].get(num) for r in ctx.registros(hoy, inactivos="todos")]
        datos[num] = max([int(x) for x in existentes if isinstance(x, (int, float))] or [0]) + 1
    # la fila recién creada no puede dejar cédulas repetidas
    ctx.repo.append_row(datos, validator=_validar_lote(ctx, ""))
    ced = str(datos[c["cedula"]])
    ctx.audit.registrar(usuario, "funcionario_creado", ced, datos[c["nombre"]],
                        [{"campo": k, "anterior": None, "nuevo": v} for k, v in datos.items()])
    reg = ctx.obtener(ced, hoy)
    avisos = []
    if reg["categoria"] is None:
        avisos.append(f"El grado «{datos[c['grado']]}» no está clasificado en las reglas: el funcionario queda fuera de las cinco cifras del parte")
    return {"funcionario": reg, "avisos": avisos}


def desactivar(ctx: Context, id_: str, motivo: str, usuario: str, hoy=None) -> dict:
    """Lo excluye de partes, listados y formaciones sin tocar el Excel (reversible)."""
    reg = ctx.obtener(id_, hoy)
    if not reg["activo"]:
        raise ValidationFailed("El funcionario ya está inactivo")
    motivo = (motivo or "").strip()
    if not motivo:
        raise ValidationFailed("Indique el motivo de la desactivación (traslado, retiro, etc.)")
    from ..core import clock
    dia = (hoy or clock.ahora())
    ctx.inactivos.desactivar(reg["id"], motivo, usuario, (dia.date() if hasattr(dia, "hour") else dia).isoformat())
    ctx.audit.registrar(usuario, "funcionario_desactivado", reg["id"], ctx.nombre_de(reg), [{"campo": "ESTADO", "anterior": "activo", "nuevo": f"inactivo · {motivo}"}])
    return {"funcionario": ctx.obtener(id_, hoy)}


def reactivar(ctx: Context, id_: str, usuario: str, hoy=None) -> dict:
    reg = ctx.obtener(id_, hoy)
    if reg["activo"]:
        raise ValidationFailed("El funcionario ya está activo")
    ctx.inactivos.reactivar(reg["id"])
    ctx.audit.registrar(usuario, "funcionario_reactivado", reg["id"], ctx.nombre_de(reg), [{"campo": "ESTADO", "anterior": "inactivo", "nuevo": "activo"}])
    return {"funcionario": ctx.obtener(id_, hoy)}


def eliminar(ctx: Context, id_: str, version: str | None, usuario: str) -> dict:
    """Elimina DEFINITIVAMENTE la fila del Excel (queda un respaldo previo y el detalle en auditoría)."""
    reg = ctx.obtener(id_)
    eliminado = ctx.repo.delete_row(reg["_row"], version, ctx.reglas.columnas.get("numero"))
    ctx.inactivos.reactivar(reg["id"])          # limpia cualquier marca de inactivo
    ctx.audit.registrar(usuario, "funcionario_eliminado", reg["id"], ctx.nombre_de(reg),
                        [{"campo": k, "anterior": v, "nuevo": None} for k, v in eliminado.items() if v is not None])
    return {"eliminado": reg["id"], "nombre": ctx.nombre_de(reg)}
