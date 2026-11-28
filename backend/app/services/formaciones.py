"""Formaciones: lista esperada, marcado en vivo y parte de presentes / faltantes."""
import io
import json
from datetime import date, datetime, time

import openpyxl
from openpyxl.styles import Font, PatternFill

from ..core import clock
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
    n = r["novedad"]
    vig = n["vigente"]      # solo cuenta la novedad que rige en la fecha de la formación (no programadas, vencidas ni ignoradas)
    return {"funcionario_id": r["id"], "nombre": d.get(c["nombre"]), "grado": d.get(c["grado"]), "categoria": r["categoria"],
            "grupo": d.get(c["grupo"]), "turno": d.get(c["turno"]), "novedad": n["texto"] if vig else None,
            "tipo_novedad": n["tipo"] if vig else None, "rango": r["rango"], "fila": r["_row"], "origen": origen}


def _fecha(v) -> date:
    try:
        return datetime.fromisoformat(str(v)[:10]).date()
    except ValueError:
        raise ValidationFailed("La fecha de la formación debe ser AAAA-MM-DD")


def _hora(v):
    try:
        return clock.parse_hora(v)
    except (ValueError, TypeError):
        raise ValidationFailed("La hora de la formación debe ser HH:MM")


def _instante(f: dict) -> datetime:
    """Momento exacto de la formación: con él se evalúan las novedades (también las que tienen horas)."""
    return datetime.combine(_fecha(f["fecha"]), _hora(f.get("hora") or "00:00") or time.min)


def crear(ctx: Context, nombre: str, fecha: str, descripcion: str | None, filtros: dict, usuario: str, hora: str | None = None) -> dict:
    nombre = (nombre or "").strip()
    if not nombre:
        raise ValidationFailed("La formación necesita un nombre")
    dia = _fecha(fecha)
    inst = clock.corte(dia, _hora(hora))          # sin hora: ahora mismo si es hoy; otro día: 00:00
    vals = {k: [str(x) for x in v] for k, v in (filtros or {}).items() if k in CAMPOS and v}
    if not flt.aplicar(ctx.registros(inst), flt.Filtros(valores=vals), ctx.reglas):
        raise ValidationFailed("Con esos filtros no hay funcionarios para la formación")
    fid = repo(ctx).crear(nombre, dia.isoformat(), inst.strftime("%H:%M"), (descripcion or "").strip() or None, json.dumps(vals, ensure_ascii=False), usuario)
    ctx.audit.registrar(usuario, "formacion_creada", str(fid), nombre, [{"campo": "FORMACIÓN", "anterior": None, "nuevo": f"{nombre} · {inst:%Y-%m-%d %H:%M}"}])
    return detalle(ctx, fid)


def _info(ctx, fid):
    f, marcas, ads = repo(ctx).obtener(fid)
    if not f:
        raise NotFound(f"Formación no encontrada: {fid}")
    return f, marcas, ads


def _personas_vivas(ctx: Context, f: dict, marcas: dict, ads: set) -> list[dict]:
    """Lista CALCULADA con el personal y las novedades de este momento, evaluados en la fecha de la formación.

    - cumple el criterio y tiene una novedad de un tipo "parte aparte" (p. ej. comisión) -> aparte (su propio parte)
    - cumple el criterio y está disponible          -> esperado
    - cumple el criterio y una novedad lo excluye   -> con_novedad (no se espera; si llega se marca)
    - agregado a mano o ya marcado presente, aunque ya no cumpla el criterio -> adicional
    """
    todos = ctx.registros(_instante(f))
    por_id = {r["id"]: r for r in todos}
    vals = json.loads(f["filtros"] or "{}")
    en_criterio = flt.aplicar(todos, flt.Filtros(valores=vals), ctx.reglas)
    out, vistos = [], set()
    for r in en_criterio:
        n = r["novedad"]
        if n["vigente"] and ctx.reglas.es_aparte(n["tipo"]):
            origen = "aparte"
        else:
            origen = "esperado" if r["disponible"] else "con_novedad"
        out.append(_persona(ctx, r, origen)); vistos.add(r["id"])
    extra = set(ads) | {i for i, m in marcas.items() if m["presente"]}
    for i in extra - vistos:
        if i in por_id:
            out.append(_persona(ctx, por_id[i], "adicional"))
    out.sort(key=lambda p: (p["rango"], p["fila"]))
    for p in out:
        m = marcas.get(p["funcionario_id"])
        p.update(presente=bool(m and m["presente"]), hora=m["hora"] if m and m["presente"] else None,
                 marcado_por=m["marcado_por"] if m and m["presente"] else None)
    return out


def _por_tipo(ctx: Context, ps: list[dict]) -> list[dict]:
    R = ctx.reglas
    grupos: dict[str, list[dict]] = {}
    for p in ps:
        if p.get("tipo_novedad"):
            grupos.setdefault(p["tipo_novedad"], []).append(p)
    out = []
    for tipo, lst in grupos.items():
        t = R.tipos.get(tipo, {})
        out.append({"tipo": tipo, "nombre": t.get("nombre", tipo), "color": t.get("color"), "aparte": R.es_aparte(tipo),
                    "total": len(lst), "presentes": sum(1 for p in lst if p["presente"]),
                    "parte": partes.contar([{"categoria": p["categoria"]} for p in lst], R)})
    return sorted(out, key=lambda x: (-x["total"], x["nombre"]))


