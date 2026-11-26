-- =====================================================================
-- Operaciones DENTRO de un nodo — Red social musical distribuida
-- =====================================================================
-- Todas trabajan sobre el nodo elegido con search_path. Antes de llamarlas:
--
--     SET search_path TO nodo_a, public;
--
-- Así, "usuario", "cancion", etc. se refieren a las tablas de ese nodo.
-- Cada función es un INSERT/UPDATE/SELECT directo, sin SQL dinámico.


-- 1. REGISTRAR un usuario. Devuelve su id.
CREATE OR REPLACE FUNCTION public.registrar_usuario(
    p_nombre_usuario  VARCHAR,
    p_nombre_mostrar  VARCHAR DEFAULT NULL
)
RETURNS UUID
LANGUAGE plpgsql
AS $fn$
DECLARE
    v_nodo VARCHAR;   -- nombre del nodo actual (hay una sola fila en "nodo")
    v_id   UUID;
BEGIN
    SELECT nombre_nodo INTO v_nodo FROM nodo;

    INSERT INTO usuario (nombre_usuario, nombre_mostrar, id_nodo)
    VALUES (p_nombre_usuario, p_nombre_mostrar, v_nodo)
    RETURNING id INTO v_id;

    RETURN v_id;
END;
$fn$;


-- 2. DAR DE BAJA un usuario: lo marca a él, sus canciones y sus seguimientos.
CREATE OR REPLACE FUNCTION public.dar_baja_usuario(p_id_usuario UUID)
RETURNS void
LANGUAGE plpgsql
AS $fn$
BEGIN
    UPDATE usuario SET eliminado = true, actualizado_en = now() WHERE id = p_id_usuario;
    UPDATE cancion SET eliminado = true, actualizado_en = now() WHERE id_usuario = p_id_usuario;
    UPDATE idolo   SET eliminado = true, actualizado_en = now() WHERE id_usuario = p_id_usuario;
END;
$fn$;


-- 3. PUBLICAR una canción. Devuelve su id.
CREATE OR REPLACE FUNCTION public.publicar_cancion(
    p_id_usuario   UUID,
    p_titulo       VARCHAR,
    p_artista      VARCHAR DEFAULT NULL,
    p_album        VARCHAR DEFAULT NULL,
    p_genero       VARCHAR DEFAULT NULL,
    p_duracion_seg INTEGER DEFAULT NULL
)
RETURNS UUID
LANGUAGE plpgsql
AS $fn$
DECLARE
    v_id UUID;
BEGIN
    INSERT INTO cancion (id_usuario, titulo, artista, album, genero, duracion_seg)
    VALUES (p_id_usuario, p_titulo, p_artista, p_album, p_genero, p_duracion_seg)
    RETURNING id INTO v_id;

    RETURN v_id;
END;
$fn$;


-- 4. EDITAR una canción: reemplaza sus datos. No toca canciones ya borradas.
CREATE OR REPLACE FUNCTION public.editar_cancion(
    p_id_cancion   UUID,
    p_titulo       VARCHAR,
    p_artista      VARCHAR DEFAULT NULL,
    p_album        VARCHAR DEFAULT NULL,
    p_genero       VARCHAR DEFAULT NULL,
    p_duracion_seg INTEGER DEFAULT NULL
)
RETURNS void
LANGUAGE plpgsql
AS $fn$
BEGIN
    UPDATE cancion
    SET titulo         = p_titulo,
        artista        = p_artista,
        album          = p_album,
        genero         = p_genero,
        duracion_seg   = p_duracion_seg,
        actualizado_en = now()
    WHERE id = p_id_cancion AND NOT eliminado;
END;
$fn$;


-- 5. BORRAR una canción (borrado lógico: la marca como eliminada).
CREATE OR REPLACE FUNCTION public.borrar_cancion(p_id_cancion UUID)
RETURNS void
LANGUAGE plpgsql
AS $fn$
BEGIN
    UPDATE cancion SET eliminado = true, actualizado_en = now()
    WHERE id = p_id_cancion;
END;
$fn$;


-- 6. SEGUIR a alguien. Si ya lo seguía y lo había dejado, lo reactiva.
--    El ídolo debe existir en la tabla "alias" de este nodo.
CREATE OR REPLACE FUNCTION public.seguir(p_id_usuario UUID, p_id_alias UUID)
RETURNS void
LANGUAGE plpgsql
AS $fn$
BEGIN
    IF p_id_usuario = p_id_alias THEN
        RAISE EXCEPTION 'Un usuario no puede seguirse a sí mismo';
    END IF;

    INSERT INTO idolo (id_usuario, id_alias)
    VALUES (p_id_usuario, p_id_alias)
    ON CONFLICT (id_usuario, id_alias)
    DO UPDATE SET eliminado = false, actualizado_en = now();
END;
$fn$;


-- 7. DEJAR DE SEGUIR (borrado lógico del seguimiento).
CREATE OR REPLACE FUNCTION public.dejar_de_seguir(p_id_usuario UUID, p_id_alias UUID)
RETURNS void
LANGUAGE plpgsql
AS $fn$
BEGIN
    UPDATE idolo SET eliminado = true, actualizado_en = now()
    WHERE id_usuario = p_id_usuario AND id_alias = p_id_alias;
END;
$fn$;


-- 8. FEED de un usuario: las canciones de los ídolos que sigue,
--    de la más nueva a la más vieja.
--
--    Une tres tablas:
--      idolo         -> a quién sigue el usuario
--      alias         -> el nombre y nodo de ese ídolo
--      cancion_idolo -> las canciones de ese ídolo (copia local = su feed)
--    y descarta lo que ya no aplica (dejó de seguir, baja o canción borrada).
CREATE OR REPLACE FUNCTION public.ver_feed(p_id_usuario UUID)
RETURNS TABLE (
    id_cancion    UUID,
    idolo         VARCHAR,
    nodo_idolo    VARCHAR,
    titulo        VARCHAR,
    artista       VARCHAR,
    album         VARCHAR,
    genero        VARCHAR,
    duracion_seg  INTEGER,
    publicada_en  TIMESTAMP
)
LANGUAGE plpgsql
AS $fn$
BEGIN
    RETURN QUERY
    SELECT ci.id_cancion, a.alias_usuario, a.nodo_origen,
           ci.titulo, ci.artista, ci.album, ci.genero, ci.duracion_seg, ci.creado_en
    FROM idolo i
    JOIN alias         a  ON a.id_alias  = i.id_alias
    JOIN cancion_idolo ci ON ci.id_alias = i.id_alias
    WHERE i.id_usuario = p_id_usuario
      AND NOT i.eliminado      -- todavía lo sigue
      AND NOT a.eliminado      -- el ídolo no se dio de baja
      AND NOT ci.eliminado     -- la canción no fue borrada
    ORDER BY ci.creado_en DESC;
END;
$fn$;
