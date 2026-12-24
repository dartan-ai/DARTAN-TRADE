# DARTAN TRADE

Plataforma de análisis de mercado, señales explicables y simulación de operaciones con criptomonedas.

> Herramienta de análisis y simulación. No es asesoramiento financiero, no promete rentabilidad y esta versión **no puede enviar órdenes reales**: no pide claves API y el envío a Kraken está sin conectar.

## Qué funciona en esta versión

| Sección | Estado |
|---|---|
| Empieza aquí (guía, dudas y diccionario) y ayuda en cada pantalla | Funciona |
| Inicio, Precios, Gráfico, Análisis técnico, Señales | Funciona |
| Practicar, Mi cartera, Límites de riesgo, Avisos, Historial, Ajustes | Funciona |
| Bots automáticos (operan solos al alza y a la baja, con dinero ficticio) | Funciona. No está demostrado que gane |
| Estrategias (13), Probar con el pasado | Funciona |
| Movimientos fuertes (avisa de subidas y bajadas grandes y dice qué ha solido pasar después) | Funciona. Solo informa: operarlos perdió dinero en las 10 pruebas |
| Análisis con IA, Noticias | Funciona |
| Qué dice la gente (lee Bluesky y Hacker News, avisa de los acontecimientos que vienen y saca conclusiones cada 4 horas) | Funciona. Solo informa: en las pruebas no hizo ganar más al bot |
| Repaso semanal de la IA del bot con todo el histórico | Funciona. Solo informa: no cambia el bot por su cuenta |
| App Android para usarla desde el móvil | Funciona en la misma wifi que el PC |
| Avisos por Telegram, conectados desde Ajustes | Funciona contra un servidor de prueba. Falta comprobarlo con una cuenta real |
| Copias de seguridad diarias, verificación en dos pasos | Funciona |
| Trading real | Solo el modo de trabajo y la lista de requisitos. No puede enviar órdenes |

Los datos vienen de **Kraken**, con los datos públicos de **Binance** como respaldo. Ninguno necesita cuenta. El histórico largo del backtesting sale de Binance (BTC/USDT, por ejemplo), porque Kraken solo publica las últimas 720 velas. La capitalización y la dominancia vienen de CoinGecko.

También hay **acciones, índices, metales y divisas**, con los precios públicos de Kraken. Las acciones y los fondos son tokens que siguen el precio del original (xStocks): las más conocidas se negocian a todas horas y el resto cierra en fines de semana y festivos, muchos tienen poco volumen y pueden separarse algo del precio oficial. Las divisas son el euro, la libra y el dólar australiano frente al dólar.

**Planes de inversión.** Se reparte una cantidad ficticia entre varios activos, se compra al precio real con sus costes y se sigue cómo va. Antes de crearlo se ve cómo habría ido ese reparto en el pasado. No tienen límite de pérdida y van aparte de la cuenta de práctica y de los bots.

Las noticias se leen de los canales RSS públicos de CoinDesk, Cointelegraph, Decrypt, la Reserva Federal, el Banco Central Europeo y la SEC. Para no consultarlos, pon `DARTAN_NEWS_ENABLED=false` en `.env`. Si vas a comercializar la aplicación, revisa antes las condiciones de uso de cada medio.

Los comentarios se leen de las direcciones públicas de Bluesky y Hacker News, sin cuenta, y el índice de miedo y codicia es de alternative.me. Para no consultarlos, pon `DARTAN_SOCIAL_ENABLED=false`. X cobra por cada mensaje leído y Reddit exige un permiso, así que no se usan. Lo medido está en [docs/REDES-E-HISTORIA.md](docs/REDES-E-HISTORIA.md) y [docs/ACONTECIMIENTOS.md](docs/ACONTECIMIENTOS.md).

## Instalación con Docker (recomendada)

