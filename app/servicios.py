"""Servicios de dominio: una función Python por cada función SQL.

Separados en tres grupos, igual que los SQL:
  - Nodo        (operan sobre un nodo via search_path)
  - Conexión    (envían datos a otro nodo)
  - Orquestador (sincronizan el directorio central)
"""

from __future__ import annotations

from typing import Optional

from .db import Conexion


# =========================================================================
# Orquestador / infraestructura
# =========================================================================
def crear_nodo(con: Conexion, nombre: str) -> None:
    con.ejecutar("SELECT crear_nodo(%s);", (nombre,), nodo=None)


def nodos_red(con: Conexion) -> list[str]:
    filas = con.todos("SELECT nombre_nodo FROM nodos_red() ORDER BY 1;", nodo=None)
    return [f["nombre_nodo"] for f in filas]


def orquestador_leer_nodo(con: Conexion, nodo: str) -> None:
    con.ejecutar("SELECT orquestador_leer_nodo(%s);", (nodo,), nodo=None)


def orquestador_enviar_alias(con: Conexion, nodo: str) -> None:
    con.ejecutar("SELECT orquestador_enviar_alias(%s);", (nodo,), nodo=None)


def sincronizar_todo(con: Conexion) -> list[str]:
    """Flujo 6.5 completo: leer todos los nodos y luego enviarles el alias."""
    nodos = nodos_red(con)
    for n in nodos:
        orquestador_leer_nodo(con, n)
    for n in nodos:
        orquestador_enviar_alias(con, n)
    return nodos


def directorio(con: Conexion) -> list[dict]:
    return con.todos(
        "SELECT id, nombre_usuario, nodo, eliminado, version "
        "FROM public.usuario ORDER BY nodo, nombre_usuario;",
        nodo=None,
    )


# =========================================================================
# Dentro de un nodo
# =========================================================================
def registrar_usuario(
    con: Conexion, nodo: str, nombre_usuario: str, nombre_mostrar: Optional[str] = None
) -> str:
    # Opera sobre el nodo via search_path, igual que el resto de funciones de nodo.
    return con.escalar(
        "SELECT registrar_usuario(%s, %s);",
        (nombre_usuario, nombre_mostrar),
        nodo=nodo,
    )


def dar_baja_usuario(con: Conexion, nodo: str, id_usuario: str) -> None:
    con.ejecutar("SELECT dar_baja_usuario(%s);", (id_usuario,), nodo=nodo)


def publicar_cancion(
    con: Conexion,
    nodo: str,
    id_usuario: str,
    titulo: str,
    artista: Optional[str] = None,
    album: Optional[str] = None,
    genero: Optional[str] = None,
    duracion_seg: Optional[int] = None,
) -> str:
    return con.escalar(
        "SELECT publicar_cancion(%s, %s, %s, %s, %s, %s);",
        (id_usuario, titulo, artista, album, genero, duracion_seg),
        nodo=nodo,
    )


def editar_cancion(
    con: Conexion,
    nodo: str,
    id_cancion: str,
    titulo: str,
    artista: Optional[str] = None,
    album: Optional[str] = None,
    genero: Optional[str] = None,
    duracion_seg: Optional[int] = None,
) -> None:
    con.ejecutar(
        "SELECT editar_cancion(%s, %s, %s, %s, %s, %s);",
        (id_cancion, titulo, artista, album, genero, duracion_seg),
        nodo=nodo,
    )


def borrar_cancion(con: Conexion, nodo: str, id_cancion: str) -> None:
    con.ejecutar("SELECT borrar_cancion(%s);", (id_cancion,), nodo=nodo)


def seguir(con: Conexion, nodo: str, id_usuario: str, id_alias: str) -> None:
    con.ejecutar("SELECT seguir(%s, %s);", (id_usuario, id_alias), nodo=nodo)


def dejar_de_seguir(con: Conexion, nodo: str, id_usuario: str, id_alias: str) -> None:
    con.ejecutar("SELECT dejar_de_seguir(%s, %s);", (id_usuario, id_alias), nodo=nodo)


def ver_feed(con: Conexion, nodo: str, id_usuario: str) -> list[dict]:
    return con.todos("SELECT * FROM ver_feed(%s);", (id_usuario,), nodo=nodo)


def usuarios_de_nodo(con: Conexion, nodo: str) -> list[dict]:
    return con.todos(
        "SELECT id, nombre_usuario, nombre_mostrar, eliminado "
        "FROM usuario ORDER BY nombre_usuario;",
        nodo=nodo,
    )


def canciones_de_usuario(con: Conexion, nodo: str, id_usuario: str) -> list[dict]:
    return con.todos(
        "SELECT id, titulo, artista, album, genero, duracion_seg, eliminado "
        "FROM cancion WHERE id_usuario = %s ORDER BY creado_en DESC;",
        (id_usuario,),
        nodo=nodo,
    )


def alias_de_nodo(con: Conexion, nodo: str) -> list[dict]:
    return con.todos(
        "SELECT id_alias, alias_usuario, nodo_origen, eliminado, version "
        "FROM alias ORDER BY nodo_origen, alias_usuario;",
        nodo=nodo,
    )


# =========================================================================
# Conexión entre nodos
# =========================================================================
def enviar_seguimiento(con: Conexion, nodo: str, id_usuario: str, id_alias: str) -> None:
    con.ejecutar("SELECT enviar_seguimiento(%s, %s);", (id_usuario, id_alias), nodo=nodo)


def nodos_de_fans(con: Conexion, nodo: str, id_usuario: str) -> list[str]:
    filas = con.todos("SELECT nodo_destino FROM nodos_de_fans(%s);", (id_usuario,), nodo=nodo)
    return [f["nodo_destino"] for f in filas]


def enviar_canciones(con: Conexion, nodo: str, id_usuario: str, nodo_destino: str) -> None:
    con.ejecutar(
        "SELECT enviar_canciones(%s, %s);", (id_usuario, nodo_destino), nodo=nodo
    )


def enviar_canciones_a_fans(con: Conexion, nodo: str, id_usuario: str) -> list[str]:
    """Envía las canciones del usuario a todos los nodos de sus fans."""
    destinos = nodos_de_fans(con, nodo, id_usuario)
    for destino in destinos:
        enviar_canciones(con, nodo, id_usuario, destino)
    return destinos


def necesita_sincronizar(con: Conexion, nodo: str) -> bool:
    return bool(con.escalar("SELECT necesita_sincronizar();", nodo=nodo))


# =========================================================================
# Tolerancia a fallos y monitoreo
# =========================================================================
def estado_nodos(con: Conexion) -> list[dict]:
    return con.todos("SELECT nodo, estado FROM estado_nodos() ORDER BY nodo;", nodo=None)


def tumbar_nodo(con: Conexion, nodo: str) -> None:
    con.ejecutar("SELECT tumbar_nodo(%s);", (nodo,), nodo=None)


def levantar_nodo(con: Conexion, nodo: str) -> None:
    con.ejecutar("SELECT levantar_nodo(%s);", (nodo,), nodo=None)


def panel_auditoria(con: Conexion, limite: int = 30) -> list[dict]:
    return con.todos("SELECT * FROM panel_auditoria(%s);", (limite,), nodo=None)


def panel_replicas(con: Conexion) -> list[dict]:
    return con.todos("SELECT * FROM panel_replicas();", nodo=None)
