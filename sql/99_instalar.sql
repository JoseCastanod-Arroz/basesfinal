-- Instalador completo — Red social musical distribuida
-- Ejecutar desde psql, parado en la carpeta sql/:
--
--   \i 99_instalar.sql
--
-- Crea el orquestador, todas las funciones y tres nodos de ejemplo.

\echo '==> DDL orquestador'
\i 01_ddl/ddl_orquestador.sql

SET search_path TO public;

\echo '==> DDL nodo (función crear_nodo)'
\i 01_ddl/ddl_nodo.sql

\echo '==> Auditoría y monitoreo'
\i 06_auditoria/auditoria.sql

\echo '==> DML nodo'
\i 02_dml_nodo/dml_nodo.sql

\echo '==> DML conexión'
\i 03_dml_conexion/dml_conexion.sql

\echo '==> DML orquestador'
\i 04_dml_orquestador/dml_orquestador.sql

\echo '==> Simulación de caída de nodos'
\i 05_simulacion/caida_nodo.sql

\echo '==> Vistas globales (transparencia de fragmentación)'
\i 08_global/vistas_globales.sql

\echo '==> Creando nodos nodo_a, nodo_b, nodo_c'
SELECT crear_nodo('nodo_a');
SELECT crear_nodo('nodo_b');
SELECT crear_nodo('nodo_c');

\echo '==> Construyendo vistas globales sobre los nodos creados'
SELECT global.construir_vistas();

\echo '==> Instalación completa'
