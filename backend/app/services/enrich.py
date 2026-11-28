"""Enriquecimiento de registros: categoría, novedad, vigencia y disponibilidad."""
from datetime import date, datetime, timedelta

from ..repositories.excel_repository import ExcelRepository, to_json
from .reglas import Reglas, norm


def _as_date(v):
    if isinstance(v, datetime):
        return v.date()
    if isinstance(v, date):
        return v
    if isinstance(v, str):
        try:
            return datetime.fromisoformat(v[:10]).date()
        except ValueError:
            return None
    return None


def _as_int(v):
    try:
        return int(float(v))
    except (TypeError, ValueError):
        return None


def enriquecer(row: int, rec: dict, reglas: Reglas, hoy: date) -> dict:
    c = reglas.columnas
    grado, texto = rec.get(c["grado"]), rec.get(c["novedad"])
    cat = reglas.categoria_de(grado)
    inicio, dias, fin = _as_date(rec.get(c["novedad_inicio"])), _as_int(rec.get(c["novedad_dias"])), _as_date(rec.get(c["novedad_fin"]))
    if fin is None and inicio and dias is not None:
        fin = inicio + timedelta(days=dias)

    tiene = texto is not None
    tipo = efecto = estado = None
    ultimo_dia = (fin - timedelta(days=1) if reglas.fin_exclusivo else fin) if fin else None
    dias_restantes = None
    dias_para_inicio = None
    if tiene:
        tipo, efecto = reglas.clasificar_novedad(texto)
        if efecto == "ignora":
            estado = None  # no es novedad para el parte: sin alertas de vigencia
        elif inicio and inicio > hoy:
            estado = "programada"  # aún no inicia: no excluye ni cuenta como novedad hasta su fecha de inicio
            dias_para_inicio = (inicio - hoy).days
        elif fin is None:
            estado = "vigente"  # sin fecha de fin: se asume vigente
        else:
            # Intervalo [inicio, presentación): el día de PRESENTACIÓN el funcionario ya regresó.
            dias_restantes = (fin - hoy).days          # días que faltan para que se presente
            if hoy > ultimo_dia:
                estado = "vencida"                     # terminó: hoy es la presentación o ya pasó
            elif dias_restantes <= reglas.dias_proximas:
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
            "inicio": inicio.isoformat() if inicio else None, "dias": dias,
            "fin": fin.isoformat() if fin else None, "ultimo_dia": ultimo_dia.isoformat() if ultimo_dia else None, "dias_restantes": dias_restantes, "dias_para_inicio": dias_para_inicio,
            "vigente": bool(vigente),
        },
        "con_novedad": bool(vigente),
        "disponible": disponible,
    }
