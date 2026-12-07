# Auditoría y corrección de un dashboard financiero

## Diagnóstico inicial — TODO 0

Resultado inicial de pytest: `8 failed, 4 passed, 3 skipped, 1 warning in 0.20s`

| Síntoma | Hipótesis inicial y evidencia de código |
|---|---|
| Saldos incorrectos y días ausentes | `build_financial_series` usa el saldo base, incluye inactivos y recorre solo fechas con movimientos. Casos visibles de serie, período parcial, Caja y Ahorro. |
| Acceso entre empresas y a cuentas inactivas | `get_account_for_session` solo comprueba existencia. Casos visibles de cuenta ajena e inactiva. |
| Doble registro | `Store.create_transaction` inserta sin consultar la llave. Casos visibles de reintento y conflicto. |
| Respuesta antigua reemplaza a la nueva | `loadSeries` renderiza cualquier respuesta y su catch limpia la vista sin comprobar vigencia. Reproducción: período 1–7 con 1200 ms seguido de 4–7 sin retraso. |

Evidencia manual inicial: En la revisión del código original se identificaron errores en el cálculo del saldo inicial, movimientos inactivos, aislamiento entre empresas, duplicación de transacciones y respuestas asíncronas fuera de orden. El diagnóstico se realizó mediante el análisis del código y las pruebas disponibles, sin registrar una comprobación completa del navegador antes de corregir.

Orden elegido: diagnóstico, aislamiento de cuentas, invariantes financieras, idempotencia, control asíncrono, pruebas propias y documentación. Primero se protegen los datos, después se garantiza su cálculo y finalmente su presentación.

## Ejecución

Requisitos: Git, Python 3.10 o superior y navegador moderno. Versión usada: 3.14.10.

```bash
git clone https://github.com/Aven-Kal97/Examen_U3_backend_Angel_Lugo.git
cd Examen_U3_backend_Angel_Lugo
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m pytest
python -m uvicorn app.main:app --reload
```

Abrir http://127.0.0.1:8000 (GraphiQL: http://127.0.0.1:8000/graphql). No se necesitan variables de ambiente, Docker ni base de datos externa. Los datos se reinician al detener el servidor y volver a iniciarlo. En Windows la activación es `.venv\Scripts\activate`.

Sesiones de demostración: `admin-empresa-a` (lectura y escritura A), `consulta-empresa-a` (solo lectura A), `admin-empresa-b` (lectura y escritura B), `sin-lectura-empresa-a` (sin permisos financieros). En GraphiQL se usa el header `Authorization: Bearer admin-empresa-a`. Son credenciales ficticias del almacén original, no secretos reales.

Resultado esperado de pytest: 15 passed, sin fallas ni omisiones.

## Diagnóstico y decisiones

### TODO 1 — Aislamiento

Se valida `accounts.read`, existencia, estado activo y empresa de la sesión en el servicio común a las consultas y mutaciones. Se devuelve `Cuenta no disponible` sin datos privados y se conservan los errores de autenticación y permisos. Se descartó filtrar solo en el frontend porque GraphQL permite llamadas directas. Evidencia: pruebas visibles de aislamiento y propietario, y prueba propia de mutación ajena, cuenta inactiva, cuenta inexistente, token inválido y permisos.

### TODO 2 — Serie financiera

Se omiten movimientos inactivos antes de cualquier cálculo. Se acumula el neto previo al intervalo sobre el saldo base y se agrupan los movimientos dentro de los límites inclusivos. Se recorre cada día con `timedelta`; los días sin actividad tienen valores Decimal cero y conservan el saldo. Se descartó recorrer solo fechas con movimientos o usar float porque perderían días o precisión. Evidencia: pruebas de Banco, Caja, Ahorro, período parcial y período de un día. Se rechazan también importes Decimal no finitos.

### TODO 3 — Idempotencia

Se buscan las llaves dentro de la misma empresa. Se comparan cuenta, fecha, tipo e importe Decimal normalizados; coincidencia devuelve una copia del mismo movimiento y conflicto lanza `ValidationError` con `otros datos`. La búsqueda y la inserción usan el mismo RLock para evitar duplicados concurrentes. Se descartó una llave global para no acoplar empresas, y una comparación de importes como texto porque 25 y 25.00 representan el mismo valor. Evidencia: reintentos, conflicto, importes equivalentes, llaves distintas y reutilización independiente entre empresas.

### TODO 4 — Estado asíncrono

