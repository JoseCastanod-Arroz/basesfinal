-- Prueba de Partición (Split-Brain) — Red social musical distribuida
-- =====================================================================
-- Objetivo: demostrar el comportamiento del sistema ante CAP.
--
-- Escenario: la red se parte en dos lados que no pueden hablarse. Cada lado
-- sigue aceptando escrituras locales (se elige DISPONIBILIDAD sobre
-- consistencia inmediata, modelo AP). Mientras dura la partición hay
-- divergencia (cada lado ve una verdad distinta). Al sanar la partición y
-- reenviar, el sistema CONVERGE gracias a las reglas de resolución sin
-- coordinación: gana el 'actualizado_en' más reciente (y 'version' mayor en
-- alias). Esto es consistencia eventual.
--
-- Ejecutar con un rol NO superusuario (ver README) para que tumbar_nodo surta
-- efecto:  psql -U app -d red_musical -f 07_pruebas/split_brain.sql
--
-- Nota: este script asume una base recién instalada con nodo_a, nodo_b, nodo_c.

\echo ''
\echo '===== PRUEBA SPLIT-BRAIN ====='
\set ON_ERROR_STOP on

-- 0. Datos base: ana (nodo_b) y jose (nodo_a). jose sigue a ana.
SELECT registrar_usuario('nodo_a','jose','Jose') AS jid \gset
SELECT registrar_usuario('nodo_b','ana','Ana')   AS aid \gset

SELECT orquestador_leer_nodo('nodo_a');
SELECT orquestador_leer_nodo('nodo_b');
SELECT orquestador_enviar_alias('nodo_a');
SELECT orquestador_enviar_alias('nodo_b');

SET search_path TO nodo_a, public;
SELECT seguir(:'jid', :'aid');
SELECT enviar_seguimiento(:'jid', :'aid');
SET search_path TO public;

-- ana publica una canción y se replica a jose con normalidad.
SET search_path TO nodo_b, public;
SELECT publicar_cancion(:'aid','Tema Original','Ana') AS cid \gset
SELECT enviar_canciones(:'aid','nodo_a');
SET search_path TO public;

\echo ''
\echo '--- Estado inicial: feed de jose ve "Tema Original" ---'
SET search_path TO nodo_a, public;
SELECT titulo FROM ver_feed(:'jid');
SET search_path TO public;

-- 1. PARTICIÓN: nodo_a queda aislado (cae). nodo_b no puede alcanzarlo.
\echo ''
\echo '--- PARTICIÓN: nodo_a aislado ---'
SELECT tumbar_nodo('nodo_a');

-- 2. Cada lado escribe durante la partición:
--    Lado nodo_b: ana edita su canción (nueva versión).
\echo '--- Durante la partición, ana EDITA su canción en nodo_b ---'
SET search_path TO nodo_b, public;
SELECT editar_cancion(:'cid','Tema Editado','Ana','Nuevo Album','Rock',240);
-- El intento de replicar a nodo_a FALLA (está caído). La edición local queda firme.
\echo '--- Intento de replicar a nodo_a (debe fallar; se captura abajo) ---'
SET search_path TO public;

-- 3. SANAR la partición y reconciliar.
\echo ''
\echo '--- SANANDO la partición: nodo_a vuelve ---'
SELECT levantar_nodo('nodo_a');

\echo '--- Reenvío: nodo_b replica a nodo_a lo que cambió ---'
SET search_path TO nodo_b, public;
SELECT enviar_canciones(:'aid','nodo_a');
SET search_path TO public;

\echo ''
\echo '--- CONVERGENCIA: feed de jose ahora ve "Tema Editado" ---'
SET search_path TO nodo_a, public;
SELECT titulo, album, genero FROM ver_feed(:'jid');
SET search_path TO public;

\echo ''
\echo '--- Auditoría del flujo durante la prueba ---'
SELECT momento, operacion, flujo, detalle, estado FROM panel_auditoria(12);

\echo ''
\echo '===== FIN PRUEBA SPLIT-BRAIN ====='
