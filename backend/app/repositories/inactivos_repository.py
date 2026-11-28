"""Personal desactivado. Se guarda aparte porque el Excel no admite columnas nuevas; es reversible."""
import json
import os
import threading
from datetime import datetime, timezone
from pathlib import Path


class InactivosStore:
    def __init__(self, path: Path):
        self.path = Path(path)
        self._lock = threading.Lock()

    def todos(self) -> dict:
        try:
            return json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}

    def _guardar(self, d: dict):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
        os.replace(tmp, self.path)

    def desactivar(self, id_: str, motivo: str, por: str, fecha: str):
        with self._lock:
            d = self.todos()
            d[id_] = {"motivo": motivo, "desde": fecha, "por": por, "registrado": datetime.now(timezone.utc).isoformat(timespec="seconds")}
            self._guardar(d)

    def reactivar(self, id_: str) -> bool:
        with self._lock:
            d = self.todos()
            existe = d.pop(id_, None) is not None
            if existe:
                self._guardar(d)
            return existe
