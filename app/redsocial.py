"""Capa 'red social': acciones de alto nivel orientadas al usuario.

Oculta los detalles de la base distribuida (nodos, alias, sincronización).
La GUI solo habla con esta clase; por debajo usa app.servicios, que a su vez
llama a las funciones SQL del proyecto.

Idea clave: cada usuario vive en un nodo. Aquí resolvemos ese nodo
automáticamente consultando el directorio del orquestador, para que quien use
la app nunca tenga que pensar en nodos ni pegar UUIDs.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

from . import registro as log
from . import servicios as svc
from .db import Conexion


@dataclass(frozen=True)
class Usuario:
    id: str
    nombre: str
    nodo: str


class RedSocial:
    """Fachada de la red social sobre la base distribuida."""

    def __init__(self, con: Conexion):
        self.con = con

    # -- infraestructura mínima -------------------------------------------
    def hay_nodos(self) -> bool:
        return bool(svc.nodos_red(self.con))

    def preparar_demo(self) -> None:
        """Crea nodos de ejemplo si la base está vacía. Idempotente."""
        existentes = set(svc.nodos_red(self.con))
        for n in ("nodo_a", "nodo_b", "nodo_c"):
            if n not in existentes:
                svc.crear_nodo(self.con, n)

    def _sincronizar(self) -> None:
        """Propaga el directorio a todos los nodos. Se llama tras cada cambio
        que deba verse en otros nodos (registro, seguir)."""
        nodos = svc.sincronizar_todo(self.con)
        log.info(f"Orquestador sincronizó el directorio con: {', '.join(nodos)}")

    # -- directorio de personas -------------------------------------------
    def personas(self, excluir_id: Optional[str] = None) -> list[Usuario]:
        """Todas las personas activas de la red (de todos los nodos)."""
        out = []
        for fila in svc.directorio(self.con):
            if fila["eliminado"]:
                continue
            if excluir_id and fila["id"] == excluir_id:
                continue
            out.append(Usuario(id=fila["id"], nombre=fila["nombre_usuario"], nodo=fila["nodo"]))
        out.sort(key=lambda u: u.nombre.lower())
        return out

    def buscar_usuario(self, nombre: str) -> Optional[Usuario]:
        for u in self.personas():
            if u.nombre.lower() == nombre.strip().lower():
                return u
        return None

    # -- sesión -----------------------------------------------------------
    def registrarse(self, nombre: str, nodo: Optional[str] = None) -> Usuario:
        """Crea un usuario y lo deja listo para iniciar sesión.

        Si no se indica nodo, se reparte en el nodo con menos usuarios para
        que la red quede equilibrada sin que el usuario lo note.
        """
        nombre = nombre.strip()
        if not nombre:
            raise ValueError("Escribe un nombre de usuario.")
        if self.buscar_usuario(nombre):
            raise ValueError(f"El nombre '{nombre}' ya está en uso.")
        nodo = nodo or self._nodo_menos_poblado()
        svc.registrar_usuario(self.con, nodo, nombre, nombre)
        log.ok(f"Usuario '{nombre}' creado en {nodo}")
        self._sincronizar()  # para que aparezca en el directorio de todos
        u = self.buscar_usuario(nombre)
        if not u:
            raise RuntimeError("No se pudo crear el usuario.")
        return u

    def iniciar_sesion(self, nombre: str) -> Usuario:
        u = self.buscar_usuario(nombre)
        if not u:
            raise ValueError(f"No existe el usuario '{nombre}'.")
        return u

    def _nodo_menos_poblado(self) -> str:
        nodos = svc.nodos_red(self.con)
        if not nodos:
            raise RuntimeError("No hay nodos en la red todavía.")
        conteo = {n: 0 for n in nodos}
        for fila in svc.directorio(self.con):
            if fila["nodo"] in conteo:
                conteo[fila["nodo"]] += 1
        return min(conteo, key=conteo.get)

    # -- canciones --------------------------------------------------------
    def publicar(
        self,
        yo: Usuario,
        titulo: str,
        artista: Optional[str] = None,
        album: Optional[str] = None,
        genero: Optional[str] = None,
        duracion_seg: Optional[int] = None,
    ) -> None:
        if not titulo.strip():
            raise ValueError("La canción necesita un título.")
        svc.publicar_cancion(
            self.con, yo.nodo, yo.id, titulo.strip(), artista, album, genero, duracion_seg
        )
        log.ok(f"{yo.nombre} publicó '{titulo.strip()}' en {yo.nodo}")
        # Entregar a los seguidores automáticamente.
        destinos = svc.enviar_canciones_a_fans(self.con, yo.nodo, yo.id)
        for d in destinos:
            log.flujo(yo.nodo, d, f"canciones de {yo.nombre} replicadas al feed")
        if not destinos:
            log.info(f"{yo.nombre} aún no tiene seguidores en otros nodos")

    def mis_canciones(self, yo: Usuario) -> list[dict]:
        return [
            c for c in svc.canciones_de_usuario(self.con, yo.nodo, yo.id) if not c["eliminado"]
        ]

    def borrar_cancion(self, yo: Usuario, id_cancion: str) -> None:
        svc.borrar_cancion(self.con, yo.nodo, id_cancion)
        log.warn(f"{yo.nombre} borró una canción en {yo.nodo}")
        destinos = svc.enviar_canciones_a_fans(self.con, yo.nodo, yo.id)
        for d in destinos:
            log.flujo(yo.nodo, d, "borrado propagado al feed")

    # -- seguir / feed ----------------------------------------------------
    def seguir(self, yo: Usuario, otro: Usuario) -> None:
        if otro.id == yo.id:
            raise ValueError("No puedes seguirte a ti mismo.")
        # El ídolo debe existir en el alias local del nodo del fan.
        self._sincronizar()
        svc.seguir(self.con, yo.nodo, yo.id, otro.id)
        svc.enviar_seguimiento(self.con, yo.nodo, yo.id, otro.id)
        log.flujo(yo.nodo, otro.nodo, f"{yo.nombre} ahora sigue a {otro.nombre}")
        # Que el ídolo entregue de inmediato su música al nuevo seguidor.
        destinos = svc.enviar_canciones_a_fans(self.con, otro.nodo, otro.id)
        for d in destinos:
            log.flujo(otro.nodo, d, f"música de {otro.nombre} entregada al nuevo seguidor")

    def dejar_de_seguir(self, yo: Usuario, otro: Usuario) -> None:
        svc.dejar_de_seguir(self.con, yo.nodo, yo.id, otro.id)
        svc.enviar_seguimiento(self.con, yo.nodo, yo.id, otro.id)
        log.flujo(yo.nodo, otro.nodo, f"{yo.nombre} dejó de seguir a {otro.nombre}")

    def a_quien_sigo(self, yo: Usuario) -> set[str]:
        """ids de las personas que yo sigo (seguimientos activos)."""
        filas = self.con.todos(
            "SELECT i.id_alias FROM idolo i WHERE i.id_usuario = %s AND NOT i.eliminado;",
            (yo.id,),
            nodo=yo.nodo,
        )
        return {f["id_alias"] for f in filas}

    def feed(self, yo: Usuario) -> list[dict]:
        return svc.ver_feed(self.con, yo.nodo, yo.id)

    # -- cuenta -----------------------------------------------------------
    def eliminar_cuenta(self, yo: Usuario) -> None:
        svc.dar_baja_usuario(self.con, yo.nodo, yo.id)
        svc.enviar_canciones_a_fans(self.con, yo.nodo, yo.id)
        self._sincronizar()

    # -- monitoreo / tolerancia a fallos ----------------------------------
    def estado_nodos(self) -> list[dict]:
        return svc.estado_nodos(self.con)

    def tumbar_nodo(self, nodo: str) -> None:
        svc.tumbar_nodo(self.con, nodo)
        log.error(f"NODO CAÍDO (simulado): {nodo} quedó inaccesible")

    def levantar_nodo(self, nodo: str) -> None:
        svc.levantar_nodo(self.con, nodo)
        log.ok(f"NODO RECUPERADO: {nodo} vuelve a estar disponible")

    def panel_auditoria(self, limite: int = 30) -> list[dict]:
        return svc.panel_auditoria(self.con, limite)

    def panel_replicas(self) -> list[dict]:
        return svc.panel_replicas(self.con)

    def volcar_monitoreo_a_terminal(self, limite_auditoria: int = 20) -> None:
        """Imprime en la terminal el panel completo: estado, réplicas y log."""
        log.estado_nodos(self.estado_nodos())
        log.tabla_replicas(self.panel_replicas())
        log.tabla_auditoria(self.panel_auditoria(limite_auditoria))