def _armar(ctx: Context, f: dict, ps: list[dict], congelada: bool) -> dict:
    R = ctx.reglas
    esp = [p for p in ps if p["origen"] == "esperado"]
    cn = [p for p in ps if p["origen"] == "con_novedad"]
    ap = [p for p in ps if p["origen"] == "aparte"]
    ad = [p for p in ps if p["origen"] == "adicional"]
    pres = [p for p in ps if p["presente"]]
    falta = [p for p in esp if not p["presente"]]
    cnt = lambda lst: partes.contar([{"categoria": p["categoria"]} for p in lst], R)
    f = {k: v for k, v in f.items() if k != "snapshot"}
    f["filtros"] = json.loads(f["filtros"] or "{}") if isinstance(f["filtros"], str) else f["filtros"]
    tipos = _por_tipo(ctx, ps)
    return {
        "formacion": f, "congelada": congelada,
        "resumen": {"esperados": len(esp), "presentes_esperados": sum(p["presente"] for p in esp), "faltan": len(falta),
                    "con_novedad": len(cn), "presentes_con_novedad": sum(p["presente"] for p in cn),
                    "aparte": len(ap), "presentes_aparte": sum(p["presente"] for p in ap),
                    "adicionales": len(ad), "presentes_total": len(pres)},
        "partes": {"esperado": cnt(esp), "presente": cnt(pres), "falta": cnt(falta), "adicionales": cnt(ad)},
        # parte de cada tipo de novedad (p. ej. VACACIONES 2-4-5-6-7); las de "parte aparte" (comisión) van en su propia lista
        "novedades_por_tipo": [t for t in tipos if not t["aparte"]],
        "partes_aparte": [t for t in tipos if t["aparte"]],
        "personas": ps,
    }


def detalle(ctx: Context, fid: int) -> dict:
    f, marcas, ads = _info(ctx, fid)
    if f["estado"] == "cerrada" and f["snapshot"]:           # cerrada: el resultado queda fijo
        return _armar(ctx, f, json.loads(f["snapshot"]), True)
    return _armar(ctx, f, _personas_vivas(ctx, f, marcas, ads), False)


def listar(ctx: Context) -> list[dict]:
    out = []
    for f in repo(ctx).todas():
        d = detalle(ctx, f["id"])
        r = d["resumen"]
        out.append({**d["formacion"], "esperados": r["esperados"], "presentes_esperados": r["presentes_esperados"], "presentes": r["presentes_total"]})
    return out


def _abierta(ctx, fid):
    f, marcas, ads = _info(ctx, fid)
    if f["estado"] != "abierta":
        raise ValidationFailed("La formación está cerrada. Reábrala para seguir marcando.")
    return f, marcas, ads


def marcar(ctx: Context, fid: int, funcionario_id: str, presente: bool, usuario: str) -> dict:
    f, marcas, ads = _abierta(ctx, fid)
    if funcionario_id not in {p["funcionario_id"] for p in _personas_vivas(ctx, f, marcas, ads)}:
        raise NotFound("El funcionario no está en esta formación")
    repo(ctx).marcar(fid, funcionario_id, presente, usuario)
    return detalle(ctx, fid)


def adicionar(ctx: Context, fid: int, funcionario_id: str, usuario: str) -> dict:
    f, _, _ = _abierta(ctx, fid)
    ctx.obtener(funcionario_id, _instante(f))        # NotFound si no existe
    repo(ctx).adicionar(fid, funcionario_id, usuario)
    repo(ctx).marcar(fid, funcionario_id, True, usuario)
    return detalle(ctx, fid)


def cambiar_instante(ctx: Context, fid: int, fecha: str, hora: str, usuario: str) -> dict:
    """Cambia la fecha y hora de la formación (p. ej. se adelantó o se aplazó): la lista se recalcula a ese momento."""
    f, _, _ = _abierta(ctx, fid)
    if not _hora(hora):
        raise ValidationFailed("Indique la hora (HH:MM)")
    dia, h = _fecha(fecha), _hora(hora)
    repo(ctx).instante(fid, dia.isoformat(), h.strftime("%H:%M"))
    ctx.audit.registrar(usuario, "formacion_reprogramada", str(fid), f["nombre"],
                        [{"campo": "FORMACIÓN", "anterior": f"{f['fecha']} {f.get('hora') or '00:00'}", "nuevo": f"{dia} {h:%H:%M}"}])
    return detalle(ctx, fid)


def cambiar_estado(ctx: Context, fid: int, estado: str, usuario: str) -> dict:
    f, marcas, ads = _info(ctx, fid)
    if estado == "cerrada":
        repo(ctx).cerrar(fid, json.dumps(_personas_vivas(ctx, f, marcas, ads), ensure_ascii=False))   # congela el resultado
    else:
        repo(ctx).reabrir(fid)
    ctx.audit.registrar(usuario, f"formacion_{'cerrada' if estado == 'cerrada' else 'reabierta'}", str(fid), f["nombre"],
                        [{"campo": "FORMACIÓN", "anterior": f["estado"], "nuevo": estado}])
    return detalle(ctx, fid)


def eliminar(ctx: Context, fid: int, usuario: str) -> None:
    f, _, _ = _info(ctx, fid)
    repo(ctx).eliminar(fid)
    ctx.audit.registrar(usuario, "formacion_eliminada", str(fid), f["nombre"], [{"campo": "FORMACIÓN", "anterior": f["nombre"], "nuevo": None}])


def exportar(ctx: Context, fid: int) -> bytes:
    d = detalle(ctx, fid)
    f, R = d["formacion"], d["resumen"]
    wb = openpyxl.Workbook(); ws = wb.active; ws.title = "Formación"
    ws.append([f"{f['nombre']} · {f['fecha']} {f.get('hora') or ''}".strip()]); ws["A1"].font = Font(bold=True, size=14)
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
