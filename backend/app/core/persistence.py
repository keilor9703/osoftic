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
    def __init__(self, token: str, repo: str, branch: str | None = None, base_path: str = "datos", api_url: str = "https://api.github.com"):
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

    @property
    def _rama(self) -> str:
        return self.branch or "main"

    def _ruta(self, name: str) -> str:
        return f"/repos/{self.repo}/contents/{urllib.parse.quote(self.base + '/' + name)}"

    def verificar(self) -> None:
        """Comprueba, con mensajes accionables: acceso, repositorio privado, permiso de escritura y rama."""
        st, data = self._req("GET", f"/repos/{self.repo}")
        if st == 401:
            raise RuntimeError("GitHub rechazó el token (HTTP 401): está mal copiado, vencido o revocado. Genere uno nuevo y actualice OSOFTIC_GITHUB_TOKEN.")
        if st in (403, 404):
            raise RuntimeError(f"No se encuentra el repositorio «{self.repo}» o el token no tiene acceso a él (HTTP {st}). Revise que OSOFTIC_GITHUB_REPO sea exactamente "
                               "usuario/repositorio y que el token (Fine-grained) incluya ese repositorio en «Only select repositories».")
        if st != 200:
            raise RuntimeError(f"GitHub respondió HTTP {st} al consultar {self.repo}")
        info = json.loads(data)
        if not info.get("private"):
            raise RuntimeError(f"El repositorio {self.repo} es PÚBLICO. Por seguridad no se guardan datos personales allí: hágalo privado.")
        perms = info.get("permissions")
        if perms is not None and not perms.get("push"):
            raise RuntimeError("El token solo puede LEER el repositorio. Edite el token y dé el permiso «Contents: Read and write».")
        self.branch = self.branch or info.get("default_branch") or "main"
        st, _ = self._req("GET", f"/repos/{self.repo}/branches/{urllib.parse.quote(self.branch)}")
        if st == 404:
            raise RuntimeError(f"La rama «{self.branch}» no existe en {self.repo}. Si el repositorio está vacío, créelo con «Add a README»; "
                               "si su rama principal se llama distinto, defina OSOFTIC_GITHUB_BRANCH.")

    def get(self, name: str) -> bytes | None:
        st, data = self._req("GET", f"{self._ruta(name)}?ref={urllib.parse.quote(self._rama)}", raw=True)
        if st == 404:
            return None
        if st != 200:
            raise RuntimeError(f"GitHub respondió {st} al leer {name}")
        return data

    def _sha_actual(self, name: str) -> str | None:
        st, data = self._req("GET", f"{self._ruta(name)}?ref={urllib.parse.quote(self._rama)}")
        return json.loads(data).get("sha") if st == 200 else None

    def put(self, name: str, data: bytes, mensaje: str) -> None:
        for intento in range(2):
            sha = self._sha.get(name) or self._sha_actual(name)
            body = {"message": mensaje, "content": base64.b64encode(data).decode(), "branch": self._rama}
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
        return {"activa": self.activa, "ultima_sincronizacion": self.ultima, "error": self.error, "restaurados": self.restaurados,
                "repositorio": getattr(self.store, "repo", None), "rama": getattr(self.store, "branch", None)}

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
        except Exception as e:
            # La app arranca igual, pero SIN subir nada: así un fallo de configuración o de red al iniciar
            # no puede reemplazar los datos buenos del repositorio por archivos vacíos recién creados.
            self.activa = False
            self.error = f"{e} Corrija la configuración y reinicie el servicio; mientras tanto los cambios NO se respaldan."
            log.error("Persistencia desactivada: %s", e)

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
