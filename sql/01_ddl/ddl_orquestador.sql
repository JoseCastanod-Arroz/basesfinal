-- DDL del orquestador — Red social musical distribuida
-- Directorio central de usuarios de toda la red. Se instala en el schema public.
--
--   \i sql/01_ddl/ddl_orquestador.sql

-- Versión global incremental para el directorio.
CREATE SEQUENCE IF NOT EXISTS version_seq START 1;

CREATE TABLE IF NOT EXISTS usuario (
    id              UUID         PRIMARY KEY,
    nombre_usuario  VARCHAR(50)  NOT NULL,
    nodo            VARCHAR(50)  NOT NULL,
    actualizado_en  TIMESTAMP    NOT NULL,
    eliminado       BOOLEAN      NOT NULL DEFAULT false,
    version         BIGINT       NOT NULL CHECK (version >= 1),
    UNIQUE (nombre_usuario, nodo)
);
