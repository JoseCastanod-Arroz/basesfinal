-- DML del orquestador — Red social musical distribuida
-- Sincroniza el directorio central (public.usuario) con los nodos y
-- distribuye la copia del directorio a la tabla alias de cada nodo.
--
--   SET search_path TO public;

-- Nodos de la red: schemas que contienen una tabla "nodo".
--   SELECT * FROM nodos_red();
CREATE OR REPLACE FUNCTION public.nodos_red()
RETURNS TABLE (nombre_nodo VARCHAR)
LANGUAGE plpgsql
AS $fn$
BEGIN
    RETURN QUERY
    SELECT t.table_schema::VARCHAR
    FROM information_schema.tables t
    WHERE t.table_name = 'nodo'
      AND t.table_schema NOT IN ('pg_catalog', 'information_schema');
END;
$fn$;

-- Lee la tabla usuario de un nodo y guarda en el directorio central los
-- usuarios nuevos o que cambiaron (incluidas las bajas), asignándoles una
-- versión nueva de version_seq. Gana el actualizado_en más reciente.
--   SELECT orquestador_leer_nodo('nodo_a');
CREATE OR REPLACE FUNCTION public.orquestador_leer_nodo(p_nodo VARCHAR)
RETURNS void
LANGUAGE plpgsql
AS $fn$
DECLARE
    u RECORD;
BEGIN
    FOR u IN EXECUTE format(
        'SELECT id, nombre_usuario, id_nodo, actualizado_en, eliminado
         FROM %I.usuario', p_nodo)
    LOOP
        INSERT INTO public.usuario AS d
            (id, nombre_usuario, nodo, actualizado_en, eliminado, version)
        VALUES (u.id, u.nombre_usuario, u.id_nodo, u.actualizado_en, u.eliminado,
                nextval('version_seq'))
        ON CONFLICT (id) DO UPDATE
        SET nombre_usuario = EXCLUDED.nombre_usuario,
            nodo           = EXCLUDED.nodo,
            actualizado_en = EXCLUDED.actualizado_en,
            eliminado      = EXCLUDED.eliminado,
            version        = nextval('version_seq')
        WHERE d.actualizado_en < EXCLUDED.actualizado_en;
    END LOOP;
END;
$fn$;

-- Envía al alias de un nodo las filas del directorio con versión mayor que
-- MAX(version) de ese nodo, y refresca las que el nodo tiene con version = 0.
--   SELECT orquestador_enviar_alias('nodo_a');
CREATE OR REPLACE FUNCTION public.orquestador_enviar_alias(p_nodo VARCHAR)
RETURNS void
LANGUAGE plpgsql
AS $fn$
DECLARE
    v_max_version BIGINT;
    r RECORD;
BEGIN
    -- Mayor versión ya confirmada en este nodo (las version = 0 no cuentan).
    EXECUTE format('SELECT COALESCE(MAX(version), 0) FROM %I.alias', p_nodo)
    INTO v_max_version;

    -- Filas del directorio con versión mayor que la máxima confirmada del nodo.
    FOR r IN
        SELECT d.id, d.nombre_usuario, d.nodo, d.actualizado_en, d.eliminado, d.version
        FROM public.usuario d
        WHERE d.version > v_max_version
    LOOP
        EXECUTE format(
            'INSERT INTO %I.alias AS a
                 (id_alias, alias_usuario, nodo_origen, actualizado_en, eliminado, version)
             VALUES ($1, $2, $3, $4, $5, $6)
             ON CONFLICT (id_alias) DO UPDATE
             SET alias_usuario  = EXCLUDED.alias_usuario,
                 nodo_origen    = EXCLUDED.nodo_origen,
                 actualizado_en = EXCLUDED.actualizado_en,
                 eliminado      = EXCLUDED.eliminado,
                 version        = EXCLUDED.version
             WHERE a.version < EXCLUDED.version', p_nodo)
        USING r.id, r.nombre_usuario, r.nodo, r.actualizado_en, r.eliminado, r.version;
    END LOOP;

    -- Confirmar las filas que el nodo recibió de otros nodos (version = 0):
    -- se actualizan a la versión del directorio si existe allí.
    FOR r IN
        SELECT d.id, d.nombre_usuario, d.nodo, d.actualizado_en, d.eliminado, d.version
        FROM public.usuario d
    LOOP
        EXECUTE format(
            'UPDATE %I.alias
             SET alias_usuario  = $2,
                 nodo_origen    = $3,
                 actualizado_en = $4,
                 eliminado      = $5,
                 version        = $6
             WHERE id_alias = $1 AND version = 0', p_nodo)
        USING r.id, r.nombre_usuario, r.nodo, r.actualizado_en, r.eliminado, r.version;
    END LOOP;
END;
$fn$;
