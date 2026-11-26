"""Red social musical — interfaz mínima (Tkinter).

Una sola ventana con el flujo:
  1. Crear / elegir usuario.
  2. Ver la gente a la que puedes seguir y seguirla.
  3. Ver la música disponible (lo que publican los que sigues).

La conexión a la base se hace sola al abrir, leyendo .env (o el socket de
Arch con tu usuario). Toda la mecánica distribuida ocurre por debajo, en
app.redsocial.
"""

from __future__ import annotations

import getpass
import os
import tkinter as tk
from tkinter import messagebox, simpledialog, ttk
from typing import Optional

from . import registro as log
from .config import ConfigBD, cargar_config
from .db import Conexion, driver_actual
from .redsocial import RedSocial, Usuario


def _conectar_auto() -> Conexion:
    """Conecta usando .env; si no hay, prueba el socket local de Arch."""
    cfg = cargar_config()
    if not os.path.exists(".env") and os.path.exists("/run/postgresql"):
        cfg = ConfigBD(
            host="/run/postgresql",
            puerto=cfg.puerto,
            usuario=getpass.getuser(),
            password="",
            base=cfg.base,
        )
    return Conexion(cfg)


class App(tk.Tk):
    def __init__(self, red: RedSocial):
        super().__init__()
        self.red = red
        self.yo: Optional[Usuario] = None
        self._gente: dict[str, Usuario] = {}

        self.title("Red social musical")
        self.geometry("860x560")

        if not red.hay_nodos():
            red.preparar_demo()

        self._construir()
        self._refrescar_usuarios()

    # ------------------------------------------------------------------
    # Construcción de la ventana
    # ------------------------------------------------------------------
    def _construir(self):
        # --- Barra de usuario (arriba) ---
        top = ttk.LabelFrame(self, text="Tu cuenta", padding=10)
        top.pack(fill="x", padx=10, pady=(10, 6))

        ttk.Label(top, text="Entrar como:").grid(row=0, column=0, sticky="w")
        self.cb_user = ttk.Combobox(top, state="readonly", width=22)
        self.cb_user.grid(row=0, column=1, padx=6)
        ttk.Button(top, text="Entrar", command=self._entrar).grid(row=0, column=2, padx=4)

        ttk.Label(top, text="   o crear:").grid(row=0, column=3, sticky="w", padx=(16, 0))
        self.e_nuevo = ttk.Entry(top, width=22)
        self.e_nuevo.grid(row=0, column=4, padx=6)
        ttk.Button(top, text="Crear y entrar", command=self._crear).grid(row=0, column=5, padx=4)

        self.lbl_yo = ttk.Label(top, text="No has entrado todavía.", foreground="#555")
        self.lbl_yo.grid(row=1, column=0, columnspan=7, sticky="w", pady=(8, 0))

        # Monitoreo por TERMINAL (los logs de cada acción salen en la consola).
        mon = ttk.Frame(top)
        mon.grid(row=2, column=0, columnspan=7, sticky="w", pady=(8, 0))
        ttk.Label(mon, text="Monitoreo (sale por la terminal):").pack(side="left")
        ttk.Button(mon, text="Ver panel ahora", command=self._panel_terminal).pack(side="left", padx=4)
        ttk.Button(mon, text="Tumbar nodo", command=self._tumbar_nodo).pack(side="left", padx=4)
        ttk.Button(mon, text="Levantar nodo", command=self._levantar_nodo).pack(side="left", padx=4)

        # --- Dos columnas: gente | música ---
        medio = ttk.Frame(self)
        medio.pack(fill="both", expand=True, padx=10, pady=6)
        medio.columnconfigure(0, weight=1)
        medio.columnconfigure(1, weight=1)
        medio.rowconfigure(0, weight=1)

        # Columna izquierda: gente a seguir
        izq = ttk.LabelFrame(medio, text="Gente que puedes seguir", padding=8)
        izq.grid(row=0, column=0, sticky="nsew", padx=(0, 5))
        izq.rowconfigure(0, weight=1)
        izq.columnconfigure(0, weight=1)

        self.lst_gente = ttk.Treeview(izq, columns=("nombre", "estado"), show="headings")
        self.lst_gente.heading("nombre", text="Usuario")
        self.lst_gente.heading("estado", text="¿Lo sigues?")
        self.lst_gente.column("nombre", width=170)
        self.lst_gente.column("estado", width=100, anchor="center")
        self.lst_gente.grid(row=0, column=0, sticky="nsew")
        sb1 = ttk.Scrollbar(izq, orient="vertical", command=self.lst_gente.yview)
        self.lst_gente.configure(yscrollcommand=sb1.set)
        sb1.grid(row=0, column=1, sticky="ns")

        botg = ttk.Frame(izq)
        botg.grid(row=1, column=0, columnspan=2, sticky="w", pady=(6, 0))
        ttk.Button(botg, text="Seguir", command=self._seguir).pack(side="left", padx=3)
        ttk.Button(botg, text="Dejar de seguir", command=self._dejar).pack(side="left", padx=3)

        # Columna derecha: música disponible (feed)
        der = ttk.LabelFrame(medio, text="Música disponible para ti", padding=8)
        der.grid(row=0, column=1, sticky="nsew", padx=(5, 0))
        der.rowconfigure(0, weight=1)
        der.columnconfigure(0, weight=1)

        cols = ("titulo", "artista", "de")
        self.lst_musica = ttk.Treeview(der, columns=cols, show="headings")
        for c, t, w in (("titulo", "Canción", 180), ("artista", "Artista", 120), ("de", "De", 110)):
            self.lst_musica.heading(c, text=t)
            self.lst_musica.column(c, width=w)
        self.lst_musica.grid(row=0, column=0, sticky="nsew")
        sb2 = ttk.Scrollbar(der, orient="vertical", command=self.lst_musica.yview)
        self.lst_musica.configure(yscrollcommand=sb2.set)
        sb2.grid(row=0, column=1, sticky="ns")

        self.lbl_musica = ttk.Label(der, text="", foreground="#888")
        self.lbl_musica.grid(row=1, column=0, columnspan=2, sticky="w", pady=(6, 0))

        # --- Publicar una canción (opcional, abajo) ---
        pub = ttk.LabelFrame(self, text="Publicar una canción tuya", padding=8)
        pub.pack(fill="x", padx=10, pady=(6, 4))
        ttk.Label(pub, text="Título:").pack(side="left")
        self.e_titulo = ttk.Entry(pub, width=24)
        self.e_titulo.pack(side="left", padx=4)
        ttk.Label(pub, text="Artista:").pack(side="left")
        self.e_artista = ttk.Entry(pub, width=18)
        self.e_artista.pack(side="left", padx=4)
        ttk.Button(pub, text="Publicar", command=self._publicar).pack(side="left", padx=6)

        # --- Estado ---
        self.status = ttk.Label(self, text="", anchor="w")
        self.status.pack(fill="x", padx=10, pady=(0, 8))

        self.protocol("WM_DELETE_WINDOW", self._cerrar)

    # ------------------------------------------------------------------
    # Mensajes
    # ------------------------------------------------------------------
    def _ok(self, m):
        self.status.config(text="✓ " + m, foreground="#2a7")

    def _err(self, m):
        self.status.config(text="✗ " + m, foreground="#c33")
        messagebox.showerror("Error", m, parent=self)

    # ------------------------------------------------------------------
    # Cuenta
    # ------------------------------------------------------------------
    def _refrescar_usuarios(self):
        nombres = [u.nombre for u in self.red.personas()]
        self.cb_user["values"] = nombres
        if nombres and not self.cb_user.get():
            self.cb_user.current(0)

    def _entrar(self):
        nombre = self.cb_user.get()
        if not nombre:
            self._err("No hay usuarios. Crea uno a la derecha.")
            return
        try:
            self.yo = self.red.iniciar_sesion(nombre)
            self._tras_entrar()
        except Exception as e:
            self._err(str(e))

    def _crear(self):
        try:
            self.yo = self.red.registrarse(self.e_nuevo.get())
            self.e_nuevo.delete(0, "end")
            self._refrescar_usuarios()
            self.cb_user.set(self.yo.nombre)
            self._tras_entrar()
        except Exception as e:
            self._err(str(e))

    def _tras_entrar(self):
        self.lbl_yo.config(text=f"Conectado como: {self.yo.nombre}", foreground="#2a7")
        log.seccion(f"Sesión iniciada: {self.yo.nombre} (vive en {self.yo.nodo})")
        self._cargar_gente()
        self._cargar_musica()
        self._ok(f"Bienvenido, {self.yo.nombre}.")

    def _exige_sesion(self) -> bool:
        if self.yo is None:
            self._err("Primero entra con un usuario.")
            return False
        return True

    # ------------------------------------------------------------------
    # Gente
    # ------------------------------------------------------------------
    def _cargar_gente(self):
        if self.yo is None:
            return
        personas = self.red.personas(excluir_id=self.yo.id)
        sigo = self.red.a_quien_sigo(self.yo)
        self.lst_gente.delete(*self.lst_gente.get_children())
        self._gente.clear()
        for u in personas:
            estado = "Siguiendo" if u.id in sigo else "—"
            iid = self.lst_gente.insert("", "end", values=(u.nombre, estado))
            self._gente[iid] = u

    def _gente_sel(self) -> Optional[Usuario]:
        sel = self.lst_gente.selection()
        if not sel:
            self._err("Selecciona a alguien de la lista.")
            return None
        return self._gente.get(sel[0])

    def _seguir(self):
        if not self._exige_sesion():
            return
        otro = self._gente_sel()
        if not otro:
            return
        try:
            self.red.seguir(self.yo, otro)
            self._ok(f"Ahora sigues a {otro.nombre}.")
            self._cargar_gente()
            self._cargar_musica()
        except Exception as e:
            self._err(str(e))

    def _dejar(self):
        if not self._exige_sesion():
            return
        otro = self._gente_sel()
        if not otro:
            return
        try:
            self.red.dejar_de_seguir(self.yo, otro)
            self._ok(f"Dejaste de seguir a {otro.nombre}.")
            self._cargar_gente()
            self._cargar_musica()
        except Exception as e:
            self._err(str(e))

    # ------------------------------------------------------------------
    # Música (feed)
    # ------------------------------------------------------------------
    def _cargar_musica(self):
        if self.yo is None:
            return
        filas = self.red.feed(self.yo)
        self.lst_musica.delete(*self.lst_musica.get_children())
        for f in filas:
            self.lst_musica.insert(
                "", "end", values=(f["titulo"], f.get("artista") or "", f["idolo"])
            )
        self.lbl_musica.config(
            text="" if filas else "Aún no hay música. Sigue a alguien que haya publicado."
        )

    def _publicar(self):
        if not self._exige_sesion():
            return
        try:
            self.red.publicar(
                self.yo,
                self.e_titulo.get(),
                self.e_artista.get().strip() or None,
            )
            self.e_titulo.delete(0, "end")
            self.e_artista.delete(0, "end")
            self._ok("Canción publicada.")
        except Exception as e:
            self._err(str(e))

    # ------------------------------------------------------------------
    # Monitoreo / auditoría (POR TERMINAL)
    # ------------------------------------------------------------------
    def _panel_terminal(self):
        """Vuelca el panel de monitoreo completo a la consola."""
        try:
            self.red.volcar_monitoreo_a_terminal()
            self._ok("Panel de monitoreo impreso en la terminal.")
        except Exception as e:
            self._err(str(e))

    def _pedir_nodo(self, titulo: str) -> Optional[str]:
        nodos = [e["nodo"] for e in self.red.estado_nodos()]
        if not nodos:
            self._err("No hay nodos.")
            return None
        return simpledialog.askstring(
            titulo, f"Nodo ({', '.join(nodos)}):", parent=self
        )

    def _tumbar_nodo(self):
        n = self._pedir_nodo("Tumbar nodo")
        if not n:
            return
        try:
            self.red.tumbar_nodo(n.strip())
            self._ok(f"Nodo {n.strip()} tumbado (ver terminal).")
        except Exception as e:
            self._err(str(e))

    def _levantar_nodo(self):
        n = self._pedir_nodo("Levantar nodo")
        if not n:
            return
        try:
            self.red.levantar_nodo(n.strip())
            self._ok(f"Nodo {n.strip()} levantado (ver terminal).")
        except Exception as e:
            self._err(str(e))

    def _cerrar(self):
        try:
            self.red.con.cerrar()
        except Exception:
            pass
        self.destroy()


