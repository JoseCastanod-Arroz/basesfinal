"""Menú interactivo por consola para la red social musical distribuida."""

from __future__ import annotations

import sys
from typing import Callable, Optional

from . import servicios as svc
from .config import cargar_config
from .db import Conexion, DriverNoDisponible, driver_actual


# -------------------------------------------------------------------------
# Utilidades de consola
# -------------------------------------------------------------------------
def _pedir(texto: str, obligatorio: bool = True) -> Optional[str]:
    while True:
        valor = input(texto).strip()
        if valor:
            return valor
        if not obligatorio:
            return None
        print("  (este dato es obligatorio)")


def _pedir_int(texto: str) -> Optional[int]:
    valor = input(texto).strip()
    if not valor:
        return None
    try:
        return int(valor)
    except ValueError:
        print("  (no es un número, se deja vacío)")
        return None


def _elegir_nodo(con: Conexion, texto: str = "Nodo") -> Optional[str]:
    nodos = svc.nodos_red(con)
    if not nodos:
        print("  No hay nodos creados todavía.")
        return None
    print(f"  {texto}:")
    for i, n in enumerate(nodos, 1):
        print(f"    {i}. {n}")
    sel = input("  > ").strip()
    if sel.isdigit() and 1 <= int(sel) <= len(nodos):
        return nodos[int(sel) - 1]
    if sel in nodos:
        return sel
    print("  Opción no válida.")
    return None


def _tabla(filas: list[dict], columnas: Optional[list[str]] = None) -> None:
    if not filas:
        print("  (sin resultados)")
        return
    cols = columnas or list(filas[0].keys())
    anchos = {c: len(c) for c in cols}
    for f in filas:
        for c in cols:
            anchos[c] = max(anchos[c], len(str(f.get(c, ""))))
    linea = "  " + " | ".join(c.ljust(anchos[c]) for c in cols)
    print(linea)
    print("  " + "-+-".join("-" * anchos[c] for c in cols))
    for f in filas:
        print("  " + " | ".join(str(f.get(c, "")).ljust(anchos[c]) for c in cols))


def _ok(msg: str) -> None:
    print(f"  ✓ {msg}")


def _err(msg: str) -> None:
    print(f"  ✗ {msg}")


# -------------------------------------------------------------------------
# Acciones del menú
# -------------------------------------------------------------------------
def accion_crear_nodo(con: Conexion) -> None:
    nombre = _pedir("Nombre del nuevo nodo (ej. nodo_a): ")
    try:
        svc.crear_nodo(con, nombre)
        _ok(f"Nodo '{nombre}' creado.")
    except Exception as e:
        _err(str(e))


def accion_registrar_usuario(con: Conexion) -> None:
    nodo = _elegir_nodo(con, "¿En qué nodo vive el usuario?")
    if not nodo:
        return
    nombre = _pedir("Nombre de usuario: ")
    mostrar = _pedir("Nombre para mostrar (opcional): ", obligatorio=False)
    try:
        uid = svc.registrar_usuario(con, nodo, nombre, mostrar)
        _ok(f"Usuario creado con id {uid}")
        print("  Recuerda sincronizar (opción de orquestador) para que aparezca en los alias.")
    except Exception as e:
        _err(str(e))


def accion_listar_usuarios(con: Conexion) -> None:
    nodo = _elegir_nodo(con)
    if not nodo:
        return
    _tabla(svc.usuarios_de_nodo(con, nodo))


def accion_baja_usuario(con: Conexion) -> None:
    nodo = _elegir_nodo(con)
    if not nodo:
        return
    _tabla(svc.usuarios_de_nodo(con, nodo))
    uid = _pedir("id del usuario a dar de baja: ")
    try:
        svc.dar_baja_usuario(con, nodo, uid)
        _ok("Usuario dado de baja (recuerda enviar sus canciones y sincronizar).")
    except Exception as e:
        _err(str(e))