Se usa una secuencia creciente en las consultas de cuentas y otra en las series. Solo la petición vigente puede renderizar, cambiar el estado o limpiar el dashboard en caso de error. Al cambiar de sesión se invalida la serie anterior y se limpia su información. Las peticiones antiguas pueden finalizar pero se ignoran. Se descartó AbortController para mantener el mecanismo simple sin gestionar cancelaciones como errores; se conserva delayMs.

Comprobación manual final: Después de las correcciones, comprobé que el dashboard conservó el período más reciente del 4 al 7 de noviembre de 2026, mostrando exactamente cuatro días, sin que la respuesta anterior reemplazara los resultados. Para el período del 1 al 7 de noviembre, obtuve un saldo inicial de 1200.00, ingresos de 350.00, egresos de 100.00 y saldo final de 1450.00. En la primera prueba de doble envío, ambas solicitudes devolvieron tx-100 y en la segunda devolvieron tx-101, con sameId igual a true en ambos casos. Cada prueba incrementó el saldo únicamente en 10.00, llegando finalmente a 1470.00. Además, las 15 pruebas automatizadas fueron aprobadas, sin fallas ni omisiones.

### TODO 5 — Pruebas propias

Se sustituyeron los tres casos omitidos por pruebas que comprueban un período de un día sin movimientos futuros, el rechazo de mutaciones ajenas sin cambios en el almacén (además de autenticación y permisos), y reintentos normalizados con llaves distintas e independencia entre empresas. No se modificaron las pruebas visibles. Se descartó replicarlas literalmente porque no aportaría cobertura adicional.

### TODO 6 — Documentación

Se documentan comandos, decisiones y evidencias para una ejecución reproducible. Se descartó entregar solo el código porque no demuestra la verificación ni explica las decisiones.

## Resultados

Resultado real de pytest: 15 passed, 1 warning in 0.13s.

Banco, del 1 al 7 de noviembre de 2026: saldo inicial comprobado 1200.00, ingresos 350.00, egresos 100.00, saldo final 1450.00. El 3 de noviembre no se contabiliza el movimiento inactivo de 9999.00, por lo que el saldo permanece en 1400.00. Caja termina en -50.00 y Ahorro conserva siete días en cero.

Identificadores reales del reintento: `tx-100` y `tx-100` (mismo identificador, consulta GraphQL con el almacén reiniciado).

## Decisión arquitectónica

Usaría una cola de mensajes duradera para procesar movimientos en segundo plano y SSE para notificar al navegador. Al confirmar un movimiento, se registra un evento en un outbox transaccional junto con el cambio de saldo (en una futura implementación con base de datos). Un publicador envía el evento a la cola. El consumidor recalcula el saldo, detecta la transición de no negativo a negativo y guarda una notificación por cuenta y empresa. Un servicio SSE entrega esa notificación únicamente a las sesiones autorizadas de la empresa correspondiente.

La cola es comunicación interna entre servicios, permite reintentos y desacopla el procesamiento. SSE es transporte unidireccional del servidor al navegador mediante HTTP; no sustituye una cola. WebSocket sería útil si hiciera falta comunicación bidireccional continua, y polling podría funcionar como alternativa simple pero genera consultas repetidas.

Si el consumidor está desconectado, los eventos esperan en la cola duradera hasta que vuelva y se confirme su procesamiento. Si el navegador se desconecta, se reconecta con Last-Event-ID y recupera notificaciones persistidas; si el historial expiró, consulta el estado actual. Cada evento tiene un identificador único. Se guarda el identificador procesado y el efecto dentro de la misma transacción, se confirma el mensaje después del commit y se deduplican notificaciones por ID tanto en servidor como en cliente. Así una redelivery no produce otra alerta.

## Uso responsable de IA

Se utilizó IA para analizar el código, proponer correcciones, preparar pruebas y organizar la documentación. Las propuestas se deben contrastar con los requisitos: el control de secuencia incluye también los errores tardíos y los cambios de sesión, no solamente el renderizado exitoso. La validación se realiza ejecutando pytest, comprobando importes e identificadores y repitiendo la carrera en el navegador. Correcciones adicionales a sugerencias de IA durante la revisión personal: Revisé la propuesta de IA para implementar la idempotencia mediante una llave única y controlar las respuestas asíncronas mediante números de secuencia. Verifiqué que la comprobación y creación de transacciones se realizaran dentro del mismo bloque de exclusión mutua, evitando movimientos duplicados, y que únicamente la petición más reciente pudiera actualizar el dashboard. Comprobé estas soluciones mediante las 15 pruebas automatizadas, el doble envío de transacciones y la ejecución de consultas consecutivas con diferentes tiempos de respuesta desde la consola del navegador. No fue necesario modificar las pruebas originales ni sus resultados esperados.
