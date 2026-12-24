# Seguridad

## Implementado

- **Contraseñas** con Argon2id, mínimo de 12 caracteres.
- **Sesiones** opacas en cookie `HttpOnly` y `SameSite=Lax`. En la base de datos solo está su hash. Cambiar la contraseña cierra las demás.
- **Cinco intentos** de inicio de sesión cada 15 minutos por dirección y usuario, y 300 peticiones por minuto por dirección.
- **Todas las rutas privadas** exigen sesión. Una prueba recorre la API entera para comprobarlo.
- **Origen comprobado** en escrituras y en el WebSocket.
- **Entradas validadas** con Pydantic y consultas parametrizadas con SQLAlchemy.
- **Verificación en dos pasos** opcional (TOTP, RFC 6238) con ocho códigos de recuperación. Cada código vale una vez y los intentos cuentan para el mismo límite que la contraseña.
- **Contraseña olvidada:** el código para poner otra solo se crea en el equipo de la aplicación, vale una vez y caduca en una hora. Quien pueda abrir archivos en ese equipo puede crearlo. Pide también el segundo paso y cierra las demás sesiones.
- **Sesión de 12 horas**, o de 30 días si se pide en ese dispositivo.
- **Secretos cifrados** (Fernet) en la base de datos: token de Telegram y secreto del segundo paso. La clave está fuera de ella, en `DARTAN_SECRET_KEY` o `backend/dartan.key`. El token no vuelve a mostrarse ni aparece en los registros.
- **Copias diarias** de la base de datos SQLite, comprobadas al guardarlas. No llevan la clave de cifrado, pero sí el resto de los datos: guárdalas en un sitio de confianza.
- **Auditoría** de órdenes, rechazos, cierres y cambios de límites.
- **Noticias como datos no fiables:** solo canales HTTPS, tamaño limitado, XML sin entidades externas, texto sin HTML y enlaces web sin credenciales.
- **Contenedores** sin privilegios de administrador. Solo se publica el puerto de la web, y solo en `127.0.0.1`.
- **Producción** no arranca con cookies inseguras, sin código de instalación o con datos simulados.

## Acceso desde el móvil

- Está apagado salvo que se arranque con `movil.cmd`. Exige que ya exista la cuenta de propietario.
- La regla del cortafuegos abre solo el puerto 55055, en redes marcadas como privadas y para dispositivos de la misma red. Se quita con `Remove-NetFirewallRule -DisplayName "DARTAN TRADE movil"`.
- La conexión es HTTP sin cifrar: quien controle esa red podría leer la contraseña. Úsalo solo en la wifi de casa.
- La app Android solo admite HTTP con direcciones privadas, solo carga el PC elegido y abre los demás enlaces en el navegador.
- **Buscar mi PC** elige el primer equipo de la red que responde como la aplicación. Otro equipo de la misma red podría hacerse pasar por ella.

### Desde fuera de casa

- Está apagado salvo que se abra `remoto.cmd`. También exige que ya exista la cuenta de propietario.
- La web sigue escuchando solo en `127.0.0.1`. Tailscale le pasa el puerto 55055 únicamente a los dispositivos de esa red privada, con la conexión cifrada entre ellos. No abre puertos en el router ni usa Funnel, que publicaría en Internet.
- `enlace.exe` hace lo mismo sin permisos de administrador. Guarda la identidad del PC en `.local\enlace\estado`: quien copie esa carpeta puede hacerse pasar por él en la red privada.
- La sesión de Tailscale caduca, por defecto a los 180 días, y entonces hay que volver a iniciarla.
- Quien entre en la cuenta de Tailscale llega a la pantalla de inicio de sesión: protege esa cuenta y activa la verificación en dos pasos.

## Antes de abrirla a Internet

1. Pon delante un proxy con HTTPS (Caddy, Nginx o Traefik).
2. Define `DARTAN_ENVIRONMENT=production`, `DARTAN_COOKIE_SECURE=true`, `DARTAN_SETUP_TOKEN` y `DARTAN_ALLOWED_ORIGINS` con tu dominio.
3. Con PostgreSQL, programa copias con `pg_dump`. En cualquier caso, prueba a restaurar una.

## Pendiente

- Detrás del proxy de la web, la API ve una sola dirección, así que los límites por dirección son comunes a todos los clientes.
- La política de contenido permite scripts en línea, que Next.js necesita sin una configuración con nonces.
- Claves de exchange: se guardarán cifradas como el token de Telegram. Hoy no se pide ni se guarda ninguna. Ver [DINERO-REAL.md](DINERO-REAL.md).