def accion_publicar_cancion(con: Conexion) -> None:
    nodo = _elegir_nodo(con)
    if not nodo:
        return
    _tabla(svc.usuarios_de_nodo(con, nodo))
    uid = _pedir("id del usuario autor: ")
    titulo = _pedir("Título: ")
    artista = _pedir("Artista (opcional): ", obligatorio=False)
    album = _pedir("Álbum (opcional): ", obligatorio=False)
    genero = _pedir("Género (opcional): ", obligatorio=False)
    dur = _pedir_int("Duración en segundos (opcional): ")
    try:
        cid = svc.publicar_cancion(con, nodo, uid, titulo, artista, album, genero, dur)
        _ok(f"Canción publicada con id {cid}")
        print("  Para que la vean sus fans, usa 'Enviar canciones a fans'.")
    except Exception as e:
        _err(str(e))


def accion_editar_cancion(con: Conexion) -> None:
    nodo = _elegir_nodo(con)
    if not nodo:
        return
    cid = _pedir("id de la canción: ")
    titulo = _pedir("Nuevo título: ")
    artista = _pedir("Artista (opcional): ", obligatorio=False)
    album = _pedir("Álbum (opcional): ", obligatorio=False)
    genero = _pedir("Género (opcional): ", obligatorio=False)
    dur = _pedir_int("Duración en segundos (opcional): ")
    try:
        svc.editar_cancion(con, nodo, cid, titulo, artista, album, genero, dur)
        _ok("Canción editada.")
    except Exception as e:
        _err(str(e))


def accion_borrar_cancion(con: Conexion) -> None:
    nodo = _elegir_nodo(con)
    if not nodo:
        return
    cid = _pedir("id de la canción a borrar: ")
    try:
        svc.borrar_cancion(con, nodo, cid)
        _ok("Canción borrada.")
    except Exception as e:
        _err(str(e))


def accion_listar_canciones(con: Conexion) -> None:
    nodo = _elegir_nodo(con)
    if not nodo:
        return
    uid = _pedir("id del usuario: ")
    _tabla(svc.canciones_de_usuario(con, nodo, uid))


def accion_ver_alias(con: Conexion) -> None:
    nodo = _elegir_nodo(con)
    if not nodo:
        return
    _tabla(svc.alias_de_nodo(con, nodo))


def accion_seguir(con: Conexion) -> None:
    nodo = _elegir_nodo(con, "Nodo del usuario que sigue")
    if not nodo:
        return
    print("  Usuarios del nodo:")
    _tabla(svc.usuarios_de_nodo(con, nodo))
    uid = _pedir("id del usuario (fan): ")
    print("  Ídolos disponibles en el directorio local (alias):")
    _tabla(svc.alias_de_nodo(con, nodo))
    id_alias = _pedir("id_alias del ídolo a seguir: ")
    try:
        svc.seguir(con, nodo, uid, id_alias)
        _ok("Seguimiento creado localmente.")
        svc.enviar_seguimiento(con, nodo, uid, id_alias)
        _ok("Seguimiento enviado al nodo del ídolo.")
    except Exception as e:
        _err(str(e))


def accion_dejar_seguir(con: Conexion) -> None:
    nodo = _elegir_nodo(con, "Nodo del usuario que deja de seguir")
    if not nodo:
        return
    uid = _pedir("id del usuario (fan): ")
    id_alias = _pedir("id_alias del ídolo: ")
    try:
        svc.dejar_de_seguir(con, nodo, uid, id_alias)
        svc.enviar_seguimiento(con, nodo, uid, id_alias)
        _ok("Dejó de seguir y se avisó al nodo del ídolo.")
    except Exception as e:
        _err(str(e))


def accion_ver_feed(con: Conexion) -> None:
    nodo = _elegir_nodo(con)
    if not nodo:
        return
    uid = _pedir("id del usuario: ")
    filas = svc.ver_feed(con, nodo, uid)
    _tabla(
        filas,
        ["idolo", "nodo_idolo", "titulo", "artista", "album", "genero", "duracion_seg", "publicada_en"],
    )


