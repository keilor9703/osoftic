class OsofticError(Exception):
    status = 400
    code = "error"

    def __init__(self, message: str, **extra):
        super().__init__(message)
        self.message = message
        self.extra = extra


class NotFound(OsofticError):
    status = 404
    code = "no_encontrado"


class ValidationFailed(OsofticError):
    status = 422
    code = "validacion"


class Conflict(OsofticError):
    """El registro cambió desde que el usuario lo leyó (control de concurrencia)."""
    status = 409
    code = "conflicto"


class IntegrityError(OsofticError):
    status = 500
    code = "integridad"


class SinArchivo(OsofticError):
    """Aún no se ha cargado el Excel de trabajo."""
    status = 409
    code = "sin_archivo"