# =========================================================================
# Arranque
# =========================================================================
def main() -> int:
    if driver_actual() is None:
        _mensaje_sin_driver()
        return 1
    try:
        con = _conectar_auto()
    except Exception as e:
        _mensaje_error_conexion(e)
        return 1

    red = RedSocial(con)
    try:
        App(red).mainloop()
    except tk.TclError as e:
        print("No hay entorno gráfico disponible para abrir la ventana.")
        print("Detalle:", e)
        print("Si estás en una terminal sin escritorio, usa:  python3 main.py --cli")
        return 1
    return 0


def _mensaje_sin_driver():
    try:
        root = tk.Tk()
        root.withdraw()
        messagebox.showerror(
            "Falta el driver de PostgreSQL",
            "No hay driver instalado.\n\nEn Arch:  sudo pacman -S python-psycopg",
        )
        root.destroy()
    except tk.TclError:
        print("Falta el driver de PostgreSQL. En Arch: sudo pacman -S python-psycopg")


def _mensaje_error_conexion(e: Exception):
    txt = (
        "No se pudo conectar a la base de datos.\n\n"
        f"Detalle: {e}\n\n"
        "Revisa que PostgreSQL esté corriendo y que la base 'red_musical' "
        "exista con el SQL cargado. Ajusta las credenciales en el archivo .env."
    )
    try:
        root = tk.Tk()
        root.withdraw()
        messagebox.showerror("Sin conexión", txt, parent=None)
        root.destroy()
    except tk.TclError:
        print(txt)


if __name__ == "__main__":
    raise SystemExit(main())
