# Red social musical distribuida

Aplicación en Python (CLI) sobre una base PostgreSQL que simula una red
social musical repartida en varios **nodos** (schemas) con un **orquestador**
central. Cada usuario vive en un nodo; publica canciones (metadatos) y sigue a
otros usuarios que pueden estar en otros nodos.

## Estructura

```
.
├── docker-compose.yml          # Contenedor Postgres que carga todo al arrancar
├── docker/
│   ├── init-db.sh              # Corre el instalador SQL (1.ª vez)
│   └── init-rol-app.sh         # Crea el rol 'app' y sus permisos (1.ª vez)
├── inicializar.sh              # Inicializa todo en un solo comando (sin Docker)
├── main.py                     # Punto de entrada: python3 main.py
├── requirements.txt            # Driver de PostgreSQL (psycopg)
├── .env.example                # Variables de conexión (copiar a .env)
├── app/
│   ├── config.py               # Lee .env / variables de entorno
│   ├── db.py                   # Conexión y transacciones (psycopg 3 o 2)
│   ├── servicios.py            # Una función Python por función SQL
│   ├── redsocial.py            # Capa "red social": acciones de alto nivel
│   ├── gui.py                  # Interfaz gráfica (Tkinter) — por defecto
│   └── cli.py                  # Menú interactivo por consola (--cli)
└── sql/
    ├── 01_ddl/
    │   ├── ddl_orquestador.sql # Secuencia y tabla del directorio central
    │   └── ddl_nodo.sql        # Función crear_nodo(): crea un nodo completo
    ├── 02_dml_nodo/
    │   └── dml_nodo.sql        # registrar_usuario, canciones, seguir, feed, baja
    ├── 03_dml_conexion/
    │   └── dml_conexion.sql    # enviar_seguimiento, enviar_canciones, nodos_de_fans, necesita_sincronizar
    ├── 04_dml_orquestador/
    │   └── dml_orquestador.sql # nodos_red, orquestador_leer_nodo, orquestador_enviar_alias
    ├── 05_simulacion/
    │   └── caida_nodo.sql       # tumbar_nodo, levantar_nodo, estado_nodos
    ├── 06_auditoria/
    │   └── auditoria.sql        # registrar_evento, panel_auditoria, panel_replicas
    ├── 07_pruebas/
    │   └── split_brain.sql      # prueba de partición (CAP)
    └── 99_instalar.sql         # Carga todo en orden y crea nodo_a/b/c

docs/
└── arquitectura.md             # Justificación: ACID, transparencias, CAP, etc.
```

## Arranque rápido con Docker (recomendado)

La forma más fácil: un contenedor que **carga toda la base de datos solo** al
arrancar (crea los nodos, las funciones, el rol de aplicación y las vistas
globales). No necesitas instalar PostgreSQL en tu máquina.

```bash
docker compose up -d        # levanta la base y carga todo el SQL
docker compose logs -f db   # (opcional) ver el progreso de instalación
```

La base queda en `localhost:5432`:

- base: `red_musical`
- rol de aplicación: `app` / contraseña `app`  (el que usa la app)
- rol administrador: `red` / contraseña `red`

Luego corre la app Python contra ese contenedor (el `.env.example` ya apunta
ahí con el usuario `app`):

```bash
cp .env.example .env
python3 -m venv .venv && source .venv/bin/activate   # entorno aislado
pip install -r requirements.txt
python3 main.py
```

Para parar o reiniciar:

```bash
docker compose down       # apaga (conserva los datos)
docker compose down -v    # apaga y BORRA los datos (empezar de cero)
```

Para entrar con psql al contenedor:

```bash
docker exec -it red_musical_db psql -U app -d red_musical
```

> El rol `app` NO es superusuario a propósito: así la simulación de caída de
> nodos (`tumbar_nodo`) funciona de verdad (un superusuario ignora los
> permisos de schema). El rol `red` queda disponible por si necesitas tareas
> de administración.

---

## Inicialización automática (sin Docker, un solo comando)

Si tienes PostgreSQL local corriendo, el script hace todo de una vez: crea la
base, carga el SQL, crea el rol `app` con sus permisos y genera el `.env`.

```bash
./inicializar.sh
```

