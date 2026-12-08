"""Respuestas JSON. Los montos van como string con 2 decimales para no perder precisión."""

from datetime import datetime

from .config import Settings
from .models import Bill, Payment, Share
from .services import Totals

SHARE_STATUS_LABEL = {
    "pending": "Esperando pago",
    "paid": "Pagado",
    "expired": "Venció",
    "failed": "No se pudo cobrar",
}


def m(value) -> str | None:
    return None if value is None else f"{value:.2f}"


def public_url(bill: Bill, settings: Settings) -> str:
    return f"{settings.public_base_url.rstrip('/')}/m/{bill.public_token}"


def totals_out(t: Totals) -> dict:
    return {
        "total": m(t.total),
        "paid": m(t.paid),
        "reserved": m(t.reserved),
        "remaining": m(t.remaining),
        "available": m(t.available),
        "per_part": m(t.per_part),
        "equal_amount": m(t.equal_amount),
        "equal_is_rest": t.equal_is_rest,
        "active_parts": t.active_parts,
        "free_parts": max(t.free_parts, 0),
    }


def bill_out(bill: Bill, totals: Totals, settings: Settings) -> dict:
    return {
        "id": bill.id,
        "public_token": bill.public_token,
        "public_url": public_url(bill, settings),
        "table_label": bill.table_label,
        "parts": bill.parts,
        "status": bill.status,
        "created_at": bill.created_at,
        "closed_at": bill.closed_at,
        **totals_out(totals),
    }


def share_out(share: Share, *, private: bool) -> dict:
    """private=True agrega datos solo para la caja (teléfono, errores, ids de Pey)."""
    out = {
        "id": share.id,
        "payer_name": share.payer_name,
        "amount": m(share.amount),
        "charge_amount": m(share.charge_amount),
        "method": share.method,
        "mode": share.mode,
        "status": share.status,
        "status_label": SHARE_STATUS_LABEL[share.status],
        "created_at": share.created_at,
        "expires_at": share.expires_at,
        "paid_at": share.paid_at,
    }
    if private:
        out.update(
            phone=share.phone,
            num_ref=share.num_ref,
            codi_qr_id=share.codi_qr_id,
            pey_transaction_id=share.pey_transaction_id,
            error=share.error,
            notice=share.notice,
        )
    return out


def payment_out(p: Payment) -> dict:
    return {
        "transaction_id": p.transaction_id,
        "share_id": p.share_id,
        "bill_id": p.bill_id,
        "event_type": p.event_type,
        "amount": m(p.amount),
        "outcome": p.outcome,
        "received_at": p.received_at,
    }


def iso(dt: datetime | None) -> str | None:
    return dt.isoformat() if dt else None
