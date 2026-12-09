import json
import logging
import secrets
from datetime import UTC, datetime
from decimal import Decimal
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from standardwebhooks.webhooks import Webhook, WebhookVerificationError

from .. import services
from ..config import Settings, get_settings
from ..db import get_session
from ..models import Share
from ..serializers import m

log = logging.getLogger("cuentas_claras.webhooks")
router = APIRouter(tags=["webhooks"])


@router.post("/webhooks/pey")
async def pey_webhook(
    request: Request,
    session: AsyncSession = Depends(get_session),
    settings: Settings = Depends(get_settings),
):
    raw = await request.body()  # cuerpo crudo: la firma se calcula sobre los bytes exactos
    if not settings.pey_webhook_secret:
        log.error("PEY_WEBHOOK_SECRET no está configurado")
        raise HTTPException(500, "Webhook no configurado.")
    try:
        Webhook(settings.pey_webhook_secret).verify(raw, dict(request.headers))
    except WebhookVerificationError:
        raise HTTPException(401, "Firma inválida.")
    try:
        payload = json.loads(raw)
    except ValueError:
        raise HTTPException(400, "Cuerpo inválido.")
    if not isinstance(payload, dict):
        raise HTTPException(400, "Cuerpo inválido.")

    webhook_id = request.headers.get("webhook-id")
    outcome = await services.apply_payment(session, payload, webhook_id=webhook_id)
    log.info("webhook %s tx=%s → %s", webhook_id, payload.get("transactionId"), outcome)
    return {"status": outcome}


# --- Solo desarrollo local (PEY_DRY_RUN=true) ---------------------------------


class SimulateIn(BaseModel):
    amount: Annotated[Decimal, Field(gt=0, max_digits=10, decimal_places=2)] | None = None
    transaction_id: str | None = None


@router.post("/api/dev/simulate-payment/{share_token}")
async def simulate_payment(
    share_token: str,
    body: SimulateIn | None = None,
    session: AsyncSession = Depends(get_session),
    settings: Settings = Depends(get_settings),
):
    """Simula el webhook de Pey para una parte. Deshabilitado si PEY_DRY_RUN=false."""
    if not settings.pey_dry_run:
        raise HTTPException(404, "No encontrado.")
    body = body or SimulateIn()
    share = await session.scalar(select(Share).where(Share.token == share_token))
    if share is None:
        raise HTTPException(404, "No encontramos ese pago.")
    payload = {
        "type": "codi.qr.payment_received" if share.method == "qr" else "codi.pn.payment_received",
        "amount": float(body.amount or share.charge_amount),
        "transactionId": body.transaction_id or "SIM" + secrets.token_hex(8),
        "numRef": share.num_ref,
        "concept": "simulado",
        "datePaid": int(datetime.now(UTC).timestamp()),
        "metadata": {"externalMetadata": {"shareId": str(share.id), "billId": str(share.bill_id)}},
    }
    if share.codi_qr_id:
        payload["codiQrId"] = share.codi_qr_id
    await session.commit()
    outcome = await services.apply_payment(session, payload, webhook_id="sim")
    return {"status": outcome, "transaction_id": payload["transactionId"], "amount": m(Decimal(str(payload["amount"])))}
