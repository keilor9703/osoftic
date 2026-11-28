"""Gestión de novedades: registrar, modificar, actualizar días y finalizar."""
from datetime import date, datetime, timedelta

from ..core.errors import ValidationFailed
from . import personal
from .context import Context


def _fecha(v, campo):
    if v in (None, ""):
        return None
    try:
        return datetime.fromisoformat(str(v)[:10]).date()
    except ValueError:
        raise ValidationFailed(f"'{campo}' debe ser AAAA-MM-DD")


def guardar(ctx: Context, id_: str, version, usuario: str, *, texto: str, inicio=None, dias=None, fin=None,
            accion="novedad_registrada", hoy=None) -> dict:
    """Registra/modifica la novedad de un funcionario. Acción explícita del usuario."""
    c = ctx.reglas.columnas
    texto = (texto or "").strip()
    if not texto:
        raise ValidationFailed("El tipo/descripción de la novedad es obligatorio")
    inicio, fin = _fecha(inicio, "inicio"), _fecha(fin, "fin")
    if dias in (None, ""):
        dias = None
    else:
        try:
            dias = int(dias)
        except (TypeError, ValueError):
            raise ValidationFailed("Los días de la novedad deben ser un número entero")
        if dias < 0:
            raise ValidationFailed("Los días no pueden ser negativos")
    if inicio and dias is not None and fin is None:
        fin = inicio + timedelta(days=dias)  # misma convención del Excel: PRESENTACIÓN = INICIO + DIAS
    if inicio and fin and fin < inicio:
        raise ValidationFailed("La fecha de fin no puede ser anterior al inicio")
    cambios = {c["novedad"]: texto, c["novedad_inicio"]: inicio.isoformat() if inicio else None,
               c["novedad_dias"]: dias, c["novedad_fin"]: fin.isoformat() if fin else None}
    return personal.actualizar(ctx, id_, version, cambios, usuario, accion, hoy)


def finalizar(ctx: Context, id_: str, version, usuario: str, hoy=None) -> dict:
    c = ctx.reglas.columnas
    reg = ctx.obtener(id_)
    if not reg["novedad"]["texto"]:
        raise ValidationFailed("El funcionario no tiene una novedad que finalizar")
    cambios = {c["novedad"]: None, c["novedad_inicio"]: None, c["novedad_dias"]: None, c["novedad_fin"]: None}
    return personal.actualizar(ctx, id_, version, cambios, usuario, "novedad_finalizada", hoy)


def listar(ctx: Context, registros, *, tipo=None, estado=None, q=None, sort="jerarquia", order="asc") -> dict:
    items = [r for r in registros if r["novedad"]["texto"]]
    if tipo:
        items = [r for r in items if r["novedad"]["tipo"] == tipo]
    if estado == "activas":
        items = [r for r in items if r["novedad"]["vigente"]]
    elif estado:
        items = [r for r in items if r["novedad"]["estado"] == estado]
    if q:
        from .reglas import norm
        t = norm(q)
        items = [r for r in items if t in norm(r["datos"].get(ctx.reglas.columnas["nombre"])) or t in norm(r["novedad"]["texto"])]
    key = {"fin": lambda r: (r["novedad"]["fin"] is None, r["novedad"]["fin"] or ""),
           "tipo": lambda r: r["novedad"]["tipo"] or "",
           "nombre": lambda r: r["datos"].get(ctx.reglas.columnas["nombre"]) or ""}.get(sort)
    if key:
        items.sort(key=key, reverse=(order == "desc"))
    return {"total": len(items), "items": items}
