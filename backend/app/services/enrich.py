"""Enriquecimiento de registros: categoría, novedad, vigencia y disponibilidad."""
from datetime import date, datetime, time, timedelta

from ..repositories.excel_repository import ExcelRepository, parse_fecha_hora, to_json
from .reglas import Reglas, norm


def _as_dt(v) -> datetime | None:
    """Celda -> fecha y hora. Una fecha sin hora es la medianoche (inicio del día)."""
    try:
        return parse_fecha_hora(v)
    except (ValueError, TypeError):
        return None


def _iso(dt: datetime | None) -> str | None:
    return None if dt is None else to_json(dt)


def _as_int(v):
    try:
        return int(float(v))
    except (TypeError, ValueError):
        return None


def enriquecer(row: int, rec: dict, reglas: Reglas, hoy) -> dict:
    """`hoy`: instante de consulta (datetime) o solo una fecha (= inicio de ese día)."""
    c = reglas.columnas
    ahora = hoy if isinstance(hoy, datetime) else datetime.combine(hoy, time.min)
    grado, texto = rec.get(c["grado"]), rec.get(c["novedad"])
    cat = reglas.categoria_de(grado)
    inicio, dias, fin = _as_dt(rec.get(c["novedad_inicio"])), _as_int(rec.get(c["novedad_dias"])), _as_dt(rec.get(c["novedad_fin"]))
    if fin is None and inicio and dias is not None:
        fin = inicio + timedelta(days=dias)
    sin_hora = lambda d: d is not None and d.hour == 0 and d.minute == 0
    if inicio and fin and fin <= inicio and sin_hora(inicio) and sin_hora(fin):
        fin = inicio + timedelta(days=1)        # "inicia y termina hoy" (sin horas) = todo ese día
    # Fin efectivo: instante desde el cual la persona ya está disponible.
    #  - con hora (permiso 07:00-17:00): exactamente esa hora
    #  - solo fecha de PRESENTACIÓN: regresa ese día (00:00) salvo que la regla indique que ese día aún cuenta
    fin_ef = fin if (fin is None or reglas.fin_exclusivo or not sin_hora(fin)) else fin + timedelta(days=1)
    ultimo_dia = (fin_ef - timedelta(seconds=1)).date() if fin_ef else None

    tiene = texto is not None
    tipo = efecto = estado = None
    dias_restantes = None
    dias_para_inicio = None
    if tiene:
        tipo, efecto = reglas.clasificar_novedad(texto)
        if efecto == "ignora":
            estado = None  # no es novedad para el parte: sin alertas de vigencia
        elif inicio and ahora < inicio:
            estado = "programada"  # aún no inicia: no excluye ni cuenta como novedad hasta su fecha/hora de inicio
            dias_para_inicio = (inicio.date() - ahora.date()).days
        elif fin_ef is None:
            estado = "vigente"  # sin fecha de fin: se asume vigente
        else:
            dias_restantes = (fin.date() - ahora.date()).days          # días que faltan para que se presente
            if ahora >= fin_ef:
                estado = "vencida"                                    # terminó: ya regresó (o debió regresar)
            elif fin_ef - ahora <= timedelta(days=reglas.dias_proximas):
                estado = "por_vencer"
            else:
                estado = "vigente"
    vigente = tiene and efecto != "ignora" and estado != "programada" and not (estado == "vencida" and reglas.vencidas_no_excluyen)
    excluida_por_novedad = vigente and efecto == "excluye"
    apt = norm(rec.get(c["aptitud"]))
    excluida_por_aptitud = apt in reglas.aptitud_excluyente if apt else False
    disponible = not (excluida_por_novedad or excluida_por_aptitud)

    return {
        "id": str(rec.get(c["cedula"]) or f"fila-{row}"),
        "_row": row,
        "version": ExcelRepository.row_version(rec),
        "datos": {k: to_json(v) for k, v in rec.items()},
        "categoria": cat,
        "rango": reglas.rango(grado),
        "novedad": {
            "texto": texto, "tipo": tipo, "efecto": efecto, "estado": estado,
            "inicio": _iso(inicio), "dias": dias,
            "fin": _iso(fin), "ultimo_dia": ultimo_dia.isoformat() if ultimo_dia else None, "dias_restantes": dias_restantes, "dias_para_inicio": dias_para_inicio,
            "con_hora": bool((inicio and not sin_hora(inicio)) or (fin and not sin_hora(fin))),
            "vigente": bool(vigente),
        },
        "con_novedad": bool(vigente),
        "disponible": disponible,
    }
