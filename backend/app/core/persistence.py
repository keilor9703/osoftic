"""Persistencia externa en un repositorio PRIVADO de GitHub.

Render (plan gratis) borra su disco al reiniciar o dormirse. Este módulo:
  1. al arrancar, RESTAURA desde el repositorio de datos los archivos que falten en local;
  2. mientras corre, SUBE cada archivo que cambie (Excel, auditoría, formaciones, reglas).
El historial de commits del repositorio de datos sirve además como respaldo versionado.
Nunca se sube nada si el repositorio es público (son datos personales).
"""
import base64
import hashlib
import json
import logging
import os
import sqlite3
import tempfile
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

log = logging.getLogger("osoftic.persistencia")


class GitHubStore:
    def __init__(self, token: str, repo: str, branch: str = "main", base_path: str = "datos", api_url: str = "https://api.github.com"):
        self.token, self.repo, self.branch = token, repo, branch
        self.base, self.api = base_path.strip("/"), api_url.rstrip("/")
        self._sha: dict[str, str] = {}

    def _req(self, method: str, path: str, body: dict | None = None, raw: bool = False):
        req = urllib.request.Request(
            f"{self.api}{path}", method=method, data=json.dumps(body).encode() if body is not None else None,
            headers={"Authorization": f"Bearer {self.token}", "User-Agent": "osoftic",
                     "Accept": "application/vnd.github.raw+json" if raw else "application/vnd.github+json",
                     "X-GitHub-Api-Version": "2022-11-28", "Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=40) as r:
                return r.status, r.read()
        except urllib.error.HTTPError as e:
            return e.code, e.read()

    def _ruta(self, name: str) -> str:
        return f"/repos/{self.repo}/contents/{urllib.parse.quote(self.base + '/' + name)}"

    def verificar(self) -> None:
        """Debe existir, ser accesible y ser PRIVADO."""
        st, data = self._req("GET", f"/repos/{self.repo}")
        if st != 200:
            raise RuntimeError(f"No se pudo acceder al repositorio de datos {self.repo} (HTTP {st}). Revise el token y el nombre.")
        if not json.loads(data).get("private"):
            raise RuntimeError(f"El repositorio {self.repo} es PÚBLICO. Por seguridad no se guardan datos personales allí: hágalo privado.")

    def get(self, name: str) -> bytes | None:
        st, data = self._req("GET", f"{self._ruta(name)}?ref={urllib.parse.quote(self.branch)}", raw=True)
        if st == 404:
            return None
        if st != 200:
            raise RuntimeError(f"GitHub respondió {st} al leer {name}")
        return data

    def _sha_actual(self, name: str) -> str | None:
        st, data = self._req("GET", f"{self._ruta(name)}?ref={urllib.parse.quote(self.branch)}")
        return json.loads(data).get("sha") if st == 200 else None

    def put(self, name: str, data: bytes, mensaje: str) -> None:
        for intento in range(2):
            sha = self._sha.get(name) or self._sha_actual(name)
            body = {"message": mensaje, "content": base64.b64encode(data).decode(), "branch": self.branch}
            if sha:
                body["sha"] = sha
            st, resp = self._req("PUT", self._ruta(name), body)
            if st in (200, 201):
                self._sha[name] = json.loads(resp)["content"]["sha"]
                return
            self._sha.pop(name, None)           # sha desactualizado: se vuelve a consultar
            if st not in (409, 422):
                break
        raise RuntimeError(f"GitHub respondió {st} al guardar {name}: {resp[:200]!r}")


@dataclass
class Item:
    name: str          # nombre en el repositorio de datos
    path: Path         # ubicación local
    sqlite: bool = False


def _sha(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


class Syncer:
    def __init__(self, store, items: list[Item], interval: float = 10.0):
        self.store, self.items, self.interval = store, items, interval
        self._llave: dict[str, tuple] = {}       # nombre -> (mtime_ns, size) de la última revisión
        self._hash: dict[str, str] = {}          # nombre -> sha de lo último subido/restaurado
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self.activa = True
        self.ultima: str | None = None
        self.error: str | None = None
        self.restaurados: list[str] = []

    # ---- estado visible en la app
    def estado(self) -> dict:
        return {"activa": self.activa, "ultima_sincronizacion": self.ultima, "error": self.error, "restaurados": self.restaurados}

    # ---- restaurar al arrancar
    def restaurar(self) -> None:
        try:
            self.store.verificar()
            for it in self.items:
                if it.path.exists():
                    continue
                data = self.store.get(it.name)
                if data is None:
                    continue
                it.path.parent.mkdir(parents=True, exist_ok=True)
                it.path.write_bytes(data)
                self._hash[it.name] = _sha(data)
                self.restaurados.append(it.name)
                log.info("Restaurado desde el repositorio de datos: %s", it.name)
        except Exception as e:  # sin red o sin permisos: la app arranca igual, pero lo informa
            self.error = str(e)
            if "PÚBLICO" in str(e):
                self.activa = False
            log.error("Persistencia: %s", e)

    # ---- subir lo que cambió
    def _bytes(self, it: Item) -> bytes | None:
        if not it.path.exists():
            return None
        if not it.sqlite:
            return it.path.read_bytes()
        fd, tmp = tempfile.mkstemp(suffix=".db"); os.close(fd)
        try:
            src, dst = sqlite3.connect(it.path), sqlite3.connect(tmp)
            with dst:
                src.backup(dst)                      # copia consistente aunque haya escrituras
            src.close(); dst.close()
            return Path(tmp).read_bytes()
        finally:
            Path(tmp).unlink(missing_ok=True)

    def sincronizar(self) -> int:
        """Sube los archivos que cambiaron. Devuelve cuántos subió."""
        if not self.activa:
            return 0
        n = 0
        try:
            for it in self.items:
                if not it.path.exists():
                    continue
                st = it.path.stat()
                llave = (st.st_mtime_ns, st.st_size)
                if self._llave.get(it.name) == llave:
                    continue
                data = self._bytes(it)
                if data is not None and _sha(data) != self._hash.get(it.name):
                    self.store.put(it.name, data, f"OSOFTIC: actualiza {it.name} ({datetime.now(timezone.utc):%Y-%m-%d %H:%M:%S} UTC)")
                    self._hash[it.name] = _sha(data)
                    n += 1
                self._llave[it.name] = llave
            self.ultima = datetime.now(timezone.utc).isoformat(timespec="seconds")
            self.error = None
        except Exception as e:
            self.error = str(e)
            log.error("Persistencia (se reintenta): %s", e)
        return n

    def _bucle(self):
        while not self._stop.wait(self.interval):
            self.sincronizar()

    def iniciar(self):
        self._thread = threading.Thread(target=self._bucle, name="osoftic-sync", daemon=True)
        self._thread.start()

    def detener(self):
        self._stop.set()
        self.sincronizar()                           # última subida antes de apagar
