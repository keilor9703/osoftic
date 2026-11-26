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


def load_settings() -> Settings:
    data = Path(os.getenv("OSOFTIC_DATA_DIR", ROOT / "data"))
    secret = os.getenv("OSOFTIC_JWT_SECRET")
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
    )
