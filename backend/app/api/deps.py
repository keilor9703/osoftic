from datetime import datetime

import jwt
from fastapi import Depends, HTTPException, Query, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from ..core import clock
from ..core.security import ROLE_PERMISSIONS, decode_token
from ..services.context import Context

bearer = HTTPBearer(auto_error=False)


def get_ctx(request: Request) -> Context:
    return request.app.state.ctx


def current_user(request: Request, cred: HTTPAuthorizationCredentials | None = Depends(bearer)) -> dict:
    if not cred:
        raise HTTPException(401, "No autenticado", headers={"WWW-Authenticate": "Bearer"})
    try:
        p = decode_token(cred.credentials, request.app.state.ctx.settings)
    except jwt.ExpiredSignatureError:
        raise HTTPException(401, "La sesión expiró", headers={"WWW-Authenticate": "Bearer"})
    except jwt.PyJWTError:
        raise HTTPException(401, "Token inválido", headers={"WWW-Authenticate": "Bearer"})
    return {"username": p["sub"], "role": p["role"], "name": p.get("name", p["sub"])}


def require_permission(perm: str):
    def dep(user: dict = Depends(current_user)) -> dict:
        if perm not in ROLE_PERMISSIONS.get(user["role"], set()):
            raise HTTPException(403, "No tiene permisos para esta acción")
        return user
    return dep


def fecha_corte(fecha: str | None = Query(None, description="AAAA-MM-DD; por defecto hoy"),
                hora: str | None = Query(None, description="HH:MM; por defecto, si la fecha es hoy, la hora actual de Colombia")) -> datetime:
    """Instante con el que se evalúan las novedades (fecha + hora)."""
    try:
        t = clock.parse_hora(hora)
    except (ValueError, TypeError):
        raise HTTPException(422, "hora debe ser HH:MM")
    if not fecha:
        return clock.corte(None, t)
    try:
        return clock.corte(datetime.fromisoformat(fecha).date(), t)
    except ValueError:
        raise HTTPException(422, "fecha debe ser AAAA-MM-DD")
