-- Simulación de caída de un nodo — Red social musical distribuida
--
-- Como toda la red vive en una sola base (cada nodo es un schema), un nodo
-- "caído" se simula dejando su schema inaccesible: se revoca el permiso de
-- USAGE, de modo que cualquier lectura o escritura sobre ese schema falla,
-- igual que si el servidor estuviera apagado. Los demás nodos siguen
-- funcionando con normalidad.
--
--   SELECT tumbar_nodo('nodo_b');     -- simula la caída
--   ... (operaciones en otros nodos siguen funcionando;
--        los envíos hacia nodo_b fallan y hay que reintentarlos luego)
--   SELECT levantar_nodo('nodo_b');   -- el nodo vuelve
--
-- Nota: lo ejecuta el dueño del schema (o un superusuario). El propio dueño
-- conserva acceso implícito, así que para que la caída afecte "a todos" se
-- revoca también a PUBLIC y al rol actual.

CREATE OR REPLACE FUNCTION public.tumbar_nodo(p_nodo VARCHAR)
RETURNS void
LANGUAGE plpgsql
AS $fn$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM information_schema.schemata WHERE schema_name = p_nodo
    ) THEN
        RAISE EXCEPTION 'El nodo % no existe', p_nodo;
    END IF;

    -- Quitar el acceso al schema: nadie puede resolver sus tablas.
    EXECUTE format('REVOKE USAGE ON SCHEMA %I FROM PUBLIC', p_nodo);
    EXECUTE format('REVOKE ALL   ON SCHEMA %I FROM PUBLIC', p_nodo);
    EXECUTE format('REVOKE USAGE ON SCHEMA %I FROM %I', p_nodo, current_user);
    EXECUTE format('REVOKE ALL   ON SCHEMA %I FROM %I', p_nodo, current_user);

    PERFORM public.registrar_evento('tumbar_nodo', p_nodo, NULL, 'nodo marcado como caído', true);
    RAISE NOTICE 'Nodo % CAÍDO: su schema quedó inaccesible.', p_nodo;
END;
$fn$;

CREATE OR REPLACE FUNCTION public.levantar_nodo(p_nodo VARCHAR)
RETURNS void
LANGUAGE plpgsql
AS $fn$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM information_schema.schemata WHERE schema_name = p_nodo
    ) THEN
        RAISE EXCEPTION 'El nodo % no existe', p_nodo;
    END IF;

    -- Restaurar el acceso.
    EXECUTE format('GRANT USAGE ON SCHEMA %I TO %I', p_nodo, current_user);
    EXECUTE format('GRANT ALL   ON SCHEMA %I TO %I', p_nodo, current_user);
    EXECUTE format('GRANT USAGE ON SCHEMA %I TO PUBLIC', p_nodo);

    PERFORM public.registrar_evento('levantar_nodo', p_nodo, NULL, 'nodo recuperado', true);
    RAISE NOTICE 'Nodo % LEVANTADO: su schema vuelve a estar disponible.', p_nodo;
END;
$fn$;

-- Estado de cada nodo: 'activo' o 'caido', según el permiso de USAGE.
--   SELECT * FROM estado_nodos();
CREATE OR REPLACE FUNCTION public.estado_nodos()
RETURNS TABLE (nodo VARCHAR, estado TEXT)
LANGUAGE plpgsql
AS $fn$
BEGIN
    RETURN QUERY
    SELECT n.nombre_nodo,
           CASE WHEN has_schema_privilege(current_user, n.nombre_nodo, 'USAGE')
                THEN 'activo' ELSE 'caido' END
    FROM nodos_red() AS n(nombre_nodo);
END;
$fn$;
