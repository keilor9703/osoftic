"""Fecha 'de hoy' en la zona horaria de la institución (no la del servidor, que suele ser UTC)."""
import os
from datetime import date, datetime
from zoneinfo import ZoneInfo


def hoy() -> date:
    return datetime.now(ZoneInfo(os.getenv("OSOFTIC_TZ", "America/Bogota"))).date()
