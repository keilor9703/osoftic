"""Autenticación JWT con usuarios de demostración y roles preparados para permisos futuros."""
import hashlib
import hmac
import os
from datetime import datetime, timedelta, timezone

import jwt

from .config import Settings

# Permisos por rol. Hoy los tres roles existen; la verificación ya está cableada
# en los endpoints de escritura mediante require_permission().
ROLE_PERMISSIONS = {
    "admin": {"leer", "editar", "novedades", "exportar", "auditoria"},
    "oficial_semana": {"leer", "editar", "novedades", "exportar", "auditoria"},
    "consulta": {"leer", "exportar"},
}

_ITER = 120_000


def _hash(password: str, salt: bytes) -> bytes:
    return hashlib.pbkdf2_hmac("sha256", password.encode(), salt, _ITER)


def _make_user(username: str, password: str, role: str, nombre: str) -> dict:
    salt = os.urandom(16)
    return {"username": username, "salt": salt, "hash": _hash(password, salt), "role": role, "nombre": nombre}


# Usuarios de DEMOSTRACIÓN (sobrescribibles por entorno). Reemplazar por BD en fase 2.
_DEMO = [
    ("admin", os.getenv("OSOFTIC_ADMIN_PASSWORD", "osoftic2026"), "admin", "Administrador OSOFTIC"),
    ("oficial", os.getenv("OSOFTIC_OFICIAL_PASSWORD", "oficial2026"), "oficial_semana", "Oficial de Semana"),
    ("consulta", os.getenv("OSOFTIC_CONSULTA_PASSWORD", "consulta2026"), "consulta", "Usuario de consulta"),
]
_USERS = {u[0]: _make_user(*u) for u in _DEMO}


def authenticate(username: str, password: str) -> dict | None:
    user = _USERS.get(username.strip().lower())
    # comparación en tiempo constante, aun si el usuario no existe
    salt = user["salt"] if user else b"\0" * 16
    ok = hmac.compare_digest(_hash(password, salt), user["hash"] if user else b"\0" * 32)
    return user if (user and ok) else None


def create_token(user: dict, s: Settings) -> str:
    now = datetime.now(timezone.utc)
    payload = {
        "sub": user["username"], "role": user["role"], "name": user["nombre"],
        "iat": now, "exp": now + timedelta(minutes=s.jwt_minutes),
    }
    return jwt.encode(payload, s.jwt_secret, algorithm=s.jwt_algorithm)


def decode_token(token: str, s: Settings) -> dict:
    return jwt.decode(token, s.jwt_secret, algorithms=[s.jwt_algorithm])
