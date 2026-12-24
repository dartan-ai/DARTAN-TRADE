# Dinero real

**Estado: apagado y sin conectar.** La aplicación no carga este código, no pide claves y no puede enviar órdenes. `KrakenPrivate` rechaza cualquier dirección de kraken.com, y las pruebas lo comprueban.

## Qué está hecho

En `backend/app/exchange`, probado contra un servidor que imita a Kraken:

- **La clave se revisa antes de cada orden.** Si permite retirar fondos o cambiar direcciones de retirada, no se usa. Tampoco si le falta algún permiso necesario.
- **Límites.** Cada orden pasa por el motor de riesgo de la práctica y por un importe máximo autorizado.
- **Límite de pérdida en Kraken.** Va dentro de la misma orden, así que sigue vigente con el PC apagado.
- **Ninguna orden repetida.** Cada una se anota antes de enviarla, con un identificador propio. Si se pierde la respuesta, se pregunta a Kraken y no se vuelve a enviar. Mientras haya una duda, no se envía otra.
- **Órdenes con caducidad.** Kraken descarta la que le llegue más de 5 segundos tarde.

## Qué falta

1. Que la persona decida hacerlo. Hoy nada demuestra que el bot o las estrategias ganen dinero.
2. Guardar el registro de órdenes en la base de datos y las claves cifradas.
3. Vender, cancelar y comparar a diario lo anotado con los saldos de Kraken.
4. Pantalla para autorizarlo, con verificación en dos pasos, importe máximo y botón de parada.
5. Probar con el parámetro `validate` de Kraken, que revisa una orden sin ejecutarla.
6. Revisión legal y de seguridad.

El primer paso para activarlo es quitar el rechazo a kraken.com en `exchange/kraken.py`, a propósito y con esa prueba delante.
