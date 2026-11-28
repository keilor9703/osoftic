import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from .api.routes import router
from .core.config import Settings, load_settings
from .core.errors import OsofticError
from .core.persistence import GitHubStore, Item, Syncer
from .core.security import configure_users
from .services.context import Context

log = logging.getLogger("osoftic")


def create_app(settings: Settings | None = None) -> FastAPI:
    s = settings or load_settings()
    configure_users(s.production)
    syncer = None
    if s.github_token and s.github_repo:
        syncer = Syncer(GitHubStore(s.github_token, s.github_repo, s.github_branch, s.github_path, s.github_api), [
            Item("OFTIC.xlsx", s.excel_path), Item("OFTIC.meta.json", s.meta_file),
            Item("reglas_novedades.json", s.overrides_file), Item("personal_inactivos.json", s.inactivos_file),
            Item("audit.db", s.audit_db, sqlite=True), Item("formaciones.db", s.formaciones_file, sqlite=True)], s.sync_interval)
        syncer.restaurar()          # ANTES de abrir el Excel y las bases: recupera lo guardado
    elif s.production:
        log.warning("Sin respaldo externo (OSOFTIC_GITHUB_TOKEN/REPO): el disco de Render es efímero y los datos se perderán al reiniciar.")

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        if syncer:
            syncer.iniciar()
        yield
        if syncer:
            syncer.detener()

    app = FastAPI(lifespan=lifespan, title="OSOFTIC API", version="1.0.0",
                  docs_url=None if s.production else "/docs", redoc_url=None, openapi_url=None if s.production else "/openapi.json")
    app.state.ctx = Context(s)
    app.state.ctx.syncer = syncer
    app.add_middleware(CORSMiddleware, allow_origins=list(s.cors_origins), allow_methods=["*"],
                       allow_headers=["*"], allow_credentials=False)

    @app.exception_handler(OsofticError)
    async def handle(_: Request, exc: OsofticError):
        return JSONResponse(status_code=exc.status, content={"detail": exc.message, "code": exc.code, **exc.extra})

    @app.exception_handler(Exception)
    async def unhandled(_: Request, exc: Exception):
        log.exception("Error no controlado")
        return JSONResponse(status_code=500, content={"detail": "Error interno del servidor", "code": "interno"})

    app.include_router(router)
    return app


app = create_app() if __name__ != "__main__" else None
