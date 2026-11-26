#!/bin/bash
# Segundo script de init (corre DESPUÉS de 00-init.sh por orden alfabético).
#
# Crea un rol 'app' NO superusuario y lo hace dueño de los schemas de nodo.
# Esto es necesario para que la simulación de caída (tumbar_nodo) tenga efecto:
# un superusuario ignora los permisos de schema, así que la app debe conectarse
# con este rol para poder "ver" un nodo caído.
#
# Credenciales del rol app:  usuario app / contraseña app
set -e

psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" <<'SQL'
-- Rol de aplicación, sin privilegios de superusuario.
CREATE ROLE app LOGIN PASSWORD 'app';

-- Acceso al orquestador (schema public) y sus objetos.
GRANT USAGE ON SCHEMA public TO app;
GRANT ALL ON ALL TABLES    IN SCHEMA public TO app;
GRANT ALL ON ALL SEQUENCES IN SCHEMA public TO app;
GRANT ALL ON ALL FUNCTIONS IN SCHEMA public TO app;

-- Acceso al schema de vistas globales. app es dueño para poder recrear las
-- vistas con global.construir_vistas() (necesita CREATE sobre el schema).
ALTER SCHEMA global OWNER TO app;
GRANT USAGE ON SCHEMA global TO app;
GRANT ALL ON ALL TABLES IN SCHEMA global TO app;

-- Las vistas globales ya las creó el instalador (owner = usuario inicial).
-- Transferirlas a 'app' para que pueda reconstruirlas con construir_vistas().
DO $$
DECLARE v RECORD;
BEGIN
    FOR v IN SELECT viewname FROM pg_views WHERE schemaname = 'global' LOOP
        EXECUTE format('ALTER VIEW global.%I OWNER TO app', v.viewname);
    END LOOP;
END $$;

-- Hacer a 'app' dueño de cada nodo y darle acceso a sus tablas.
DO $$
DECLARE n RECORD;
BEGIN
    FOR n IN SELECT nombre_nodo FROM nodos_red() LOOP
        EXECUTE format('ALTER SCHEMA %I OWNER TO app', n.nombre_nodo);
        EXECUTE format('GRANT ALL ON ALL TABLES IN SCHEMA %I TO app', n.nombre_nodo);
    END LOOP;
END $$;

-- Que las funciones del orquestador (owner red) también pueda ejecutarlas app:
-- ya cubierto por GRANT ON ALL FUNCTIONS arriba.
SQL

echo "==> Rol 'app' creado (usuario app / contraseña app)."
