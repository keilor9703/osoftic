"""Reglas de novedades editables desde la app: catálogo, simulador de impacto, aplicación y verificación del parte."""
import dataclasses
from collections import Counter

from ..core.errors import ValidationFailed
from . import partes, personal
from .context import Context
from .reglas import EFECTOS, norm

ETIQUETA = {"excluye": "Excluye de la fuerza disponible", "no_excluye": "Novedad, pero sigue disponible",
            "ignora": "No cuenta como novedad"}


def catalogo(ctx: Context, hoy) -> dict:
    regs = [r for r in ctx.registros(hoy) if r["novedad"]["texto"]]
    grupos: dict[str, dict] = {}
    for r in regs:
        k = norm(r["novedad"]["texto"])
        g = grupos.setdefault(k, {"textos": Counter(), "personas": 0, "vigentes": 0})
        g["textos"][r["novedad"]["texto"]] += 1
        g["personas"] += 1
        g["vigentes"] += int(r["novedad"]["vigente"])
    for k, o in ctx.reglas.overrides.items():           # excepciones propias sin personas hoy
        grupos.setdefault(k, {"textos": Counter({o["texto"]: 0}), "personas": 0, "vigentes": 0})
    filas = []
    for k, g in grupos.items():
        texto = g["textos"].most_common(1)[0][0]
        filas.append({"clave": k, "texto": texto, "personas": g["personas"], "vigentes": g["vigentes"], **ctx.reglas.explicar(texto)})
    filas.sort(key=lambda f: (-f["personas"], f["texto"]))
    return {"novedades": filas, "efectos": [{"id": e, "nombre": ETIQUETA[e]} for e in EFECTOS],
            "tipos": [{"id": t["id"], "nombre": t["nombre"]} for t in ctx.reglas.tipos.values()]}


def _con_cambios(ctx: Context, cambios: list[dict]):
    ov = dict(ctx.reglas.overrides)
    for c in cambios:
        texto = (c.get("texto") or "").strip()
        if not texto:
            raise ValidationFailed("Cada cambio debe indicar el texto de la novedad")
        k = norm(texto)
        if c.get("restaurar"):
            ov.pop(k, None)
            continue
        if c.get("efecto") not in EFECTOS:
            raise ValidationFailed(f"Efecto inválido para «{texto}»")
        tipo = c.get("tipo") or ctx.reglas.explicar(texto)["tipo"]
        if tipo not in ctx.reglas.tipos:
            raise ValidationFailed(f"Tipo de novedad inválido: {tipo}")
        ov[k] = {"texto": texto, "tipo": tipo, "efecto": c["efecto"]}
    return ov, dataclasses.replace(ctx.reglas, overrides=ov)


def simular(ctx: Context, cambios: list[dict], hoy) -> dict:
    """Muestra cómo cambiarían los partes SIN guardar nada."""
    _, alt = _con_cambios(ctx, cambios)
    antes, despues = ctx.registros(hoy), ctx.registros(hoy, reglas=alt)
    a = {r["id"]: r for r in antes}
    afectados = []
    for r in despues:
        x = a[r["id"]]
        if x["disponible"] != r["disponible"] or x["con_novedad"] != r["con_novedad"]:
            afectados.append({"id": r["id"], "nombre": ctx.nombre_de(r), "grado": r["datos"].get(ctx.reglas.columnas["grado"]),
                              "novedad": r["novedad"]["texto"],
                              "antes": {"disponible": x["disponible"], "con_novedad": x["con_novedad"]},
                              "despues": {"disponible": r["disponible"], "con_novedad": r["con_novedad"]}})
    return {"antes": personal.resumen_partes(ctx, antes), "despues": personal.resumen_partes(ctx, despues),
            "total_afectados": len(afectados), "afectados": afectados[:200]}


