-- Auditoría y monitoreo — Red social musical distribuida
-- Registra el flujo de datos entre nodos (envíos, sincronización, caídas) para
-- poder mostrar un panel o unos logs claros de qué pasó y cuándo.
--
-- Vive en el schema public (junto al orquestador).

CREATE TABLE IF NOT EXISTS public.auditoria (
    id            BIGSERIAL    PRIMARY KEY,
    momento       TIMESTAMP    NOT NULL DEFAULT clock_timestamp(),
    operacion     VARCHAR(40)  NOT NULL,   -- p.ej. 'enviar_canciones', 'sincronizar', 'tumbar_nodo'
    nodo_origen   VARCHAR(50),             -- de dónde sale el dato
    nodo_destino  VARCHAR(50),             -- a dónde va (NULL si es local/orquestador)
    detalle       TEXT,                    -- descripción legible
    exito         BOOLEAN      NOT NULL DEFAULT true
);

CREATE INDEX IF NOT EXISTS auditoria_momento_idx ON public.auditoria (momento DESC);

-- Registrar un evento. Pensada para llamarse desde las funciones de conexión.
--   PERFORM registrar_evento('enviar_canciones','nodo_b','nodo_a','2 canciones', true);
CREATE OR REPLACE FUNCTION public.registrar_evento(
    p_operacion    VARCHAR,
    p_nodo_origen  VARCHAR DEFAULT NULL,
    p_nodo_destino VARCHAR DEFAULT NULL,
    p_detalle      TEXT    DEFAULT NULL,
    p_exito        BOOLEAN DEFAULT true
)
RETURNS void
LANGUAGE plpgsql
AS $fn$
BEGIN
    INSERT INTO public.auditoria (operacion, nodo_origen, nodo_destino, detalle, exito)
    VALUES (p_operacion, p_nodo_origen, p_nodo_destino, p_detalle, p_exito);
END;
$fn$;

-- Panel: últimas operaciones, legibles.
--   SELECT * FROM panel_auditoria(20);
CREATE OR REPLACE FUNCTION public.panel_auditoria(p_limite INTEGER DEFAULT 30)
RETURNS TABLE (
    momento      TIMESTAMP,
    operacion    VARCHAR,
    flujo        TEXT,
    detalle      TEXT,
    estado       TEXT
)
LANGUAGE plpgsql
AS $fn$
BEGIN
    RETURN QUERY
    SELECT a.momento,
           a.operacion,
           CASE
             WHEN a.nodo_origen IS NOT NULL AND a.nodo_destino IS NOT NULL
                  THEN a.nodo_origen || ' -> ' || a.nodo_destino
             WHEN a.nodo_origen IS NOT NULL THEN a.nodo_origen
             WHEN a.nodo_destino IS NOT NULL THEN '-> ' || a.nodo_destino
             ELSE 'orquestador'
           END,
           a.detalle,
           CASE WHEN a.exito THEN 'ok' ELSE 'FALLÓ' END
    FROM public.auditoria a
    ORDER BY a.momento DESC
    LIMIT p_limite;
END;
$fn$;

-- Panel: resumen de réplicas por nodo (cuántos usuarios conoce cada nodo en su
-- copia del directorio 'alias', y cuántos están sin confirmar version=0).
--   SELECT * FROM panel_replicas();
CREATE OR REPLACE FUNCTION public.panel_replicas()
RETURNS TABLE (
    nodo             VARCHAR,
    usuarios_locales BIGINT,
    alias_conocidos  BIGINT,
    alias_sin_conf   BIGINT,
    canciones_feed   BIGINT
)
LANGUAGE plpgsql
AS $fn$
DECLARE
    n RECORD;
    v_loc BIGINT; v_al BIGINT; v_sc BIGINT; v_cf BIGINT;
BEGIN
    FOR n IN SELECT nombre_nodo FROM nodos_red() LOOP
        EXECUTE format('SELECT count(*) FROM %I.usuario WHERE NOT eliminado', n.nombre_nodo) INTO v_loc;
        EXECUTE format('SELECT count(*) FROM %I.alias', n.nombre_nodo) INTO v_al;
        EXECUTE format('SELECT count(*) FROM %I.alias WHERE version = 0', n.nombre_nodo) INTO v_sc;
        EXECUTE format('SELECT count(*) FROM %I.cancion_idolo WHERE NOT eliminado', n.nombre_nodo) INTO v_cf;
        nodo := n.nombre_nodo; usuarios_locales := v_loc; alias_conocidos := v_al;
        alias_sin_conf := v_sc; canciones_feed := v_cf;
        RETURN NEXT;
    END LOOP;
END;
$fn$;
