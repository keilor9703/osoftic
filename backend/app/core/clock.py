"""Fecha y hora 'de ahora' en la zona horaria de la institución (no la del servidor, que suele ser UTC)."""
import os
from datetime import date, datetime, time
from zoneinfo import ZoneInfo


def ahora() -> datetime:
    """Fecha y hora actuales de Colombia, sin zona (para compararlas con las celdas del Excel)."""
    return datetime.now(ZoneInfo(os.getenv("OSOFTIC_TZ", "America/Bogota"))).replace(tzinfo=None, microsecond=0)


def hoy() -> date:
    return ahora().date()


def parse_hora(v: str | None) -> time | None:
    """'HH:MM' -> time. None si viene vacío; ValueError si es inválida."""
    if not v:
        return None
    h, m = v.strip().split(":")[:2]
    return time(int(h), int(m))


def corte(fecha: date | None = None, hora: time | None = None) -> datetime:
    """Instante de consulta. Sin hora: si la fecha es HOY, el momento actual; para otro día, el inicio del día
    (las novedades de día completo dan el mismo resultado a cualquier hora; solo las que tienen horas dependen de este instante)."""
    n = ahora()
    d = fecha or n.date()
    if hora is not None:
        return datetime.combine(d, hora)
    return n if d == n.date() else datetime.combine(d, time.min)