def aplicar(ctx: Context, cambios: list[dict], usuario: str) -> dict:
    ov, alt = _con_cambios(ctx, cambios)
    previos = {c["texto"]: ctx.reglas.explicar(c["texto"]) for c in cambios}
    ctx.guardar_overrides(ov)
    diffs = []
    for c in cambios:
        nuevo = ctx.reglas.explicar(c["texto"])
        ant = previos[c["texto"]]
        if (ant["efecto"], ant["tipo"]) != (nuevo["efecto"], nuevo["tipo"]):
            diffs.append({"campo": f"REGLA NOVEDAD · {c['texto']}", "anterior": f"{ant['tipo']} / {ant['efecto']}",
                          "nuevo": ("restaurada a la regla general: " if c.get("restaurar") else "") + f"{nuevo['tipo']} / {nuevo['efecto']}"})
    if diffs:
        ctx.audit.registrar(usuario, "regla_modificada", "", "", diffs)
    return {"cambios": len(diffs)}


def verificacion(ctx: Context, hoy) -> list[dict]:
    """Controles de coherencia del parte, en lenguaje llano."""
    regs = ctx.registros(hoy)
    R, c = ctx.reglas, ctx.reglas.columnas
    ef = partes.contar(regs, R)
    disp = [r for r in regs if r["disponible"]]
    chk = []
    def add(id_, ok, titulo, detalle, nivel=None):
        chk.append({"id": id_, "ok": ok, "nivel": nivel or ("ok" if ok else "aviso"), "titulo": titulo, "detalle": detalle})
    suma = sum(ef["valores"]) + ef["sin_clasificar"]
    add("suma", suma == len(regs), "Las cinco cifras suman la fuerza efectiva",
        f"{'+'.join(map(str, ef['valores']))} + {ef['sin_clasificar']} sin clasificar = {suma} de {len(regs)} funcionarios", "ok" if suma == len(regs) else "error")
    fuera = len(regs) - len(disp)
    add("disp", True, "Efectiva = disponibles + fuera de disponibilidad", f"{len(regs)} = {len(disp)} + {fuera}")
    ceds = [str(r["datos"].get(c["cedula"])) for r in regs if r["datos"].get(c["cedula"]) is not None]
    dup = len(ceds) - len(set(ceds))
    add("dup", dup == 0, "Sin funcionarios duplicados (cédula)", "Ninguna cédula repetida" if not dup else f"{dup} cédula(s) repetida(s)", "ok" if not dup else "error")
    sing = [r for r in regs if r["categoria"] is None]
    add("grados", not sing, "Todos los grados están clasificados",
        "Todos clasificados" if not sing else f"{len(sing)} sin clasificar: " + ", ".join(sorted({str(r['datos'].get(c['grado'])) for r in sing})))
    sc = [r for r in regs if r["novedad"]["tipo"] == "SIN_CLASIFICAR"]
    add("novs", not sc, "Todas las novedades tienen regla",
        "Todas con regla" if not sc else f"{len(sc)} persona(s) con novedad sin regla (se excluyen por prudencia): " + ", ".join(sorted({r['novedad']['texto'] for r in sc})))
    prog = [r for r in regs if r["novedad"]["estado"] == "programada"]
    add("prog", True, "Novedades programadas", "Ninguna" if not prog else f"{len(prog)} novedad(es) aún no inician: no afectan los partes hasta su fecha de inicio", "info" if prog else "ok")
    ven = [r for r in regs if r["novedad"]["estado"] == "vencida"]
    add("vencidas", not ven, "Sin novedades vencidas", "Ninguna" if not ven else f"{len(ven)} novedad(es) con fecha de fin ya pasada: actualícelas o finalícelas")
    sf = [r for r in regs if r["novedad"]["texto"] and not r["novedad"]["fin"] and r["novedad"]["efecto"] != "ignora"]
    add("sinfecha", not sf, "Novedades con fecha de fin", "Todas tienen fecha" if not sf else f"{len(sf)} sin fecha de fin: se asumen vigentes hasta que alguien las finalice", "ok" if not sf else "info")
    return chk
