# Cuentas Claras · uso de la API de Pey

**Problema.** Dividir la cuenta en grupo es lento: unos pagan con tarjeta, otros "ahorita te
transfiero" y la caja no sabe cuánto falta.

**Solución.** La caja abre la cuenta de la mesa y muestra un QR. Cada comensal lo escanea con su
celular, paga **su parte** con CoDi (sin comisión) y la caja ve en vivo quién ya pagó. Cuando la suma
llega al total, la cuenta se cierra sola.

## Cómo usamos Pey

**Cobro por parte.** Cada parte apartada genera su propio cobro CoDi en producción:

- `POST /codi/pn` (**cobro a celular**, opción por defecto): con el celular del comensal, la
  solicitud de pago le llega a la app de su banco.
- **Respaldo automático a QR:** si Pey rechaza el push (por ejemplo, el banco no tiene CoDi activo),
  llamamos a `POST /codi/qr` con `generateImage: true`, mostramos el QR y avisamos al comensal.
- En ambos: `expiration` = 600 s (lo que dura el apartado), `numRef` de la parte y
  `metadata = {shareId, billId}` para conciliar.

**Webhook.** `POST /webhooks/pey` recibe `codi.qr.payment_received` y `codi.pn.payment_received`:

- **Firma Standard Webhooks** verificada con el cuerpo crudo y el secreto `whsec_…`; si es inválida
  respondemos 401 y no cambia nada.
- **Idempotencia por `transactionId`** (llave primaria de la tabla de pagos). Una reentrega
  responde `already_processed`, aunque lleguen varias al mismo tiempo.
- **Conciliación:** buscamos la parte por `metadata.externalMetadata.shareId` y, como respaldo, por
  `codiQrId` o por el `transactionId` del push. Con la cuenta y la parte bloqueadas, clasificamos:
  - `applied`: la parte pasa a pagada.
  - `revived`: la parte había vencido, pero todavía cabía en la cuenta.
  - `late`: la parte venció y ya no cabe.
  - `duplicate`: otro pago a la misma parte. Como un QR de Pey puede pagarse varias veces antes de
    vencer, este caso es real.
  - `underpaid`: el pago fue menor a lo cobrado.
  - `unmatched`: no encontramos a qué parte pertenece.

  Los cuatro últimos aparecen en **"Pagos por revisar"** de la caja, para devolver o aclarar.
- **Cierre automático:** cuando lo pagado alcanza el total, la cuenta pasa a pagada y deja de
  aceptar partes. Caja y comensales lo ven al instante por Server-Sent Events.

**Nadie paga de más.** Apartar una parte bloquea la fila de la cuenta y valida, en la misma
transacción, que lo apartado más lo pagado nunca supere el total. Lo probamos con solicitudes
concurrentes.

**Modo demo, a la vista.** Sin sandbox de Pey, el demo cobra **$0.01 por parte** y lo dice en
pantalla ("Tu parte: $100.00 · se cobra $0.01 (demo)"). La conciliación compara contra lo cobrado y el
avance usa el monto real de cada parte. Los cobros, el webhook y la conciliación son reales, en
producción.

**Calidad.** 45 pruebas automatizadas contra PostgreSQL real cubren todos estos casos.

**Siguientes pasos.** Alta de restaurantes en autoservicio: cada negocio registra su CLABE con
`POST /bank-account` y sus cobros van directo a su cuenta con `bankAccountId`. Después, propinas,
devoluciones y facturación.
