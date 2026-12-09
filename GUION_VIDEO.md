# Guion del video (≤ 3 min)

**Antes de grabar**
- 2–3 personas con CoDi activo en una cuenta de débito o nómina (no de ahorro), cada una con su celular.
- Laptop o tablet con la caja abierta en `/caja`; mesa de 3 personas con un total realista
  (p. ej. $450.00 → $150.00 c/u). Se cobra $0.01 por persona.
- Abre el link de la mesa una vez antes de grabar para "despertar" el servicio.
- Ten a la mano el portal de Pey en **Webhook Logs** por si quieres mostrarlo.

| Tiempo | Qué se ve | Qué se dice |
|---|---|---|
| 0:00–0:20 | Mesa con amigos y la cuenta en papel | "Dividir la cuenta en grupo es lento: unos con tarjeta, otros 'ahorita te transfiero', y la caja no sabe cuánto falta." |
| 0:20–0:40 | Caja: **Nueva cuenta** → Mesa 4, $450, 3 personas → QR grande | "La caja abre la cuenta de la mesa y muestra este QR." |
| 0:40–1:10 | Comensal 1 escanea → **Pagar mi parte ($150.00)** → nombre → **Cobro a mi celular** → acepta en la app de su banco | "Cada quien paga su parte con CoDi, desde su propio banco, sin comisión. Con el cobro a celular la solicitud llega directo a su app." |
| 1:10–1:40 | Comensal 2 con **QR**; comensal 3 con **Pagar otra cantidad**. Corte a la caja llenándose en vivo | "También puede pagar con QR o solo lo que consumió. La caja ve en tiempo real quién ya pagó." |
| 1:40–2:10 | La caja llega al total → **Cuenta cerrada ✓**; los celulares muestran "¡Pagado! Gracias" | "Cuando se completa el total, la cuenta se cierra sola. Se concilia con el webhook firmado de Pey." |
| 2:10–2:40 | Robustez: intentar "Pagar otra cantidad" mayor a lo que falta → error; sección **Pagos por revisar** | "Nadie puede pagar de más, y si alguien paga dos veces el mismo QR, el pago queda en 'por revisar' para devolverlo." |
| 2:40–3:00 | Banda de modo demo y logo | "En el demo cada parte se cobra un centavo, y lo decimos en pantalla. Siguiente paso: que cualquier restaurante se dé de alta con su CLABE." |

**Notas**
- Si un push no llega (banco sin CoDi), se muestra el QR de respaldo con aviso: también es parte del demo.
- Para mostrar "por revisar" sin gastar de más: un comensal escanea de nuevo el mismo QR y paga otro centavo
  → aparece como **Pago duplicado** en la caja.
