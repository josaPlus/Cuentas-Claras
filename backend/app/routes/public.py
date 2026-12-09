"""Rutas del comensal (sin sesión)."""

from datetime import timedelta
from decimal import Decimal
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from .. import events, services
from ..config import Settings, get_settings
from ..db import get_session
from ..models import Bill, Share
from ..pey import PeyClient, get_pey
from ..serializers import m, share_out, totals_out

router = APIRouter(prefix="/api/public", tags=["public"])


class ShareIn(BaseModel):
    payer_name: str = Field(min_length=1, max_length=60)
    phone: str | None = Field(default=None, pattern=r"^[0-9]{10}$")
    method: Literal["pn", "qr"]
    mode: Literal["equal", "custom"]
    amount: Annotated[Decimal, Field(gt=0, max_digits=10, decimal_places=2)] | None = None


async def _public_bill(session: AsyncSession, bill: Bill, settings: Settings) -> dict:
    shares = await services.load_shares(session, bill.id)
    totals = services.compute_totals(bill, shares, services.now_utc())
    visible = [s for s in shares if s.status in ("pending", "paid")]
    return {
        "table_label": bill.table_label,
        "restaurant": settings.restaurant_name,
        "status": bill.status,
        "parts": bill.parts,
        **totals_out(totals),
        "shares": [share_out(s, private=False) for s in visible],
        "demo": settings.demo_mode,
        "demo_charge": m(services.DEMO_CHARGE) if settings.demo_mode else None,
        # Solo local: el frontend muestra un botón para simular el pago.
        "dev_simulate": settings.pey_dry_run,
    }


async def _bill_by_token(session: AsyncSession, public_token: str) -> Bill:
    bill = await session.scalar(select(Bill).where(Bill.public_token == public_token))
    if bill is None:
        raise HTTPException(404, "No encontramos esa cuenta.")
    return bill


@router.get("/bills/{public_token}")
async def get_bill(
    public_token: str,
    session: AsyncSession = Depends(get_session),
    settings: Settings = Depends(get_settings),
):
    bill = await _bill_by_token(session, public_token)
    await services.expire_due(session, bill_id=bill.id)
    return await _public_bill(session, bill, settings)


@router.post("/bills/{public_token}/shares", status_code=201)
async def create_share(
    public_token: str,
    body: ShareIn,
    session: AsyncSession = Depends(get_session),
    settings: Settings = Depends(get_settings),
    pey: PeyClient = Depends(get_pey),
):
    share = await services.reserve_share(
        session,
        settings,
        public_token=public_token,
        payer_name=body.payer_name,
        phone=body.phone,
        method=body.method,
        mode=body.mode,
        amount=body.amount,
    )
    share = await services.charge_share(session, settings, pey, share.id)
    return {"share_token": share.token, "method": share.method, "notice": share.notice}


@router.get("/shares/{share_token}")
async def get_share(
    share_token: str,
    session: AsyncSession = Depends(get_session),
    settings: Settings = Depends(get_settings),
):
    share = await session.scalar(select(Share).where(Share.token == share_token))
    if share is None:
        raise HTTPException(404, "No encontramos ese pago.")
    await services.expire_due(session, bill_id=share.bill_id)
    await session.refresh(share)
    bill = await session.get(Bill, share.bill_id)
    return {
        "share": {
            **share_out(share, private=False),
            "qr_image": share.qr_image,
            "qr_string": share.qr_string,
            "notice": share.notice,
            # Hasta cuándo puede pagar (sin el margen de gracia interno).
            "pay_until": share.expires_at - timedelta(seconds=settings.grace_seconds),
        },
        "bill": await _public_bill(session, bill, settings),
        "public_token": bill.public_token,
    }


@router.get("/bills/{public_token}/events")
async def bill_events(public_token: str, session: AsyncSession = Depends(get_session)):
    bill = await _bill_by_token(session, public_token)
    await session.close()  # no retener la conexión mientras dura el stream
    return StreamingResponse(
        events.stream(events.bill_channel(bill.id)),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
