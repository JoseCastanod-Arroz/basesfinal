-- =====================================================================
-- Schema "global" — vistas de SOLO LECTURA sobre toda la red
-- =====================================================================
-- Transparencia de fragmentación: consultar las tablas de todos los nodos
-- como si fueran una sola, sin saber de qué nodo viene cada fila.
--
--   SELECT * FROM global.usuarios;      -- usuarios de TODOS los nodos
--   SELECT * FROM global.canciones;     -- canciones de TODOS los nodos
--
-- Cada vista incluye una columna "nodo" por si quieres saber el origen, pero
-- no hace falta usarla: puedes ignorarla por completo.
--
-- Como los nodos se crean dinámicamente, las vistas se (re)construyen con:
--
--   SELECT global.construir_vistas();
--
-- Hay que volver a llamarla cada vez que se cree un nodo nuevo.

CREATE SCHEMA IF NOT EXISTS global;

-- Construye (o reconstruye) las vistas globales uniendo todos los nodos
-- actuales de la red. Idempotente: se puede llamar las veces que haga falta.
CREATE OR REPLACE FUNCTION global.construir_vistas()
RETURNS void
LANGUAGE plpgsql
AS $fn$
DECLARE
    n            RECORD;
    v_usuarios   TEXT := '';
    v_canciones  TEXT := '';
    v_sep        TEXT := '';
BEGIN
    -- Armar un UNION ALL con un trozo por cada nodo.
    FOR n IN SELECT nombre_nodo FROM nodos_red() ORDER BY nombre_nodo LOOP
        v_usuarios := v_usuarios || v_sep || format(
            'SELECT %L::varchar AS nodo, id, nombre_usuario, nombre_mostrar,
                    creado_en, actualizado_en, eliminado
             FROM %I.usuario', n.nombre_nodo, n.nombre_nodo);

        v_canciones := v_canciones || v_sep || format(
            'SELECT %L::varchar AS nodo, id, id_usuario, titulo, artista, album,
                    genero, duracion_seg, creado_en, actualizado_en, eliminado
             FROM %I.cancion', n.nombre_nodo, n.nombre_nodo);

        v_sep := E'\nUNION ALL\n';
    END LOOP;

    -- Si no hay nodos todavía, no hay nada que construir.
    IF v_usuarios = '' THEN
        RAISE NOTICE 'No hay nodos en la red; no se crearon vistas.';
        RETURN;
    END IF;

    EXECUTE 'CREATE OR REPLACE VIEW global.usuarios  AS ' || v_usuarios;
    EXECUTE 'CREATE OR REPLACE VIEW global.canciones AS ' || v_canciones;

    RAISE NOTICE 'Vistas globales construidas sobre los nodos actuales.';
END;
$fn$;