Requiere poder usar `sudo -u postgres`. Al terminar, solo queda arrancar la app:

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python3 main.py
```

---

## Instalación manual (sin Docker)

### 1. Instalar la base de datos

Requiere PostgreSQL 13+ (`gen_random_uuid()`). Crea la base y ejecuta el
instalador **desde la carpeta `sql/`** (los `\i` usan rutas relativas):

```bash
createdb red_musical
cd sql
psql -d red_musical -v ON_ERROR_STOP=1 -f 99_instalar.sql
```

Esto crea el orquestador, todas las funciones y tres nodos (`nodo_a`,
`nodo_b`, `nodo_c`). Si quieres los nodos a mano, edita o salta esa parte del
instalador y usa la opción "Crear nodo" de la app.

## 2. Instalar el driver de Python

```bash
python3 -m pip install -r requirements.txt   # instala psycopg (v3)
# alternativa: python3 -m pip install psycopg2-binary
```

La app detecta automáticamente `psycopg` (v3) o `psycopg2`, el que esté
instalado.

## 3. Configurar la conexión

```bash
cp .env.example .env
# edita .env con tus credenciales
```

Variables (también se pueden pasar como variables de entorno):

| Variable     | Por defecto   |
|--------------|---------------|
| `PGHOST`     | `localhost`   |
| `PGPORT`     | `5432`        |
| `PGUSER`     | `postgres`    |
| `PGPASSWORD` | `postgres`    |
| `PGDATABASE` | `red_musical` |

## 4. Ejecutar la app

### Interfaz gráfica (por defecto)

```bash
python3 main.py
```

La app se usa como una red social normal. Tres pasos:

1. **Conectar:** pantalla con los datos de la base (precargados desde `.env`;
   en Arch sugiere el socket `/run/postgresql` y tu usuario del sistema, sin
   contraseña). Pulsa **Entrar**.
2. **Elegir quién eres:** inicia sesión seleccionando un usuario o crea una
   cuenta nueva con solo escribir un nombre. Si la base está vacía, la app
   crea los nodos de ejemplo automáticamente la primera vez.
3. **Usar la red:** pestañas sencillas:
   - **Inicio:** tu feed con lo último de quienes sigues.
   - **Publicar:** comparte una canción (solo el título es obligatorio).
   - **Descubrir:** lista de personas; seleccionas y pulsas Seguir / Dejar de seguir.
   - **Mis canciones:** tus publicaciones, con opción de borrar.

Todo lo técnico de la base distribuida (en qué nodo vive cada usuario, el
envío de seguimientos y canciones a otros nodos, y la sincronización del
directorio) ocurre **por debajo**, automáticamente, en `app/redsocial.py`.

Requiere Tkinter. En Arch, si no lo tienes:  `sudo pacman -S tk`

> Si al abrir no aparece la ventana y la terminal se queda colgada,
> probablemente no hay entorno gráfico en esa sesión (terminal sin
> escritorio). Usa entonces la versión de consola: `python3 main.py --cli`.

### Consola (alternativa)

```bash
python3 main.py --cli
```

Verás un menú con las operaciones agrupadas:

- **Nodos y usuarios:** crear nodo, registrar usuario, listar, dar de baja.
- **Canciones:** publicar, editar, borrar, listar, enviar a los fans.
- **Seguimientos y feed:** seguir / dejar de seguir (envía el seguimiento al
  nodo del ídolo), ver el feed, ver el directorio local (`alias`) de un nodo.
- **Orquestador:** sincronizar directorio ↔ nodos, ver el directorio central,
  ver qué nodos necesitan sincronizar.

## Cómo encaja con la base

Cada opción del menú llama a las funciones SQL del proyecto:

| App                         | Función SQL |
|-----------------------------|-------------|
| Registrar usuario           | `registrar_usuario(nodo, nombre, mostrar)` |
| Dar de baja                 | `dar_baja_usuario(id)` |
| Publicar / editar / borrar  | `publicar_cancion`, `editar_cancion`, `borrar_cancion` |
| Seguir / dejar de seguir    | `seguir`, `dejar_de_seguir` + `enviar_seguimiento` |
| Ver feed                    | `ver_feed(id)` |
| Enviar canciones a fans     | `nodos_de_fans` + `enviar_canciones` |
| Sincronizar                 | `nodos_red`, `orquestador_leer_nodo`, `orquestador_enviar_alias` |
| Estado de sincronización    | `necesita_sincronizar()` |

Las funciones de nodo y de conexión trabajan sobre el nodo indicado en
`search_path`; la app lo fija en cada llamada. Las del orquestador reciben el
nodo como parámetro y corren en `public`. Cada llamada es una transacción
corta (commit al terminar, rollback si falla).

## Flujo típico

1. Registrar usuarios en los nodos.
2. Sincronizar (orquestador) para que todos aparezcan en los `alias`.
3. Seguir a alguien (la app envía el seguimiento al nodo del ídolo).
4. El ídolo publica canciones y las envía a sus fans.
5. El fan ve su feed.

## Simular la caída de un nodo

Como toda la red vive en una sola base PostgreSQL (cada nodo es un schema), no
hay servidores que apagar. Un nodo "caído" se simula dejando su schema
**inaccesible**: se le revoca el permiso de uso, así cualquier lectura o
escritura sobre él falla, como si el servidor estuviera apagado. Los demás
nodos siguen funcionando.

Funciones (en el schema `public`):

| Función | Qué hace |
|---|---|
| `tumbar_nodo('nodo_b')`  | Simula la caída: el schema queda inaccesible |
| `levantar_nodo('nodo_b')`| Restaura el acceso; los datos siguen intactos |
| `estado_nodos()`         | Lista cada nodo como `activo` o `caido` |

> Para que `tumbar_nodo` tenga efecto real, conéctate con un rol **no
> superusuario** (un superusuario ignora los permisos de schema). El dueño de
> los schemas de nodo debe ser ese rol.

### Demostración (desde `psql`)

```sql
-- 1. Ver el estado
SELECT * FROM estado_nodos();

