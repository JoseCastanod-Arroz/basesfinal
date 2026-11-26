"""Capa de acceso a PostgreSQL.

Soporta psycopg (v3) o psycopg2, lo que esté instalado. Expone una clase
Conexion con helpers para ejecutar funciones SQL dentro de un nodo
(search_path) o en el orquestador (public), siempre en transacciones cortas.
"""

from __future__ import annotations

from contextlib import contextmanager
from typing import Any, Iterable, Sequence

from .config import ConfigBD

# --- Selección de driver -------------------------------------------------
_DRIVER = None
try:  # psycopg 3
    import psycopg  # type: ignore

    _DRIVER = "psycopg3"
except ImportError:  # pragma: no cover
    try:
        import psycopg2  # type: ignore
        import psycopg2.extras  # type: ignore

        _DRIVER = "psycopg2"
    except ImportError:
        _DRIVER = None


class DriverNoDisponible(RuntimeError):
    pass


def _conectar(cfg: ConfigBD):
    if _DRIVER == "psycopg3":
        return psycopg.connect(cfg.dsn(), autocommit=False)
    if _DRIVER == "psycopg2":
        return psycopg2.connect(**cfg.kwargs())
    raise DriverNoDisponible(
        "No hay driver de PostgreSQL instalado. Instala 'psycopg[binary]' "
        "(recomendado) o 'psycopg2-binary'."
    )


class Conexion:
    """Envuelve una conexión y ofrece transacciones cortas.

    Cada llamada a `uno`, `todos` o `ejecutar` corre en su propia transacción
    (commit al terminar, rollback si hay error), igual que cada \\i del plan
    de la base. Para agrupar varias operaciones usa `transaccion()`.
    """

    def __init__(self, cfg: ConfigBD):
        self._cfg = cfg
        self._conn = _conectar(cfg)

    # -- bajo nivel --------------------------------------------------------
    def _cursor(self):
        if _DRIVER == "psycopg2":
            return self._conn.cursor(cursor_factory=psycopg2.extras.DictCursor)
        return self._conn.cursor()  # psycopg3 devuelve tuplas; ver _filas

    @staticmethod
    def _nombres(cur) -> list[str]:
        return [d[0] for d in cur.description] if cur.description else []

    def _filas(self, cur) -> list[dict]:
        cols = self._nombres(cur)
        return [dict(zip(cols, fila)) for fila in cur.fetchall()]

    # -- manejo de search_path --------------------------------------------
    def _set_nodo(self, cur, nodo: str | None) -> None:
        if nodo:
            cur.execute("SET search_path TO %s, public;" % _ident(nodo))
        else:
            cur.execute("SET search_path TO public;")

    # -- API de alto nivel -------------------------------------------------
    def ejecutar(self, sql: str, params: Sequence[Any] = (), nodo: str | None = None):
        with self._auto() as cur:
            self._set_nodo(cur, nodo)
            cur.execute(sql, params)

    def uno(self, sql: str, params: Sequence[Any] = (), nodo: str | None = None):
        with self._auto() as cur:
            self._set_nodo(cur, nodo)
            cur.execute(sql, params)
            filas = self._filas(cur)
            return filas[0] if filas else None

    def todos(self, sql: str, params: Sequence[Any] = (), nodo: str | None = None) -> list[dict]:
        with self._auto() as cur:
            self._set_nodo(cur, nodo)
            cur.execute(sql, params)
            return self._filas(cur)

    def escalar(self, sql: str, params: Sequence[Any] = (), nodo: str | None = None):
        fila = self.uno(sql, params, nodo)
        if not fila:
            return None
        return next(iter(fila.values()))

    # -- transacciones -----------------------------------------------------
    @contextmanager
    def _auto(self):
        """Una transacción corta: commit al salir, rollback si falla."""
        cur = self._cursor()
        try:
            yield cur
            self._conn.commit()
        except Exception:
            self._conn.rollback()
            raise
        finally:
            cur.close()

    @contextmanager
    def transaccion(self, nodo: str | None = None):
        """Agrupa varias operaciones del mismo nodo en una transacción."""
        cur = self._cursor()
        try:
            self._set_nodo(cur, nodo)
            yield cur
            self._conn.commit()
        except Exception:
            self._conn.rollback()
            raise
        finally:
            cur.close()

    def cerrar(self) -> None:
        try:
            self._conn.close()
        except Exception:
            pass

    def __enter__(self) -> "Conexion":
        return self

    def __exit__(self, *exc) -> None:
        self.cerrar()


def _ident(nombre: str) -> str:
    """Escapa un identificador de schema para interpolarlo con seguridad.

    Solo se permiten nombres de nodo simples; cualquier comilla se duplica.
    """
    limpio = nombre.replace('"', '""')
    return f'"{limpio}"'


def driver_actual() -> str | None:
    return _DRIVER
