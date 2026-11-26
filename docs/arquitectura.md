# Justificación de arquitectura — Red social musical distribuida

Sistema de base de datos distribuida que simula una red social musical
repartida en varios **nodos** con un **orquestador** central. Toda la red
vive en una base PostgreSQL: cada nodo es un schema (`nodo_a`, `nodo_b`, …)
con las mismas 7 tablas, y el orquestador es el schema `public`.

Este documento justifica las decisiones frente a los requisitos de bases de
datos distribuidas.

---

## 1. ACID

Cada operación del sistema es una función PL/pgSQL que se ejecuta **dentro de
una sola transacción**, por lo que hereda las garantías ACID de PostgreSQL.

| Propiedad | Cómo se cumple |
|---|---|
| **Atomicidad** | Una función se ejecuta completa o no deja rastro. Ej.: `dar_baja_usuario` marca al usuario, sus canciones y sus seguimientos; si algo falla a la mitad, el `ROLLBACK` deshace todo y nunca queda un usuario dado de baja con canciones activas. |
| **Consistencia** | Las restricciones (PK, FK dentro del nodo, `CHECK version >= 0`, `UNIQUE(nombre_usuario)`) se validan en cada transacción. El borrado lógico (`eliminado`) mantiene la integridad referencial al propagar bajas. |
| **Aislamiento** | PostgreSQL usa MVCC; el nivel por defecto *Read Committed* basta. El control de sobre-escritura entre nodos se hace con upserts condicionales (`WHERE ... < EXCLUDED....`), no con bloqueos largos. |
| **Durabilidad** | Confirmado el `COMMIT`, el WAL de PostgreSQL garantiza persistencia ante caídas. |

**Clave del diseño distribuido:** lo local y el envío a otro nodo van en
**transacciones separadas**. La operación local se confirma aunque el nodo
destino falle; el envío se reintenta después. Así una transacción nunca
abarca dos nodos (no hay commit distribuido, no hay bloqueo entre nodos).

---

## 2. Tipos de transparencia aplicados

| Transparencia | Aplicación en el sistema |
|---|---|
| **De ubicación** | El usuario de la app nunca indica en qué nodo está un dato. La capa `app/redsocial.py` resuelve el nodo consultando el directorio. |
| **De fragmentación** | El feed (`ver_feed`) junta canciones de ídolos que viven en otros nodos; quien consulta no sabe que los datos vinieron fragmentados de varios nodos. |
| **De replicación** | El directorio de usuarios está replicado en la tabla `alias` de cada nodo. Las funciones lo leen localmente sin saber que es una copia. |
| **De concurrencia** | MVCC de PostgreSQL: varias operaciones simultáneas no se ven datos a medias. |
| **De fallos** | Un nodo caído no detiene a los demás; la app sigue operando con los nodos vivos (ver §5). |
| **De nombres** | Cada entidad se identifica por UUID global único, independiente del nodo. |

Transparencia **no** ofrecida a propósito: la *de red/acceso* es parcial,
porque el modelo expone que cada nodo decide a qué otro nodo enviar (es una
simulación didáctica de nodos independientes).

---

## 3. Fragmentación

**Fragmentación horizontal por nodo (sharding):** las filas se reparten entre
nodos según dónde "vive" cada usuario.

- La tabla `usuario` está fragmentada: cada nodo guarda solo sus usuarios
  locales. No hay solapamiento (fragmentos disjuntos).
- `cancion` sigue a su autor: las canciones de un usuario viven en su nodo.
- `idolo` (a quién sigo) vive en el nodo del fan; `fan` (quién me sigue) vive
  en el nodo del ídolo. Es la misma relación "seguir", fragmentada por los dos
  extremos para que cada nodo tenga lo que necesita localmente.

**Regla de reconstrucción:** el directorio global (`public.usuario` +
las copias `alias`) permite localizar en qué nodo está cada usuario, que es lo
que hace posible recomponer vistas como el feed.

**Criterio de asignación:** al registrarse, el usuario se coloca en el nodo
con menos usuarios (`_nodo_menos_poblado`), para equilibrar la carga.

---

## 4. Replicación y consistencia

### Qué se replica