-- 2. Tumbar un nodo
SELECT tumbar_nodo('nodo_a');

-- 3. Otro nodo SIGUE funcionando aunque nodo_a esté caído
SET search_path TO nodo_b, public;
SELECT publicar_cancion('<id de un usuario de nodo_b>', 'Tema en caída');
--    (la publicación local se confirma)

-- 4. Enviar a un fan que vive en el nodo caído FALLA...
SELECT enviar_canciones('<id>', 'nodo_a');   -- ERROR: nodo_a inaccesible
--    ...pero la canción ya quedó guardada en nodo_b. El envío se reintenta luego.

-- 5. Levantar el nodo y reintentar el envío
SELECT levantar_nodo('nodo_a');
SET search_path TO nodo_b, public;
SELECT enviar_canciones('<id>', 'nodo_a');   -- ahora sí llega al feed del fan
```

Esto demuestra lo que promete el diseño: **un nodo caído no bloquea a los
demás**, la operación local se confirma aunque el destino falle, y el envío
se recupera al reintentarlo tras la recuperación.

### Caída del orquestador

El orquestador también es un schema (aquí, `public`). Como cada nodo guarda su
propia copia del directorio en la tabla `alias`, los nodos pueden seguir
operando (publicar, seguir a quien ya conocen, enviar canciones) aunque no se
pueda sincronizar. Lo único que no ocurre con el orquestador caído es que los
usuarios nuevos se propaguen al resto de la red hasta la próxima
sincronización.

## Requisitos de BD distribuida (documentación y pruebas)

El documento **`docs/arquitectura.md`** justifica cada requisito sobre este
sistema: ACID, tipos de transparencia, fragmentación (horizontal por nodo),
replicación y consistencia (catálogo de usuarios replicado en `alias`,
consistencia eventual con "última escritura gana"), tolerancia a fallos y el
análisis del **teorema CAP** (el sistema es **AP**).

### Prueba de partición / split-brain

```bash
# con un rol NO superusuario (ver sección de caída de nodo), base recién instalada
cd sql
psql -U app -d red_musical -f 07_pruebas/split_brain.sql
```

Demuestra: partición (un nodo aislado) → escritura divergente en cada lado →
sanado de la partición → convergencia automática al reenviar. Al final imprime
el log de auditoría del flujo.

### Monitoreo / auditoría

Por SQL:

```sql
SELECT * FROM panel_auditoria(30);   -- flujo de datos: origen -> destino, detalle, estado
SELECT * FROM panel_replicas();      -- réplicas por nodo (directorio y feed)
SELECT * FROM estado_nodos();        -- activo / caído
```

En la interfaz gráfica: botón **🩺 Monitoreo** (arriba a la derecha). Abre un
panel con el estado de los nodos, botones para **tumbar / levantar** nodos, la
tabla de réplicas por nodo y el log de auditoría del flujo entre nodos.
