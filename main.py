#!/usr/bin/env python3
"""Punto de entrada.

Por defecto abre la interfaz gráfica (Tkinter).
Usa la consola con:  python3 main.py --cli
"""

import sys


def _run() -> int:
    if "--cli" in sys.argv:
        from app.cli import main
        return main()
    from app.gui import main
    return main()


if __name__ == "__main__":
    sys.exit(_run())