El **catálogo global de usuarios** (equivalente al "catálogo de lectura
rápida") se replica en todos los nodos mediante la tabla `alias`. Así cada
nodo resuelve localmente "¿quién es este usuario y en qué nodo está?" sin
preguntar al orquestador en cada lectura.

Además, los **metadatos de canciones de los ídolos** se replican hacia el nodo
de cada fan (tabla `cancion_idolo`), que es lo que alimenta el feed: lectura
local y rápida, sin cruzar nodos en tiempo de consulta.

### Modelo de consistencia: eventual, con resolución sin coordinación

No hay commit distribuido. La propagación es **asíncrona** y converge con
reglas deterministas de "última escritura gana":

- En `alias`: gana la fila con **`version` mayor** (la versión la asigna el
  orquestador desde una secuencia global, orden total).
- En `cancion_idolo` y `fan`: gana la fila con **`actualizado_en` más
  reciente** (los upserts usan `WHERE destino.actualizado_en < EXCLUDED...`).

Esto hace que **reenviar sea idempotente**: llegar dos veces o fuera de orden
da el mismo resultado. Las modificaciones usan `clock_timestamp()` (hora real)
y no `now()`, para que varias escrituras dentro de una misma transacción
mantengan el orden correcto en el destino.

### Sincronización del "catálogo" (orquestador)

1. `orquestador_leer_nodo(nodo)` lee los usuarios de un nodo y los guarda en el
   directorio central con una versión nueva.
2. `orquestador_enviar_alias(nodo)` reparte a cada nodo las filas con versión
   mayor que la que ya tiene, y confirma las que llegaron de otros nodos con
   `version = 0`.

`necesita_sincronizar()` indica si un nodo tiene filas `version = 0` (recibidas
de otro nodo, aún sin confirmar por el orquestador).

### Evitar el equivalente a "sobreventa"

El requisito de e-commerce (no vender dos veces el mismo stock) se traduce aquí
en **unicidad de nombre de usuario**: `UNIQUE(nombre_usuario)` dentro del nodo
impide duplicados locales, y el orquestador usa `UNIQUE(nombre_usuario, nodo)`.
El control lo da la restricción + la transacción atómica del registro, no un
bloqueo distribuido.

---

## 5. Tolerancia a fallos

### Caída de un nodo regional

Simulada con `tumbar_nodo(nodo)` (revoca el acceso al schema) y revertida con
`levantar_nodo(nodo)`. Demostrado (ver `sql/07_pruebas/split_brain.sql`):

- Los demás nodos **siguen operando** con normalidad.
- Una operación local (publicar, editar) se **confirma** aunque el nodo destino
  de un envío esté caído.
- El envío hacia el nodo caído **falla**, pero el dato ya quedó local; el envío
  se **reintenta** al recuperarse y el sistema converge.

### Caída del nodo central (orquestador)

Como cada nodo tiene su **copia del directorio** en `alias`, con el orquestador
caído los nodos siguen funcionando en la práctica en **modo degradado**:
pueden publicar, seguir a usuarios que ya conocen y replicar canciones entre sí.
Lo único que no ocurre es la **propagación de usuarios nuevos** al resto de la
red, que se reanuda en la siguiente sincronización. En términos del requisito:
el sistema sigue dando **lectura y operación sobre lo ya conocido**, y aplaza
solo la incorporación de novedades globales.

---

## 6. Teorema CAP

Ante una **partición de red (P)**, un sistema distribuido debe sacrificar
**consistencia (C)** o **disponibilidad (A)**. Este sistema elige **AP**:

- **Disponibilidad:** durante la partición cada lado sigue aceptando
  escrituras locales (ana puede editar su canción aunque nodo_a esté aislado).
- **Consistencia eventual:** mientras dura la partición hay divergencia (cada
  lado ve una verdad distinta); al sanar y reenviar, las reglas de "última
  escritura gana" (`version` / `actualizado_en`) hacen converger a todos al
  mismo estado, sin intervención manual ni coordinación global.

Se renuncia a la **consistencia fuerte/inmediata**: justo después de una
escritura, otros nodos pueden no verla todavía. Es la decisión adecuada para
una red social, donde la disponibilidad y la rapidez de lectura importan más
que ver cada cambio al instante.

La prueba de **split-brain** (`sql/07_pruebas/split_brain.sql`) materializa
este análisis: partición → escritura divergente → sanado → convergencia.

---

## 7. Monitoreo y auditoría

La tabla `public.auditoria` registra el flujo de datos entre nodos. Las
funciones de conexión (`enviar_seguimiento`, `enviar_canciones`) y de fallo
(`tumbar_nodo`, `levantar_nodo`) escriben un evento cada vez que actúan.

- `panel_auditoria(n)`: últimas *n* operaciones, con el flujo `origen -> destino`,
  un detalle legible y si tuvo éxito.
- `panel_replicas()`: por nodo, cuántos usuarios locales tiene, cuántos alias
  (réplicas del directorio) conoce, cuántos están sin confirmar (`version = 0`)
  y cuántas canciones replicadas hay en su feed.

En la interfaz gráfica, la pestaña **Monitoreo** muestra estos dos paneles y el
estado (activo/caído) de cada nodo.

---

## 8. Resumen de decisiones

| Decisión | Motivo |
|---|---|
| Un schema por nodo, sin FK entre schemas | Simular nodos independientes en una base |
| UUID en todas las llaves | Identidad global sin colisiones entre nodos |
| Transacciones locales separadas del envío | Un nodo caído no bloquea a los demás (AP) |
| "Última escritura gana" por `version`/`actualizado_en` | Converger sin coordinación distribuida |
| Copia del directorio en `alias` | Lectura rápida y operación con el orquestador caído |
| `version = 0` para filas recibidas de otros nodos | Detectar pendientes de sincronizar |
| Auditoría en el orquestador | Monitorear el flujo de datos y réplicas |
