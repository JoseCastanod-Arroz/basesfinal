-- =====================================================================
-- Operaciones de CONEXIÓN entre nodos — Red social musical distribuida
-- =====================================================================
-- Se llaman desde el nodo que ENVÍA (el de search_path) y escriben en OTRO
-- nodo (el destino). Como el nodo destino es un schema cuyo nombre llega en
-- una variable, hay que construir el INSERT con texto: EXECUTE format(...%I...).
-- El %I se reemplaza por el nombre del schema de forma segura.
--
--     SET search_path TO nodo_a, public;


-- 1. ENVIAR SEGUIMIENTO
-- Avisa al nodo del ídolo que alguien de este nodo lo sigue (o lo dejó).
-- Escribe dos cosas en el nodo destino:
--   a) una fila en "alias" para que el ídolo conozca al fan (version = 0:
--      llegó de otro nodo, el orquestador la confirmará luego).
--   b) una fila en "fan" con el estado del seguimiento (activo o eliminado).
CREATE OR REPLACE FUNCTION public.enviar_seguimiento(p_id_usuario UUID, p_id_alias UUID)
RETURNS void
LANGUAGE plpgsql
AS $fn$
DECLARE
    v_seg      RECORD;    -- la fila de "idolo" en este nodo (el seguimiento)
    v_fan      RECORD;    -- datos del usuario que sigue (el fan)
    v_destino  VARCHAR;   -- nodo donde vive el ídolo
BEGIN
    -- Leer el seguimiento local.
    SELECT creado_en, actualizado_en, eliminado INTO v_seg
    FROM idolo WHERE id_usuario = p_id_usuario AND id_alias = p_id_alias;
    IF NOT FOUND THEN
        RAISE EXCEPTION 'No existe ese seguimiento';
    END IF;

    -- Datos del fan y nodo del ídolo.
    SELECT nombre_usuario, id_nodo, actualizado_en, eliminado INTO v_fan
    FROM usuario WHERE id = p_id_usuario;

    SELECT nodo_origen INTO v_destino
    FROM alias WHERE id_alias = p_id_alias;

    -- a) Dar a conocer el fan en el "alias" del nodo destino (si no estaba).
    --    DO NOTHING: si ya lo conoce, no lo toca.
    EXECUTE format(
        'INSERT INTO %I.alias (id_alias, alias_usuario, nodo_origen, actualizado_en, eliminado, version)
         VALUES ($1, $2, $3, $4, $5, 0)
         ON CONFLICT (id_alias) DO NOTHING', v_destino)
    USING p_id_usuario, v_fan.nombre_usuario, v_fan.id_nodo, v_fan.actualizado_en, v_fan.eliminado;

    -- b) Guardar el seguimiento en "fan" del nodo destino.
    --    Si ya existía, solo lo pisa cuando lo que llega es MÁS RECIENTE
    --    (WHERE ... < EXCLUDED...): así reenviar algo viejo no deshace algo nuevo.
    EXECUTE format(
        'INSERT INTO %I.fan AS f (id_usuario, id_alias, creado_en, actualizado_en, eliminado)
         VALUES ($1, $2, $3, $4, $5)
         ON CONFLICT (id_usuario, id_alias) DO UPDATE
            SET actualizado_en = EXCLUDED.actualizado_en,
                eliminado      = EXCLUDED.eliminado
            WHERE f.actualizado_en < EXCLUDED.actualizado_en', v_destino)
    USING p_id_alias, p_id_usuario, v_seg.creado_en, v_seg.actualizado_en, v_seg.eliminado;

    -- Dejar constancia en la auditoría.
    PERFORM public.registrar_evento(
        'enviar_seguimiento', v_fan.id_nodo, v_destino,
        format('%s %s a un usuario de %s', v_fan.nombre_usuario,
               CASE WHEN v_seg.eliminado THEN 'dejó de seguir' ELSE 'sigue' END,
               v_destino));
END;
$fn$;


-- 2. NODOS DE FANS
-- Devuelve los nodos donde viven los fans activos de un usuario local.
-- Sirve para saber a qué nodos hay que enviarle sus canciones.
CREATE OR REPLACE FUNCTION public.nodos_de_fans(p_id_usuario UUID)
RETURNS TABLE (nodo_destino VARCHAR)
LANGUAGE plpgsql
AS $fn$
BEGIN
    RETURN QUERY
    SELECT DISTINCT a.nodo_origen
    FROM fan f
    JOIN alias a ON a.id_alias = f.id_alias
    WHERE f.id_usuario = p_id_usuario
      AND NOT f.eliminado      -- todavía lo sigue
      AND NOT a.eliminado;     -- el fan no se dio de baja
END;
$fn$;


-- 3. ENVIAR CANCIONES
-- Copia TODAS las canciones de un usuario local al feed (cancion_idolo) del
-- nodo destino. Recorre sus canciones una por una y las inserta allá.
-- Igual que antes, solo pisa una canción existente si la que llega es más
-- reciente (WHERE ci.actualizado_en < EXCLUDED.actualizado_en).
CREATE OR REPLACE FUNCTION public.enviar_canciones(p_id_usuario UUID, p_nodo_destino VARCHAR)
RETURNS void
LANGUAGE plpgsql
AS $fn$
DECLARE
    c        RECORD;
    v_origen VARCHAR;
    v_n      INTEGER := 0;
BEGIN
    SELECT id_nodo INTO v_origen FROM usuario WHERE id = p_id_usuario;

    FOR c IN SELECT * FROM cancion WHERE id_usuario = p_id_usuario LOOP
        v_n := v_n + 1;
        EXECUTE format(
            'INSERT INTO %I.cancion_idolo AS ci
                 (id_cancion, id_alias, titulo, artista, album, genero, duracion_seg,
                  creado_en, actualizado_en, recibido_en, eliminado)
             VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, now(), $10)
             ON CONFLICT (id_cancion) DO UPDATE SET
                 titulo         = EXCLUDED.titulo,
                 artista        = EXCLUDED.artista,
                 album          = EXCLUDED.album,
                 genero         = EXCLUDED.genero,
                 duracion_seg   = EXCLUDED.duracion_seg,
                 actualizado_en = EXCLUDED.actualizado_en,
                 recibido_en    = EXCLUDED.recibido_en,
                 eliminado      = EXCLUDED.eliminado
             WHERE ci.actualizado_en < EXCLUDED.actualizado_en', p_nodo_destino)
        USING c.id, c.id_usuario, c.titulo, c.artista, c.album, c.genero, c.duracion_seg,
              c.creado_en, c.actualizado_en, c.eliminado;
    END LOOP;

    PERFORM public.registrar_evento(
        'enviar_canciones', v_origen, p_nodo_destino,
        format('%s canción(es) replicadas', v_n));
END;
$fn$;


-- 4. NECESITA SINCRONIZAR
-- true si este nodo tiene filas de "alias" con version = 0, es decir, usuarios
-- que conoció por otros nodos y que el orquestador todavía no ha confirmado.
CREATE OR REPLACE FUNCTION public.necesita_sincronizar()
RETURNS boolean
LANGUAGE plpgsql
AS $fn$
BEGIN
    RETURN EXISTS (SELECT 1 FROM alias WHERE version = 0);
END;
$fn$;
