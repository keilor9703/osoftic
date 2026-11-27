"""Formaciones: lista esperada, marcado en vivo y parte de presentes / faltantes."""
import io
import json
from datetime import date, datetime

import openpyxl
from openpyxl.styles import Font, PatternFill

from ..core.errors import NotFound, ValidationFailed
from ..repositories.formacion_repository import FormacionRepository
from . import filtros as flt, partes
from .context import Context

CAMPOS = ("categoria", "grado", "grupo", "turno", "aptitud")


def repo(ctx: Context) -> FormacionRepository:
    if not hasattr(ctx, "_form_repo"):
        ctx._form_repo = FormacionRepository(ctx.formaciones_db)
    return ctx._form_repo


def _persona(ctx: Context, r: dict, origen: str) -> dict:
    c = ctx.reglas.columnas
    d = r["datos"]
    return {"funcionario_id": r["id"], "nombre": d.get(c["nombre"]), "grado": d.get(c["grado"]), "categoria": r["categoria"],
            "grupo": d.get(c["grupo"]), "turno": d.get(c["turno"]), "novedad": r["novedad"]["texto"],
            "tipo_novedad": r["novedad"]["tipo"], "rango": r["rango"], "fila": r["_row"], "origen": origen}


def _fecha(v) -> date:
    try:
        return datetime.fromisoformat(str(v)[:10]).date()
    except ValueError:
        raise ValidationFailed("La fecha de la formación debe ser AAAA-MM-DD")


def crear(ctx: Context, nombre: str, fecha: str, descripcion: str | None, filtros: dict, usuario: str) -> dict:
    nombre = (nombre or "").strip()
    if not nombre:
        raise ValidationFailed("La formación necesita un nombre")
    dia = _fecha(fecha)
    vals = {k: [str(x) for x in v] for k, v in (filtros or {}).items() if k in CAMPOS and v}
    # la vigencia de las novedades se evalúa en la FECHA de la formación (p. ej. el sábado)
    sel = flt.aplicar(ctx.registros(dia), flt.Filtros(valores=vals), ctx.reglas)
    if not sel:
        raise ValidationFailed("Con esos filtros no hay funcionarios para la formación")
    personas = [_persona(ctx, r, "esperado" if r["disponible"] else "con_novedad") for r in sel]
    fid = repo(ctx).crear(nombre, dia.isoformat(), (descripcion or "").strip() or None, json.dumps(vals, ensure_ascii=False), usuario, personas)
    ctx.audit.registrar(usuario, "formacion_creada", str(fid), nombre, [{"campo": "FORMACIÓN", "anterior": None, "nuevo": f"{nombre} · {dia} · {len(personas)} funcionarios"}])
    return detalle(ctx, fid)


def _info(ctx, fid):
    f, ps = repo(ctx).obtener(fid)
    if not f:
        raise NotFound(f"Formación no encontrada: {fid}")
    return f, ps


def detalle(ctx: Context, fid: int) -> dict:
    f, ps = _info(ctx, fid)
    R = ctx.reglas
    esp = [p for p in ps if p["origen"] == "esperado"]
    cn = [p for p in ps if p["origen"] == "con_novedad"]
    ad = [p for p in ps if p["origen"] == "adicional"]
    pres = [p for p in ps if p["presente"]]
    falta = [p for p in esp if not p["presente"]]
    cnt = lambda lst: partes.contar([{"categoria": p["categoria"]} for p in lst], R)
    f["filtros"] = json.loads(f["filtros"] or "{}")
    return {
        "formacion": f,
        "resumen": {"esperados": len(esp), "presentes_esperados": sum(p["presente"] for p in esp), "faltan": len(falta),
                    "con_novedad": len(cn), "presentes_con_novedad": sum(p["presente"] for p in cn),
                    "adicionales": len(ad), "presentes_total": len(pres)},
        "partes": {"esperado": cnt(esp), "presente": cnt(pres), "falta": cnt(falta)},
        "personas": [{**p, "presente": bool(p["presente"])} for p in ps],
    }


def marcar(ctx: Context, fid: int, funcionario_id: str, presente: bool, usuario: str) -> dict:
    f, _ = _info(ctx, fid)
    if f["estado"] != "abierta":
        raise ValidationFailed("La formación está cerrada. Reábrala para seguir marcando.")
    if not repo(ctx).marcar(fid, funcionario_id, presente, usuario):
        raise NotFound("El funcionario no está en esta formación")
    return detalle(ctx, fid)


def adicionar(ctx: Context, fid: int, funcionario_id: str, usuario: str) -> dict:
    f, _ = _info(ctx, fid)
    if f["estado"] != "abierta":
        raise ValidationFailed("La formación está cerrada. Reábrala para seguir marcando.")
    r = ctx.obtener(funcionario_id, _fecha(f["fecha"]))
    repo(ctx).adicionar(fid, _persona(ctx, r, "adicional"), usuario)
    return detalle(ctx, fid)


def cambiar_estado(ctx: Context, fid: int, estado: str, usuario: str) -> dict:
    f, _ = _info(ctx, fid)
    repo(ctx).estado(fid, estado)
    ctx.audit.registrar(usuario, f"formacion_{'cerrada' if estado == 'cerrada' else 'reabierta'}", str(fid), f["nombre"],
                        [{"campo": "FORMACIÓN", "anterior": f["estado"], "nuevo": estado}])
    return detalle(ctx, fid)


def eliminar(ctx: Context, fid: int, usuario: str) -> None:
    f, _ = _info(ctx, fid)
    repo(ctx).eliminar(fid)
    ctx.audit.registrar(usuario, "formacion_eliminada", str(fid), f["nombre"], [{"campo": "FORMACIÓN", "anterior": f["nombre"], "nuevo": None}])


def exportar(ctx: Context, fid: int) -> bytes:
    d = detalle(ctx, fid)
    f, R = d["formacion"], d["resumen"]
    wb = openpyxl.Workbook(); ws = wb.active; ws.title = "Formación"
    ws.append([f"{f['nombre']} · {f['fecha']}"]); ws["A1"].font = Font(bold=True, size=14)
    ws.append(["Esperados", R["esperados"], "Presentes (esperados)", R["presentes_esperados"], "Faltan", R["faltan"],
               "Presentes con novedad", R["presentes_con_novedad"], "Adicionales", R["adicionales"]])
    for k, t in (("esperado", "Parte esperado"), ("presente", "Parte presente"), ("falta", "Parte faltante")):
        ws.append([t, d["partes"][k]["texto"]])
    ws.append([])
    ws.append(["Grado", "Funcionario", "Grupo", "Turno", "Novedad", "Clase", "Estado", "Hora de llegada (UTC)", "Marcado por"])
    for cell in ws[ws.max_row]:
        cell.font = Font(bold=True, color="FFFFFF"); cell.fill = PatternFill("solid", fgColor="1F3A5F")
    clase = {"esperado": "Esperado", "con_novedad": "Con novedad", "adicional": "Adicional"}
    for p in d["personas"]:
        ws.append([p["grado"], p["nombre"], p["grupo"], p["turno"], p["novedad"], clase[p["origen"]],
                   "PRESENTE" if p["presente"] else ("FALTA" if p["origen"] == "esperado" else "—"), p["hora"], p["marcado_por"]])
    buf = io.BytesIO(); wb.save(buf)
    return buf.getvalue()
