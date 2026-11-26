import logging

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from .api.routes import router
from .core.config import Settings, load_settings
from .core.errors import OsofticError
from .services.context import Context

log = logging.getLogger("osoftic")


def create_app(settings: Settings | None = None) -> FastAPI:
    s = settings or load_settings()
    app = FastAPI(title="OSOFTIC API", version="1.0.0")
    app.state.ctx = Context(s)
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
