"""Reglas de novedades editables desde la app: catálogo, simulador de impacto, aplicación y verificación del parte.

Precedencia al clasificar un texto de novedad:  ajuste por TEXTO  >  ajuste por TIPO  >  regla general (reglas.yaml)
"""
import dataclasses
from collections import Counter

from ..core.errors import ValidationFailed
from . import partes, personal
from .context import Context
from .reglas import EFECTOS, norm

ETIQUETA = {"excluye": "Excluye de la fuerza disponible", "no_excluye": "Novedad, pero sigue disponible",
            "ignora": "No cuenta como novedad"}


def catalogo(ctx: Context, hoy) -> dict:
    R = ctx.reglas
    regs = [r for r in ctx.registros(hoy) if r["novedad"]["texto"]]
    grupos: dict[str, dict] = {}
    for r in regs:
        k = norm(r["novedad"]["texto"])
        g = grupos.setdefault(k, {"textos": Counter(), "personas": 0, "vigentes": 0})
        g["textos"][r["novedad"]["texto"]] += 1
        g["personas"] += 1
        g["vigentes"] += int(r["novedad"]["vigente"])
    for k, o in R.overrides.items():           # ajustes propios sin personas hoy
        grupos.setdefault(k, {"textos": Counter({o["texto"]: 0}), "personas": 0, "vigentes": 0})
    filas = []
    for k, g in grupos.items():
        texto = g["textos"].most_common(1)[0][0]
        filas.append({"clave": k, "texto": texto, "personas": g["personas"], "vigentes": g["vigentes"], **R.explicar(texto)})
    filas.sort(key=lambda f: (-f["personas"], f["texto"]))
    por_tipo = []
    for t in R.tipos.values():
        vig = sum(1 for r in regs if r["novedad"]["tipo"] == t["id"] and r["novedad"]["vigente"])
        por_tipo.append({"id": t["id"], "nombre": t["nombre"], "color": t.get("color"), "personas": vig,
                         "efecto": R.tipos_cfg.get(t["id"], {}).get("efecto"), "aparte": R.es_aparte(t["id"]),
                         "textos": sum(1 for f in filas if f["tipo"] == t["id"]), "propio": bool(t.get("propio")),
                         "eliminable": t["id"] != "SIN_CLASIFICAR"})
    eliminados = [{"id": k, "nombre": R.tipos_base[k]["nombre"]} for k in R.tipos_eliminados if k in R.tipos_base]
    return {"novedades": filas, "por_tipo": por_tipo, "tipos_eliminados": eliminados,
            "efectos": [{"id": e, "nombre": ETIQUETA[e]} for e in EFECTOS],
            "tipos": [{"id": t["id"], "nombre": t["nombre"]} for t in R.tipos.values()]}


def _slug(nombre: str) -> str:
    import re
    return re.sub(r"[^A-Z0-9]+", "_", norm(nombre)).strip("_")[:30]


