from decimal import Decimal
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from .. import events, services
from ..auth import current_user
from ..config import Settings, get_settings
from ..db import get_session
from ..models import Bill, Payment, User
from ..serializers import bill_out, payment_out, share_out

router = APIRouter(prefix="/api", tags=["caja"], dependencies=[Depends(current_user)])

REVIEW_OUTCOMES = ("duplicate", "late", "underpaid", "unmatched")
SSE_HEADERS = {"Cache-Control": "no-cache", "X-Accel-Buffering": "no"}


class BillIn(BaseModel):
    table_label: str = Field(min_length=1, max_length=60)
    total: Annotated[Decimal, Field(gt=0, max_digits=10, decimal_places=2)]
    parts: int = Field(ge=1, le=services.MAX_PARTS)


async def _bill_detail(session: AsyncSession, bill: Bill, settings: Settings) -> dict:
    shares = await services.load_shares(session, bill.id)
    totals = services.compute_totals(bill, shares, services.now_utc())
    return {
        "bill": bill_out(bill, totals, settings),
        "shares": [share_out(s, private=True) for s in shares],
        "demo": settings.demo_mode,
    }


@router.post("/bills", status_code=201)
async def create_bill(
    body: BillIn,
    user: User = Depends(current_user),
    session: AsyncSession = Depends(get_session),
    settings: Settings = Depends(get_settings),
):
    bill = await services.create_bill(session, user, body.table_label, body.total, body.parts)
    return await _bill_detail(session, bill, settings)


@router.get("/bills")
async def list_bills(
    status: Literal["open", "paid", "cancelled", "all"] = "open",
    session: AsyncSession = Depends(get_session),
    settings: Settings = Depends(get_settings),
):
    await services.expire_due(session)
    stmt = select(Bill).order_by(Bill.created_at.desc()).limit(100)
    if status != "all":
        stmt = stmt.where(Bill.status == status)
    bills = list(await session.scalars(stmt))
    now = services.now_utc()
    out = []
    for bill in bills:
        shares = await services.load_shares(session, bill.id)
        out.append(bill_out(bill, services.compute_totals(bill, shares, now), settings))
    return {"bills": out, "demo": settings.demo_mode, "restaurant": settings.restaurant_name}


@router.get("/bills/{bill_id}")
async def get_bill(
    bill_id: int,
    session: AsyncSession = Depends(get_session),
    settings: Settings = Depends(get_settings),
):
    await services.expire_due(session, bill_id=bill_id)
    bill = await session.get(Bill, bill_id)
    if bill is None:
        raise HTTPException(404, "No encontramos esa cuenta.")
    return await _bill_detail(session, bill, settings)


@router.post("/bills/{bill_id}/cancel")
async def cancel_bill(
    bill_id: int,
    session: AsyncSession = Depends(get_session),
    settings: Settings = Depends(get_settings),
):
    bill = await services.cancel_bill(session, bill_id)
    return await _bill_detail(session, bill, settings)


@router.get("/bills/{bill_id}/events")
async def bill_events(bill_id: int):
    return StreamingResponse(
        events.stream(events.bill_channel(bill_id)),
        media_type="text/event-stream",
        headers=SSE_HEADERS,
    )


@router.get("/caja/events")
async def caja_events():
    return StreamingResponse(
        events.stream(events.CAJA), media_type="text/event-stream", headers=SSE_HEADERS
    )


@router.get("/review")
async def review(session: AsyncSession = Depends(get_session)):
    stmt = (
        select(Payment)
        .where(Payment.outcome.in_(REVIEW_OUTCOMES))
        .order_by(Payment.received_at.desc())
        .limit(200)
    )
    return {"payments": [payment_out(p) for p in await session.scalars(stmt)]}
