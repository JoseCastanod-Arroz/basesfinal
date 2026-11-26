"""Configuración de conexión, leída de variables de entorno.

Lee un archivo .env en la raíz del proyecto si existe (sin depender de
python-dotenv): solo pares CLAVE=valor, una por línea.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

_RAIZ = Path(__file__).resolve().parent.parent


def _cargar_env() -> None:
    """Carga .env en os.environ sin pisar variables ya definidas."""
    archivo = _RAIZ / ".env"
    if not archivo.exists():
        return
    for linea in archivo.read_text(encoding="utf-8").splitlines():
        linea = linea.strip()
        if not linea or linea.startswith("#") or "=" not in linea:
            continue
        clave, _, valor = linea.partition("=")
        clave, valor = clave.strip(), valor.strip().strip('"').strip("'")
        os.environ.setdefault(clave, valor)


@dataclass(frozen=True)
class ConfigBD:
    host: str
    puerto: int
    usuario: str
    password: str
    base: str

    def dsn(self) -> str:
        return (
            f"host={self.host} port={self.puerto} dbname={self.base} "
            f"user={self.usuario} password={self.password}"
        )

    def kwargs(self) -> dict:
        return {
            "host": self.host,
            "port": self.puerto,
            "dbname": self.base,
            "user": self.usuario,
            "password": self.password,
        }


def cargar_config() -> ConfigBD:
    _cargar_env()
    return ConfigBD(
        host=os.environ.get("PGHOST", "localhost"),
        puerto=int(os.environ.get("PGPORT", "5432")),
        usuario=os.environ.get("PGUSER", "postgres"),
        password=os.environ.get("PGPASSWORD", "postgres"),
        base=os.environ.get("PGDATABASE", "red_musical"),
    )