def _con_cambios(ctx: Context, cambios: list[dict], tipos: list[dict]):
    """Aplica en memoria los cambios pedidos y devuelve (overrides, tipos_cfg, propios, eliminados, reglas_resultantes)."""
    R = ctx.reglas
    ov, tcfg = dict(R.overrides), {k: dict(v) for k, v in R.tipos_cfg.items()}
    propios, elim = {k: dict(v) for k, v in R.tipos_propios.items()}, set(R.tipos_eliminados)
    por_eliminar: list[str] = []

    # 1) crear / reponer / eliminar tipos (antes de todo, para que el resto pueda usarlos)
    for t in tipos:
        if t.get("crear"):
            nombre = (t.get("nombre") or "").strip()
            if not nombre or len(nombre) > 40:
                raise ValidationFailed("El nombre del tipo es obligatorio (máximo 40 caracteres)")
            tid = _slug(nombre)
            if not tid:
                raise ValidationFailed("El nombre del tipo debe contener letras o números")
            existentes = {k for k in R.tipos_base} | set(propios)
            if tid in existentes and tid not in elim or any(norm(x["nombre"]) == norm(nombre) for x in R.tipos.values()):
                raise ValidationFailed(f"Ya existe un tipo de novedad llamado «{nombre}»")
            color = t.get("color") or "#7a8794"
            import re
            if not re.fullmatch(r"#[0-9a-fA-F]{6}", color):
                raise ValidationFailed("El color debe tener formato #RRGGBB")
            if tid in elim:
                elim.discard(tid)          # reutiliza el id de un tipo base eliminado
            else:
                propios[tid] = {"nombre": nombre, "color": color, "aparte": bool(t.get("aparte"))}
        elif t.get("reponer"):
            if t.get("tipo") not in elim:
                raise ValidationFailed("Ese tipo no está eliminado")
            elim.discard(t["tipo"])
        elif t.get("eliminar"):
            tid = t.get("tipo")
            if tid == "SIN_CLASIFICAR":
                raise ValidationFailed("El tipo «Sin clasificar» es del sistema y no se puede eliminar")
            if tid not in R.tipos:
                raise ValidationFailed(f"Tipo de novedad inválido: {tid}")
            por_eliminar.append(tid)

    # 2) ajustes por texto
    tipos_ok = set(R.con_editables(ov, tcfg, propios, elim).tipos)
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
        tipo = c.get("tipo") or R.explicar(texto)["tipo"]
        if tipo not in tipos_ok:
            raise ValidationFailed(f"Tipo de novedad inválido: {tipo}")
        ov[k] = {"texto": texto, "tipo": tipo, "efecto": c["efecto"]}

    # 3) efecto / parte aparte por tipo
    for t in tipos:
        if t.get("crear") or t.get("reponer") or t.get("eliminar"):
            continue
        tid = t.get("tipo")
        if tid not in tipos_ok:
            raise ValidationFailed(f"Tipo de novedad inválido: {tid}")
        if t.get("restaurar"):
            tcfg.pop(tid, None)
            continue
        cfg = tcfg.setdefault(tid, {})
        if t.get("efecto") is not None:
            if t["efecto"] == "segun_texto":        # quita el efecto fijo: cada novedad vuelve a su propia regla
                cfg.pop("efecto", None)
            elif t["efecto"] in EFECTOS:
                cfg["efecto"] = t["efecto"]
            else:
                raise ValidationFailed(f"Efecto inválido para el tipo {tid}")
        if t.get("aparte") is not None:
            cfg["aparte"] = bool(t["aparte"])
        if not cfg:
            tcfg.pop(tid, None)

    # 4) eliminar: solo si, con todos los cambios aplicados, ninguna novedad real queda clasificada en ese tipo
    if por_eliminar:
        antes = R.con_editables(ov, tcfg, propios, elim)       # el tipo aún existe: así se ve quién lo usa
        usados: dict[str, set] = {}
        for r in ctx.registros(inactivos="todos"):
            if r["novedad"]["texto"]:
                tp = antes.explicar(r["novedad"]["texto"])["tipo"]
                if tp in por_eliminar:
                    usados.setdefault(tp, set()).add(r["novedad"]["texto"])
        for k, o in antes.overrides.items():
            if o["tipo"] in por_eliminar:
                usados.setdefault(o["tipo"], set()).add(o["texto"])
        for tid, textos in usados.items():
            nombre = R.tipos[tid]["nombre"]
            muestra = ", ".join(f"«{x}»" for x in sorted(textos)[:4])
            raise ValidationFailed(f"No se puede eliminar «{nombre}»: lo usan {len(textos)} novedad(es) ({muestra}). Reclasifíquelas primero a otro tipo.")
        for tid in por_eliminar:
            if tid in propios:
                propios.pop(tid)
            else:
                elim.add(tid)
            tcfg.pop(tid, None)
    return ov, tcfg, propios, elim, R.con_editables(ov, tcfg, propios, elim)


def simular(ctx: Context, cambios: list[dict], hoy, tipos: list[dict] | None = None) -> dict:
    """Muestra cómo cambiarían los partes SIN guardar nada."""
    alt = _con_cambios(ctx, cambios, tipos or [])[4]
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


def aplicar(ctx: Context, cambios: list[dict], usuario: str, tipos: list[dict] | None = None) -> dict:
    tipos = tipos or []
    R = ctx.reglas
    ov, tcfg, propios, elim, nueva = _con_cambios(ctx, cambios, tipos)
    textos = [c["texto"] for c in cambios]
    previos = {t: R.explicar(t) for t in textos}
    cfg_prev = {t["tipo"]: dict(R.tipos_cfg.get(t["tipo"], {})) for t in tipos if t.get("tipo")}
    tipos_antes = dict(R.tipos)
    ctx.guardar_editables(ov, tcfg, propios, elim)
    diffs = []
    for t in textos:
        nuevo, ant = nueva.explicar(t), previos[t]
        if (ant["efecto"], ant["tipo"]) != (nuevo["efecto"], nuevo["tipo"]):
            rest = any(c.get("restaurar") and c["texto"] == t for c in cambios)
            diffs.append({"campo": f"REGLA NOVEDAD · {t}", "anterior": f"{ant['tipo']} / {ant['efecto']}",
                          "nuevo": ("restaurada a la regla general: " if rest else "") + f"{nuevo['tipo']} / {nuevo['efecto']}"})
    for k in sorted(set(nueva.tipos) - set(tipos_antes)):
        diffs.append({"campo": f"TIPO DE NOVEDAD · {k}", "anterior": None, "nuevo": f"creado: {nueva.tipos[k]['nombre']}"})
    for k in sorted(set(tipos_antes) - set(nueva.tipos)):
        diffs.append({"campo": f"TIPO DE NOVEDAD · {k}", "anterior": tipos_antes[k]["nombre"], "nuevo": "eliminado"})
    fmt = lambda d: f"efecto={d.get('efecto', 'según cada novedad')}, parte aparte={d.get('aparte', 'por defecto')}"
    for tid, prev in cfg_prev.items():
        ahora = dict(nueva.tipos_cfg.get(tid, {}))
        if ahora != prev and tid in nueva.tipos:
            diffs.append({"campo": f"REGLA TIPO · {tid}", "anterior": fmt(prev), "nuevo": fmt(ahora)})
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