def accion_enviar_canciones(con: Conexion) -> None:
    nodo = _elegir_nodo(con, "Nodo del autor")
    if not nodo:
        return
    uid = _pedir("id del usuario autor: ")
    try:
        destinos = svc.enviar_canciones_a_fans(con, nodo, uid)
        if destinos:
            _ok(f"Canciones enviadas a: {', '.join(destinos)}")
        else:
            print("  Este usuario no tiene fans activos en otros nodos todavía.")
    except Exception as e:
        _err(str(e))


def accion_sincronizar(con: Conexion) -> None:
    try:
        nodos = svc.sincronizar_todo(con)
        _ok(f"Orquestador sincronizado con: {', '.join(nodos)}")
    except Exception as e:
        _err(str(e))


def accion_ver_directorio(con: Conexion) -> None:
    _tabla(svc.directorio(con))


def accion_estado_sincronizacion(con: Conexion) -> None:
    for n in svc.nodos_red(con):
        pendiente = svc.necesita_sincronizar(con, n)
        estado = "necesita sincronizar" if pendiente else "al día"
        print(f"  {n}: {estado}")


# -------------------------------------------------------------------------
# Bucle principal
# -------------------------------------------------------------------------
_MENU: list[tuple[str, Optional[Callable[[Conexion], None]]]] = [
    ("--- Nodos y usuarios ---", None),
    ("Crear nodo", accion_crear_nodo),
    ("Registrar usuario", accion_registrar_usuario),
    ("Listar usuarios de un nodo", accion_listar_usuarios),
    ("Dar de baja usuario", accion_baja_usuario),
    ("--- Canciones ---", None),
    ("Publicar canción", accion_publicar_cancion),
    ("Editar canción", accion_editar_cancion),
    ("Borrar canción", accion_borrar_cancion),
    ("Listar canciones de un usuario", accion_listar_canciones),
    ("Enviar canciones a los fans", accion_enviar_canciones),
    ("--- Seguimientos y feed ---", None),
    ("Seguir a alguien", accion_seguir),
    ("Dejar de seguir", accion_dejar_seguir),
    ("Ver feed de un usuario", accion_ver_feed),
    ("Ver alias (directorio local) de un nodo", accion_ver_alias),
    ("--- Orquestador ---", None),
    ("Sincronizar orquestador <-> nodos", accion_sincronizar),
    ("Ver directorio del orquestador", accion_ver_directorio),
    ("Estado de sincronización por nodo", accion_estado_sincronizacion),
]


def _imprimir_menu() -> dict[str, Callable[[Conexion], None]]:
    print("\n==== Red social musical distribuida ====")
    opciones: dict[str, Callable[[Conexion], None]] = {}
    numero = 1
    for etiqueta, accion in _MENU:
        if accion is None:
            print(f"\n{etiqueta}")
            continue
        print(f"  {numero:>2}. {etiqueta}")
        opciones[str(numero)] = accion
        numero += 1
    print("   0. Salir")
    return opciones


def main() -> int:
    if driver_actual() is None:
        print(
            "No hay driver de PostgreSQL instalado.\n"
            "Instala uno con:  python3 -m pip install 'psycopg[binary]'\n"
            "o bien:           python3 -m pip install psycopg2-binary"
        )
        return 1

    cfg = cargar_config()
    print(f"Conectando a {cfg.base}@{cfg.host}:{cfg.puerto} (driver {driver_actual()}) ...")
    try:
        con = Conexion(cfg)
    except DriverNoDisponible as e:
        print(str(e))
        return 1
    except Exception as e:
        print(f"No se pudo conectar: {e}")
        print("Revisa el archivo .env o las variables PGHOST/PGUSER/PGPASSWORD/PGDATABASE.")
        return 1

    with con:
        while True:
            opciones = _imprimir_menu()
            sel = input("\nOpción: ").strip()
            if sel == "0":
                print("Hasta luego.")
                return 0
            accion = opciones.get(sel)
            if not accion:
                print("Opción no válida.")
                continue
            try:
                accion(con)
            except KeyboardInterrupt:
                print("\n(operación cancelada)")
            except Exception as e:  # red de seguridad
                _err(f"Error inesperado: {e}")


if __name__ == "__main__":
    sys.exit(main())
