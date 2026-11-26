#!/usr/bin/env bash
# =====================================================================
# Inicializa TODO el proyecto sobre un PostgreSQL local (sin Docker).
#
#   ./inicializar.sh
#
# Hace, de principio a fin:
#   1. Crea la base de datos 'red_musical' (si no existe).
#   2. Carga todo el SQL (nodos, funciones, auditoría, vistas globales).
#   3. Crea el rol 'app' (no superusuario) con sus permisos.
#   4. Escribe el archivo .env para que la app se conecte como 'app'.
#   5. Deja listo cómo arrancar la app Python.
#
# Requisitos: PostgreSQL instalado y corriendo, y poder usar 'sudo -u postgres'.
# =====================================================================
set -euo pipefail

# --- Configuración (puedes cambiarla con variables de entorno) -------
DB_NAME="${DB_NAME:-red_musical}"
APP_USER="${APP_USER:-app}"
APP_PASS="${APP_PASS:-app}"
PG_ADMIN="${PG_ADMIN:-postgres}"   # superusuario para administrar

# Carpeta del proyecto (donde está este script).
cd "$(dirname "$0")"
RAIZ="$(pwd)"

echo "==> Inicializando la red social musical distribuida"
echo "    base: $DB_NAME   rol app: $APP_USER"

# Ejecuta psql como el superusuario de PostgreSQL.
admin() { sudo -u "$PG_ADMIN" psql "$@"; }

# --- 0. Comprobaciones -----------------------------------------------
if ! command -v psql >/dev/null; then
    echo "ERROR: no se encontró 'psql'. Instala PostgreSQL primero." >&2
    exit 1
fi
if ! sudo -u "$PG_ADMIN" psql -c '\q' 2>/dev/null; then
    echo "ERROR: no pude conectar como '$PG_ADMIN'." >&2
    echo "       ¿Está PostgreSQL corriendo? (sudo systemctl start postgresql)" >&2
    exit 1
fi

# --- 1. Crear la base (si no existe) ---------------------------------
if admin -tAc "SELECT 1 FROM pg_database WHERE datname='$DB_NAME'" | grep -q 1; then
    echo "==> La base '$DB_NAME' ya existe."
    read -r -p "    ¿Borrarla y empezar de cero? Se perderán los datos [s/N]: " resp
    if [[ "${resp,,}" == "s" ]]; then
        admin -c "DROP DATABASE $DB_NAME;"
        admin -c "CREATE DATABASE $DB_NAME;"
        echo "==> Base recreada."
    else
        echo "==> Se conserva la base existente (se reintentará cargar el SQL encima)."
    fi
else
    admin -c "CREATE DATABASE $DB_NAME;"
    echo "==> Base '$DB_NAME' creada."
fi

# --- 2. Cargar todo el SQL -------------------------------------------
echo "==> Cargando el SQL ..."
( cd "$RAIZ/sql" && sudo -u "$PG_ADMIN" psql -v ON_ERROR_STOP=1 -d "$DB_NAME" -f 99_instalar.sql )

# --- 3. Crear el rol 'app' y sus permisos ----------------------------
echo "==> Creando el rol '$APP_USER' y asignando permisos ..."
admin -v ON_ERROR_STOP=1 -d "$DB_NAME" <<SQL
-- Rol de aplicación (no superusuario, para que tumbar_nodo surta efecto).
DO \$\$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname='$APP_USER') THEN
        CREATE ROLE $APP_USER LOGIN PASSWORD '$APP_PASS';
    END IF;
END \$\$;

GRANT USAGE ON SCHEMA public TO $APP_USER;
GRANT ALL ON ALL TABLES    IN SCHEMA public TO $APP_USER;
GRANT ALL ON ALL SEQUENCES IN SCHEMA public TO $APP_USER;
GRANT ALL ON ALL FUNCTIONS IN SCHEMA public TO $APP_USER;

-- Schema de vistas globales: app lo posee para poder reconstruir las vistas.
ALTER SCHEMA global OWNER TO $APP_USER;
GRANT USAGE ON SCHEMA global TO $APP_USER;
DO \$\$
DECLARE v RECORD;
BEGIN
    FOR v IN SELECT viewname FROM pg_views WHERE schemaname='global' LOOP
        EXECUTE format('ALTER VIEW global.%I OWNER TO $APP_USER', v.viewname);
    END LOOP;
END \$\$;

-- Cada nodo pertenece a app y app puede usar sus tablas.
DO \$\$
DECLARE n RECORD;
BEGIN
    FOR n IN SELECT nombre_nodo FROM nodos_red() LOOP
        EXECUTE format('ALTER SCHEMA %I OWNER TO $APP_USER', n.nombre_nodo);
        EXECUTE format('GRANT ALL ON ALL TABLES IN SCHEMA %I TO $APP_USER', n.nombre_nodo);
    END LOOP;
END \$\$;
SQL
echo "==> Rol '$APP_USER' listo."

# --- 4. Escribir el .env ---------------------------------------------
echo "==> Escribiendo .env ..."
cat > "$RAIZ/.env" <<ENV
# Generado por inicializar.sh — conexión al PostgreSQL local como rol de app.
PGHOST=/run/postgresql
PGPORT=5432
PGUSER=$APP_USER
PGPASSWORD=$APP_PASS
PGDATABASE=$DB_NAME
ENV

# --- 5. Listo --------------------------------------------------------
cat <<FIN

========================================================================
  Inicialización completa.

  Para correr la aplicación:

    python3 -m venv .venv && source .venv/bin/activate   # (una vez)
    pip install -r requirements.txt                      # (una vez)
    python3 main.py            # interfaz gráfica
    python3 main.py --cli      # versión de consola

  Para entrar a la base con psql:

    psql -h /run/postgresql -U $APP_USER -d $DB_NAME      # contraseña: $APP_PASS

  Prueba de split-brain (CAP):

    cd sql && psql -h /run/postgresql -U $APP_USER -d $DB_NAME -f 07_pruebas/split_brain.sql
========================================================================
FIN