Necesitas [Docker Desktop](https://www.docker.com/products/docker-desktop/) y Git.

```powershell
git clone https://github.com/dartan-ai/dartan-trade.git
cd dartan-trade
copy .env.example .env      # en macOS o Linux: cp .env.example .env
```

Abre `.env`, escribe una contraseña en `POSTGRES_PASSWORD` (letras, números, `-` y `_`) y arranca:

```powershell
docker compose up -d --build
```

Entra en <http://localhost:55055> y crea la cuenta de propietario. La primera revisión de velas tarda alrededor de un minuto.

| Para | Comando |
|---|---|
| Ver los registros | `docker compose logs -f api` |
| Parar | `docker compose down` (los datos se conservan) |
| Actualizar | `git pull` y `docker compose up -d --build` |
| Copia de seguridad | `docker compose exec -T db pg_dump -U dartan -Fc -f /tmp/dartan.dump dartan` y `docker compose cp db:/tmp/dartan.dump .` |
| Restaurar | `docker compose cp dartan.dump db:/tmp/` y `docker compose exec -T db pg_restore -U dartan -d dartan --clean --if-exists /tmp/dartan.dump` |

## Windows sin Docker

Necesitas Git, Python 3.12 o posterior y Node.js 22 o posterior. Clona el repositorio y haz doble clic en `iniciar.cmd`. La primera vez instala las dependencias y compila la interfaz. Después abre <http://localhost:55055>.

- `parar.cmd` detiene la aplicación. Tras reiniciar el PC, vuelve a abrir `iniciar.cmd`.
- `actualizar.cmd` descarga la última versión y vuelve a arrancar como estaba. Si la base de datos cambia, antes guarda una copia.
- `arrancar-con-windows.cmd` hace que arranque solo al entrar en Windows. Vuelve a abrirlo para quitarlo.
- Si olvidas la contraseña, `contrasena.cmd` da un código para poner otra desde la pantalla de inicio de sesión. Con Docker: `docker compose exec api python -m app.core.reset`.
- `restaurar.cmd` vuelve a una copia de seguridad. La base de datos que tenías no se borra: queda al lado con otro nombre.
- Los datos se guardan en `backend/dartan.db`, las 14 últimas copias diarias en `backend/backups` y los registros en `.local`.
- `backend/dartan.key` cifra el token de Telegram y la verificación en dos pasos. Si la pierdes, entra con un código de recuperación y configúralos otra vez.
- El bot, los avisos y los límites de pérdida se paran si el PC se apaga o se suspende.

## Usarla en el móvil Android

El móvil muestra la aplicación que está en marcha en el PC. Los datos y los cálculos siguen en el PC, que tiene que estar encendido.

1. En el PC, haz doble clic en `movil.cmd` en lugar de `iniciar.cmd`. La primera vez Windows pide permiso: pulsa **Sí**.
2. Instala `dartan-trade.apk` en el móvil y conéctalo a la misma wifi.
3. Abre la app y pulsa **Buscar mi PC**. Entra con tu usuario y tu contraseña de siempre.

### Desde fuera de casa

[Tailscale](https://tailscale.com/download) une el PC y el móvil en una red privada cifrada, sin abrir puertos en el router.

1. En el PC, haz doble clic en `remoto.cmd`. Si falta Tailscale, lo instala: pulsa **Sí** cuando Windows lo pida e inicia sesión en la página que se abre.
2. En el móvil, instala Tailscale, inicia sesión con la misma cuenta y enciéndelo.
3. En la app, escribe la dirección que muestra `remoto.cmd` (empieza por `100.`) y pulsa **Conectar**. Sirve en casa y fuera.

Para apagarlo: `remoto.cmd -Quitar`.

**Sin administrador en el PC:** la carpeta `enlace/` contiene un programa pequeño que hace lo mismo con [tsnet](https://tailscale.com/docs/features/tsnet), la biblioteca de Tailscale, sin instalar nada en Windows. Se compila con Go y se guarda en `.local\enlace\enlace.exe`; desde entonces arranca y se para con la aplicación:

```powershell
cd enlace
go build -trimpath -o ..\.local\enlace\enlace.exe .
```

La primera vez deja en `.local\enlace\entrar.txt` un enlace para iniciar sesión, que se puede abrir desde el móvil. Después, vuelve a abrir `iniciar.cmd` para que la aplicación acepte la dirección nueva.

`iniciar.cmd` deja de aceptar conexiones de la wifi, pero no apaga el acceso con Tailscale. El APK se compila con `gradle assembleRelease` en `android/`.

## Instalación sin Docker (desarrollo)

Necesitas Python 3.12 o posterior y Node.js 22. Usa SQLite y caché en memoria. Los comandos son para PowerShell.

```powershell
# Terminal 1
cd backend
py -m venv .venv
.venv\Scripts\Activate.ps1
pip install -e ".[dev]"
alembic upgrade head
uvicorn app.main:create_app --factory --port 8000

# Terminal 2
cd frontend
npm ci
npm run dev
```

En macOS o Linux, activa el entorno con `source .venv/bin/activate`. La API queda documentada en <http://localhost:8000/api/docs>.

**Sin red o para probar la interfaz:** pon `DARTAN_DATA_PROVIDERS=simulated` en `.env`. Todos los datos son sintéticos y la aplicación lo indica en cada pantalla.

## Telegram

1. Crea un bot con [@BotFather](https://t.me/BotFather) y copia su token.
2. En Ajustes, pégalo en **Avisos en tu móvil con Telegram**. Con Docker hace falta `DARTAN_SECRET_KEY` en `.env`.
3. Abre el enlace que aparece y pulsa **Iniciar**. La aplicación reconoce tu chat por un código, no por ser el primero que escribe.

También se puede configurar con `DARTAN_TELEGRAM_BOT_TOKEN` y `DARTAN_TELEGRAM_CHAT_ID`. Lo conectado desde Ajustes tiene prioridad.

## Pruebas

```powershell
cd backend;  pytest;  ruff check .
cd frontend; npm test; npm run typecheck; npm run build
```

Para ejecutar las del backend sobre PostgreSQL y Redis, define `DARTAN_TEST_DATABASE_URL` y `DARTAN_TEST_REDIS_URL`. **Usa una base de datos vacía dedicada: las pruebas borran sus tablas.**

## Límites conocidos

- La cuenta simulada opera al contado: solo compras. Las señales bajistas son informativas.
- Los stops se vigilan cada segundo y solo con el servidor encendido. Las órdenes son de mercado; no hay órdenes límite.
- La API tiene que ejecutarse en un solo proceso, porque las tareas de vigilancia viven dentro de ella.
- Ni las señales ni las estrategias han demostrado ventaja después de costes: los resultados están en [docs/FASE-2.md](docs/FASE-2.md). La confluencia mide coincidencia de evidencias, no probabilidad de acierto.
- **AI Intelligence no predice si el precio subirá o bajará:** en los siete casos medidos ningún modelo superó a la referencia. Sí mejora la estimación de cuánto puede moverse. Las cifras están en [docs/FASE-3.md](docs/FASE-3.md).
- **Ningún bot garantiza ganancias.** Los dos de velas diarias apuestan al alza y a la baja desde el 24/12/2026. Reglas y pruebas en [docs/BOT-DOS-SENTIDOS.md](docs/BOT-DOS-SENTIDOS.md); las de la versión anterior, en [docs/BOT.md](docs/BOT.md).
- **El bot de prácticas opera para coger experiencia, no para ganar.** En las pruebas del último año dejó 200 en 116. Ajusta cuánto apuesta según sus resultados ([docs/BOT-APRENDE.md](docs/BOT-APRENDE.md)). Método en [docs/BOT-PRACTICAS.md](docs/BOT-PRACTICAS.md).
- **El bot «objetivo grande» casi siempre pierde.** Intenta pasar de 500 a 4.000 ficticios. En las pruebas desde 2024 llegó 6 veces de cada 100 y se quedó casi sin nada 85. Opera también unas 20 acciones, fondos y metales de Kraken, que en las pruebas no mejoraron el resultado ([docs/BOT-MAS-MERCADOS.md](docs/BOT-MAS-MERCADOS.md)). Método y cifras en [docs/BOT-OBJETIVO.md](docs/BOT-OBJETIVO.md).
- **El bot «rápido» pierde con cualquier apalancamiento.** Imita a quien opera divisas y oro con mucho dinero prestado. En las pruebas, la mitad de las cuentas de 500 duró 35 días con x30 y 10 horas con x500 ([docs/BOT-RAPIDO.md](docs/BOT-RAPIDO.md)).
- **La IA que elige operaciones está a prueba y no apuesta.** Apunta qué espera de cada ocasión y se compara con la forma actual. Hacen falta 1.800 predicciones, alrededor de un año, y lo más probable es que no pase ([docs/BOT-IA-A-PRUEBA.md](docs/BOT-IA-A-PRUEBA.md)).
- **El bot apalancado puede perderlo todo.** Ningún nivel pasó la prueba de prudencia; empieza en x2, el más bajo. Cifras en [docs/BOT-APALANCADO.md](docs/BOT-APALANCADO.md) y, sobre comprar en cualquier minuto, en [docs/BOT-MINUTO.md](docs/BOT-MINUTO.md).
- El sentimiento solo entiende titulares en inglés y acierta alrededor del 68 %. No interviene en las señales ni en las estrategias.
- Una estrategia activada solo opera con el servidor encendido. Si una señal llega tarde, se descarta.
- La comisión por defecto (0,80 %) es la tarifa taker del nivel más bajo de Kraken Pro en diciembre de 2026. Compruébala en [su página de tarifas](https://www.kraken.com/pro/fees).

Más detalle en [docs/ARQUITECTURA.md](docs/ARQUITECTURA.md), [docs/FASE-1.md](docs/FASE-1.md), [docs/FASE-2.md](docs/FASE-2.md), [docs/FASE-3.md](docs/FASE-3.md), [docs/BOT.md](docs/BOT.md), [docs/MOVIMIENTOS.md](docs/MOVIMIENTOS.md) y [docs/SEGURIDAD.md](docs/SEGURIDAD.md).
