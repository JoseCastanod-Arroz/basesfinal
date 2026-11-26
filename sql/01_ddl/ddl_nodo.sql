-- DDL de un nodo de datos — Red social musical distribuida
-- Cada nodo es un schema. Esta función crea un nodo completo con el nombre que reciba:
--
--   SELECT crear_nodo('nodo_a');
--   SELECT crear_nodo('nodo_b');
--
-- Requiere PostgreSQL 13+ (gen_random_uuid).

CREATE OR REPLACE FUNCTION public.crear_nodo(p_nombre VARCHAR(50))
RETURNS void
LANGUAGE plpgsql
AS $fn$
DECLARE
    v_search_path TEXT := current_setting('search_path');
BEGIN
    EXECUTE format('CREATE SCHEMA %I', p_nombre);
    PERFORM set_config('search_path', quote_ident(p_nombre), true);

    -- Nodo en el que se encuentra esta base de datos. Una sola fila.
    CREATE TABLE nodo (
        nombre_nodo VARCHAR(50) PRIMARY KEY
    );
    CREATE UNIQUE INDEX nodo_una_fila ON nodo ((true));

    -- Usuarios que viven en este nodo.
    CREATE TABLE usuario (
        id              UUID         PRIMARY KEY DEFAULT gen_random_uuid(),
        nombre_usuario  VARCHAR(50)  NOT NULL UNIQUE,
        nombre_mostrar  VARCHAR(100),
        id_nodo         VARCHAR(50)  NOT NULL REFERENCES nodo (nombre_nodo),
        creado_en       TIMESTAMP    NOT NULL DEFAULT now(),
        actualizado_en  TIMESTAMP    NOT NULL DEFAULT now(),
        eliminado       BOOLEAN      NOT NULL DEFAULT false
    );

    -- Canciones subidas por los usuarios de este nodo (solo metadatos).
    CREATE TABLE cancion (
        id              UUID          PRIMARY KEY DEFAULT gen_random_uuid(),
        id_usuario      UUID          NOT NULL REFERENCES usuario (id),
        titulo          VARCHAR(150)  NOT NULL,
        artista         VARCHAR(100),
        album           VARCHAR(100),
        genero          VARCHAR(50),
        duracion_seg    INTEGER,
        creado_en       TIMESTAMP     NOT NULL DEFAULT now(),
        actualizado_en  TIMESTAMP     NOT NULL DEFAULT now(),
        eliminado       BOOLEAN       NOT NULL DEFAULT false
    );

    -- Copia local del directorio de usuarios (orquestador u otros nodos).
    -- version = 0: fila recibida de otro nodo, aún no confirmada por el orquestador.
    CREATE TABLE alias (
        id_alias        UUID         PRIMARY KEY,
        alias_usuario   VARCHAR(50)  NOT NULL,
        nodo_origen     VARCHAR(50)  NOT NULL,
        actualizado_en  TIMESTAMP    NOT NULL,
        eliminado       BOOLEAN      NOT NULL DEFAULT false,
        version         BIGINT       NOT NULL CHECK (version >= 0)
    );

    -- A quién sigue cada usuario local.
    CREATE TABLE idolo (
        id_usuario      UUID       NOT NULL REFERENCES usuario (id),
        id_alias        UUID       NOT NULL REFERENCES alias (id_alias),
        creado_en       TIMESTAMP  NOT NULL DEFAULT now(),
        actualizado_en  TIMESTAMP  NOT NULL DEFAULT now(),
        eliminado       BOOLEAN    NOT NULL DEFAULT false,
        PRIMARY KEY (id_usuario, id_alias)
    );

    -- Quién sigue a cada usuario local (llega desde el nodo del fan).
    CREATE TABLE fan (
        id_usuario      UUID       NOT NULL REFERENCES usuario (id),
        id_alias        UUID       NOT NULL REFERENCES alias (id_alias),
        creado_en       TIMESTAMP  NOT NULL,
        actualizado_en  TIMESTAMP  NOT NULL,
        eliminado       BOOLEAN    NOT NULL DEFAULT false,
        PRIMARY KEY (id_usuario, id_alias)
    );

    -- Copia de los metadatos de las canciones de los ídolos: el feed del usuario.
    CREATE TABLE cancion_idolo (
        id_cancion      UUID          PRIMARY KEY,
        id_alias        UUID          NOT NULL REFERENCES alias (id_alias),
        titulo          VARCHAR(150)  NOT NULL,
        artista         VARCHAR(100),
        album           VARCHAR(100),
        genero          VARCHAR(50),
        duracion_seg    INTEGER,
        creado_en       TIMESTAMP     NOT NULL,
        actualizado_en  TIMESTAMP     NOT NULL,
        recibido_en     TIMESTAMP     NOT NULL DEFAULT now(),
        eliminado       BOOLEAN       NOT NULL DEFAULT false
    );

    INSERT INTO nodo (nombre_nodo) VALUES (p_nombre);

    PERFORM set_config('search_path', v_search_path, true);
END;
$fn$;
