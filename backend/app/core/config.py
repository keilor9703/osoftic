"""Configuración de la aplicación (variables de entorno con valores por defecto de desarrollo)."""
import os
import warnings
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]


@dataclass(frozen=True)
class Settings:
    excel_path: Path
    backup_dir: Path
    audit_db: Path
    reglas_path: Path
    jwt_secret: str
    jwt_algorithm: str = "HS256"
    jwt_minutes: int = 480
    max_backups: int = 50
    cors_origins: tuple = ("http://localhost:5173", "http://127.0.0.1:5173")
    production: bool = False
    max_upload_mb: int = 15
    overrides_path: Path | None = None
    formaciones_db: Path | None = None
    # respaldo externo en un repositorio PRIVADO de GitHub (opcional)
    github_token: str | None = None
    github_repo: str | None = None
    github_branch: str | None = None
    github_path: str = "datos"
    github_api: str = "https://api.github.com"
    sync_interval: float = 10.0

    @property
    def overrides_file(self) -> Path:
        return self.overrides_path or self.excel_path.parent / "reglas_novedades.json"

    @property
    def formaciones_file(self) -> Path:
        return self.formaciones_db or self.audit_db.parent / "formaciones.db"

    @property
    def inactivos_file(self) -> Path:
        return self.excel_path.parent / "personal_inactivos.json"

    @property
    def meta_file(self) -> Path:
        return self.excel_path.with_suffix(".meta.json")


def load_settings() -> Settings:
    data = Path(os.getenv("OSOFTIC_DATA_DIR", ROOT / "data"))
    production = os.getenv("OSOFTIC_ENV", "").lower() == "production"
    secret = os.getenv("OSOFTIC_JWT_SECRET")
    if production and (not secret or len(secret) < 32):
        raise RuntimeError("Producción: OSOFTIC_JWT_SECRET es obligatorio y debe tener al menos 32 caracteres")
    if not secret:
        warnings.warn("OSOFTIC_JWT_SECRET no definido: usando clave de DESARROLLO. No usar en producción.")
        secret = "dev-only-secret-change-me-0123456789abcdef"
    return Settings(
        excel_path=Path(os.getenv("OSOFTIC_EXCEL_PATH", data / "OFTIC.xlsx")),
        backup_dir=Path(os.getenv("OSOFTIC_BACKUP_DIR", data / "backups")),
        audit_db=Path(os.getenv("OSOFTIC_AUDIT_DB", data / "audit.db")),
        reglas_path=Path(os.getenv("OSOFTIC_REGLAS", ROOT / "backend" / "config" / "reglas.yaml")),
        jwt_secret=secret,
        jwt_minutes=int(os.getenv("OSOFTIC_JWT_MINUTES", "480")),
        max_backups=int(os.getenv("OSOFTIC_MAX_BACKUPS", "50")),
        production=production,
        github_token=os.getenv("OSOFTIC_GITHUB_TOKEN") or None,
        github_repo=os.getenv("OSOFTIC_GITHUB_REPO") or None,
        github_branch=os.getenv("OSOFTIC_GITHUB_BRANCH") or None,
        github_path=os.getenv("OSOFTIC_GITHUB_PATH", "datos"),
        cors_origins=tuple(o.strip().rstrip("/") for o in os.getenv("OSOFTIC_CORS_ORIGINS", "").split(",") if o.strip())
        or Settings.__dataclass_fields__["cors_origins"].default,
    )
