from collections import Counter
from datetime import date

from . import partes
from .context import Context


def _top(counter: Counter, extra=None):
    return [{"nombre": k, "cantidad": v, **(extra or {})} for k, v in sorted(counter.items(), key=lambda x: (-x[1], str(x[0])))]


def construir(ctx: Context, registros: list[dict], hoy: date) -> dict:
    R, c = ctx.reglas, ctx.reglas.columnas
    efectiva = partes.contar(registros, R)
    disp = partes.contar([r for r in registros if r["disponible"]], R)
    nov = partes.contar([r for r in registros if r["con_novedad"]], R)
    n, nd, nn = len(registros), sum(r["disponible"] for r in registros), sum(r["con_novedad"] for r in registros)

    por_grado = Counter(r["datos"].get(c["grado"]) or "SIN GRADO" for r in registros)
    # grados en orden jerárquico
    cat_de_grado = {r["datos"].get(c["grado"]) or "SIN GRADO": r["categoria"] for r in registros}
    rango_de_grado = {r["datos"].get(c["grado"]) or "SIN GRADO": r["rango"] for r in registros}
    grados = sorted(por_grado, key=lambda g: (rango_de_grado[g], g))

    grupos = {}
    for r in registros:
        g = r["datos"].get(c["grupo"]) or "SIN GRUPO"
        d = grupos.setdefault(g, {"nombre": g, "disponibles": 0, "novedades": 0})
        d["disponibles" if r["disponible"] else "novedades"] += 1
    grupos = sorted(grupos.values(), key=lambda d: -(d["disponibles"] + d["novedades"]))

    turnos: dict = {}
    for r in registros:
        t = r["datos"].get(c["turno"]) or "SIN TURNO"
        d = turnos.setdefault(t, {"nombre": t, "disponibles": 0, "novedades": 0})
        d["disponibles" if r["disponible"] else "novedades"] += 1
    # turnos A, B y C primero (en ese orden); los demás valores del Excel por cantidad
    por_turno = sorted(turnos.values(), key=lambda d: (0, d["nombre"], 0) if d["nombre"] in ("A", "B", "C") else (1, "", -(d["disponibles"] + d["novedades"])))

    tipos = Counter(r["novedad"]["tipo"] for r in registros if r["con_novedad"])
    detalle = Counter(r["novedad"]["texto"] for r in registros if r["con_novedad"])

    alertas = {
        "vencidas": [r for r in registros if r["novedad"]["estado"] == "vencida"],
        "por_vencer": [r for r in registros if r["novedad"]["estado"] == "por_vencer"],
        "programadas": [r for r in registros if r["novedad"]["estado"] == "programada"],
        "novedad_sin_clasificar": [r for r in registros if r["novedad"]["tipo"] == "SIN_CLASIFICAR"],
        "grado_sin_clasificar": [r for r in registros if r["categoria"] is None],
        "novedad_sin_fecha": [r for r in registros if r["novedad"]["texto"] and not r["novedad"]["fin"] and r["novedad"]["efecto"] != "ignora"],
    }
    brief = lambda r: {"id": r["id"], "nombre": ctx.nombre_de(r), "grado": r["datos"].get(c["grado"]),
                       "novedad": r["novedad"]["texto"], "fin": r["novedad"]["fin"],
                       "dias_restantes": r["novedad"]["dias_restantes"]}

    hist = ctx.audit.cambios_novedad_por_dia(c["novedad"])
    return {
        "fecha_corte": hoy.date().isoformat() if hasattr(hoy, "hour") else hoy.isoformat(),
        "hora_corte": hoy.strftime("%H:%M") if hasattr(hoy, "hour") else "00:00",
        "kpis": {
            "fuerza_efectiva": n, "fuerza_disponible": nd, "con_novedad": nn,
            "fuera_de_disponibilidad": n - nd,
            "porcentaje_disponibilidad": round(100 * nd / n, 1) if n else 0,
            "categorias": efectiva["categorias"],
        },
        "partes": {"efectiva": efectiva, "disponible": disp, "novedades": nov},
        "graficos": {
            "por_categoria": efectiva["categorias"],
            "por_grado": [{"nombre": g, "cantidad": por_grado[g], "categoria": cat_de_grado[g]} for g in grados],
            "por_grupo": grupos,
            "por_turno": por_turno,
            "disponibles_vs_novedades": [
                {"nombre": "Disponibles", "cantidad": nd, "filtro": {"disponible": True}},
                {"nombre": "Fuera de disponibilidad", "cantidad": n - nd, "filtro": {"disponible": False}}],
            "novedades_por_tipo": [{"nombre": R.tipos[k]["nombre"], "id": k, "color": R.tipos[k]["color"], "cantidad": v}
                                   for k, v in sorted(tipos.items(), key=lambda x: -x[1])],
            "novedades_detalle": _top(detalle),
            "evolucion_novedades": [{"fecha": d, "cambios": k} for d, k in hist],
            "evolucion_suficiente": len(hist) >= 2,
        },
        "alertas": {k: {"total": len(v), "items": [brief(r) for r in v[:30]]} for k, v in alertas.items()},
    }
