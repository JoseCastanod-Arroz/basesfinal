"""Logs de monitoreo por terminal.

Imprime en la consola el flujo de datos y las réplicas entre nodos, con
colores ligeros (ANSI) y marca de tiempo. Es el "panel de monitoreo", pero en
texto, para verlo en vivo mientras se usa la app.
"""

from __future__ import annotations

import sys
from datetime import datetime

_COLORES = {
    "info": "\033[36m",    # cian
    "ok": "\033[32m",      # verde
    "warn": "\033[33m",    # amarillo
    "error": "\033[31m",   # rojo
    "flujo": "\033[35m",   # magenta
}
_RESET = "\033[0m"

# Si la salida no es una terminal (p.ej. redirigida a archivo), sin colores.
_USAR_COLOR = sys.stdout.isatty()


def _linea(nivel: str, mensaje: str) -> None:
    hora = datetime.now().strftime("%H:%M:%S")
    etiqueta = nivel.upper().ljust(5)
    if _USAR_COLOR:
        color = _COLORES.get(nivel, "")
        print(f"\033[90m[{hora}]{_RESET} {color}{etiqueta}{_RESET} {mensaje}")
    else:
        print(f"[{hora}] {etiqueta} {mensaje}")


def info(msg: str) -> None:
    _linea("info", msg)


def ok(msg: str) -> None:
    _linea("ok", msg)


def warn(msg: str) -> None:
    _linea("warn", msg)


def error(msg: str) -> None:
    _linea("error", msg)


def flujo(origen: str, destino: str, detalle: str) -> None:
    """Un movimiento de datos entre nodos."""
    _linea("flujo", f"{origen} \u2192 {destino}  ({detalle})")


def seccion(titulo: str) -> None:
    print()
    if _USAR_COLOR:
        print(f"\033[1m=== {titulo} ==={_RESET}")
    else:
        print(f"=== {titulo} ===")


def tabla_auditoria(filas: list[dict]) -> None:
    """Vuelca el panel de auditoría (lo que registró la base) a la terminal."""
    seccion("Auditoría: flujo entre nodos")
    if not filas:
        info("(sin eventos registrados todavía)")
        return
    for a in filas:
        estado = a.get("estado", "")
        nivel = "ok" if estado == "ok" else "error"
        _linea(
            nivel,
            f"{str(a.get('momento',''))[:19]}  {a.get('operacion',''):<18} "
            f"{(a.get('flujo') or ''):<18} {a.get('detalle') or ''}",
        )


def tabla_replicas(filas: list[dict]) -> None:
    seccion("Réplicas por nodo")
    for r in filas:
        info(
            f"{r['nodo']}: usuarios={r['usuarios_locales']} "
            f"alias(réplica dir.)={r['alias_conocidos']} "
            f"sin_confirmar={r['alias_sin_conf']} canciones_feed={r['canciones_feed']}"
        )


def estado_nodos(filas: list[dict]) -> None:
    seccion("Estado de nodos")
    for e in filas:
        if e["estado"] == "activo":
            ok(f"{e['nodo']}: activo")
        else:
            error(f"{e['nodo']}: CAÍDO")
