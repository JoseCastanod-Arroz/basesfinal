#!/bin/bash
# Script de inicialización que la imagen oficial de Postgres ejecuta
# automáticamente la PRIMERA vez que arranca (directorio initdb.d).
#
# Ejecuta el instalador parado en la carpeta sql/, para que los \i con rutas
# relativas (01_ddl/..., 02_dml_nodo/..., etc.) resuelvan bien.
set -e

echo "==> Instalando la red social musical distribuida ..."
cd /sql
psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" -f 99_instalar.sql
echo "==> Base de datos lista."
