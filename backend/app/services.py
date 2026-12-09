"""Reglas de negocio (todas las reglas de dinero viven aquí). Montos con Decimal."""

import secrets
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal

from sqlalchemy import exists, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from . import events
from .config import Settings
from .models import Bill, Payment, Share, User

CENT = Decimal("0.01")
DEMO_CHARGE = Decimal("0.01")
MAX_PARTS = 50
MAX_TOTAL = Decimal("99999999.99")


class ServiceError(Exception):
    def __init__(self, status: int, detail: str):
        super().__init__(detail)
        self.status = status
        self.detail = detail


def now_utc() -> datetime:
    return datetime.now(UTC)


def money(value) -> Decimal:
    return Decimal(value).quantize(CENT, rounding=ROUND_HALF_UP)


def fmt(value: Decimal) -> str:
    return f"${value:,.2f}"


def new_token() -> str:
    return secrets.token_urlsafe(12)  # 16 caracteres url-safe


# --- Cálculos -----------------------------------------------------------------


def is_active(share: Share, now: datetime) -> bool:
    """Ocupa cupo: pagada, o pendiente y sin vencer."""
    return share.status == "paid" or (share.status == "pending" and share.expires_at > now)


@dataclass(frozen=True)
class Totals:
    total: Decimal
    parts: int
    paid: Decimal  # suma de `amount` de partes pagadas (no de lo cobrado en demo)
    reserved: Decimal  # suma de `amount` de partes pendientes vigentes
    active_parts: int
    per_part: Decimal

    @property
    def remaining(self) -> Decimal:
        """Lo que falta por pagar."""
        return max(self.total - self.paid, Decimal("0.00"))

    @property
    def available(self) -> Decimal:
        """Lo que falta por apartar (ni pagado ni apartado)."""
        return max(self.total - self.paid - self.reserved, Decimal("0.00"))

    @property
    def free_parts(self) -> int:
        return self.parts - self.active_parts

    @property
    def equal_amount(self) -> Decimal | None:
        """Monto del botón "Pagar mi parte". None si ya no hay nada por apartar."""
        if self.available <= 0:
            return None
        if self.free_parts <= 1 or self.available < self.per_part:
            return self.available  # última parte o "pagar lo que falta": absorbe centavos
        return self.per_part

    @property
    def equal_is_rest(self) -> bool:
        """True si el botón debe decir "Pagar lo que falta" en lugar de "Pagar mi parte"."""
        return self.available > 0 and (self.free_parts <= 0 or self.available < self.per_part)


def compute_totals(bill: Bill, shares: list[Share], now: datetime) -> Totals:
    paid = sum((s.amount for s in shares if s.status == "paid"), Decimal("0.00"))
    reserved = sum(
        (s.amount for s in shares if s.status == "pending" and s.expires_at > now),
        Decimal("0.00"),
    )
    active = sum(1 for s in shares if is_active(s, now))
    return Totals(
        total=bill.total,
        parts=bill.parts,
        paid=paid,
        reserved=reserved,
        active_parts=active,
        per_part=money(bill.total / bill.parts),
    )


def charge_amount_for(amount: Decimal, settings: Settings) -> Decimal:
    return DEMO_CHARGE if settings.demo_mode else amount


# --- Cuentas ------------------------------------------------------------------


async def create_bill(
    session: AsyncSession, user: User, table_label: str, total: Decimal, parts: int
) -> Bill:
    table_label = table_label.strip()
    if not table_label:
        raise ServiceError(422, "Escribe el nombre o número de la mesa.")
    if total != money(total) or total <= 0 or total > MAX_TOTAL:
        raise ServiceError(422, "El total debe ser mayor a $0 y con máximo 2 decimales.")
    if not 1 <= parts <= MAX_PARTS:
        raise ServiceError(422, f"El número de personas debe estar entre 1 y {MAX_PARTS}.")
    if money(total / parts) <= 0:
        raise ServiceError(422, "El total es muy chico para dividirlo entre tantas personas.")
    bill = Bill(
        public_token=new_token(),
        table_label=table_label,
        total=total,
        parts=parts,
        status="open",
        created_by=user.id,
    )
    session.add(bill)
    await session.commit()
    events.publish(events.CAJA, "bill_created", {"bill_id": bill.id})
    return bill


async def load_shares(session: AsyncSession, bill_id: int) -> list[Share]:
    result = await session.scalars(select(Share).where(Share.bill_id == bill_id).order_by(Share.id))
    return list(result)


async def lock_bill(session: AsyncSession, **where) -> Bill | None:
    stmt = select(Bill).filter_by(**where).with_for_update()
    return await session.scalar(stmt)


async def cancel_bill(session: AsyncSession, bill_id: int) -> Bill:
    bill = await lock_bill(session, id=bill_id)
    if bill is None:
        raise ServiceError(404, "No encontramos esa cuenta.")
    if bill.status != "open":
        raise ServiceError(409, "Solo se pueden cancelar cuentas abiertas.")
    has_payments = await session.scalar(
        select(
            exists().where(Payment.bill_id == bill_id)
            | exists().where((Share.bill_id == bill_id) & (Share.status == "paid"))
        )
    )
    if has_payments:
        raise ServiceError(409, "La cuenta ya tiene pagos; no se puede cancelar.")
    await session.execute(
        update(Share)
        .where(Share.bill_id == bill_id, Share.status == "pending")
        .values(status="expired")
    )
    bill.status = "cancelled"
    bill.closed_at = now_utc()
    await session.commit()
    events.publish_bill(bill.id, "bill_updated", {"status": bill.status})
    return bill


# --- Partes -------------------------------------------------------------------


async def reserve_share(
    session: AsyncSession,
    settings: Settings,
    *,
    public_token: str,
    payer_name: str,
    phone: str | None,
    method: str,
    mode: str,
    amount: Decimal | None,
    now: datetime | None = None,
) -> Share:
    """Aparta una parte. Bloquea la cuenta (FOR UPDATE) para que nunca se sobre-aparte."""
    now = now or now_utc()
    payer_name = payer_name.strip()
    if not payer_name:
        raise ServiceError(422, "Escribe tu nombre.")
    if method not in ("pn", "qr"):
        raise ServiceError(422, "Elige cobro a celular o QR.")
    if mode not in ("equal", "custom"):
        raise ServiceError(422, "Elige cómo quieres pagar.")
    if method == "pn" and not (phone and len(phone) == 10 and phone.isdigit()):
        raise ServiceError(422, "Escribe tu celular a 10 dígitos para el cobro a celular.")

    bill = await lock_bill(session, public_token=public_token)
    if bill is None:
        raise ServiceError(404, "No encontramos esa cuenta.")
    if bill.status != "open":
        await session.rollback()
        raise ServiceError(409, "Esta cuenta ya está cerrada.")

    expired = await _expire_pending(session, now, bill_id=bill.id)
    totals = compute_totals(bill, await load_shares(session, bill.id), now)

    if mode == "equal":
        value = totals.equal_amount
        if value is None:
            await session.rollback()
            raise ServiceError(409, "Ya no hay partes por pagar en esta cuenta.")
    else:
        if amount is None or amount != money(amount) or amount <= 0:
            await session.rollback()
            raise ServiceError(422, "Escribe una cantidad mayor a $0 con máximo 2 decimales.")
        if totals.available <= 0:
            await session.rollback()
            raise ServiceError(409, "Ya no hay nada por pagar en esta cuenta.")
        if amount > totals.available:
            await session.rollback()
            raise ServiceError(409, f"Solo faltan {fmt(totals.available)} por pagar.")
        value = amount

    share = Share(
        token=new_token(),
        bill_id=bill.id,
        payer_name=payer_name[:60],
        phone=phone or None,
        method=method,
        mode=mode,
        amount=value,
        charge_amount=charge_amount_for(value, settings),
        status="pending",
        expires_at=now + timedelta(seconds=settings.hold_seconds + settings.grace_seconds),
    )
    session.add(share)
    await session.flush()
    share.num_ref = str(share.id % 10_000_000)
    await session.commit()

    for sid, _ in expired:
        events.publish_bill(bill.id, "share_updated", {"share_id": sid, "status": "expired"})
    events.publish_bill(bill.id, "share_updated", {"share_id": share.id, "status": "pending"})
    return share


async def mark_share_failed(session: AsyncSession, share_id: int, error: str) -> None:
    """Pey rechazó el cobro: la parte deja de ocupar cupo."""
    share = await session.get(Share, share_id, with_for_update=True)
    if share is None or share.status != "pending":
        await session.rollback()
        return
    share.status = "failed"
    share.error = error[:500]
    await session.commit()
    events.publish_bill(share.bill_id, "share_updated", {"share_id": share.id, "status": "failed"})


# --- Expiración ---------------------------------------------------------------


async def _expire_pending(
    session: AsyncSession, now: datetime, bill_id: int | None = None
) -> list[tuple[int, int]]:
    """Marca como vencidas las partes pendientes. Regresa [(share_id, bill_id)]; no hace commit."""
    stmt = (
        update(Share)
        .where(Share.status == "pending", Share.expires_at < now)
        .values(status="expired")
        .returning(Share.id, Share.bill_id)
    )
    if bill_id is not None:
        stmt = stmt.where(Share.bill_id == bill_id)
    return [(r.id, r.bill_id) for r in (await session.execute(stmt)).all()]


async def expire_due(
    session: AsyncSession, now: datetime | None = None, bill_id: int | None = None
) -> int:
    """Vence partes pendientes cuyo apartado terminó. Se llama en ciclo y al consultar."""
    rows = await _expire_pending(session, now or now_utc(), bill_id=bill_id)
    await session.commit()
    for share_id, share_bill_id in rows:
        events.publish_bill(share_bill_id, "share_updated", {"share_id": share_id, "status": "expired"})
    return len(rows)


# --- Cobro con Pey ------------------------------------------------------------

PN_FALLBACK_NOTICE = (
    "No pudimos mandar el cobro a tu celular (puede que tu banco no tenga CoDi activado). "
    "Paga escaneando este QR desde la app de tu banco."
)


def pey_metadata(share: Share) -> dict:
    return {"shareId": share.id, "billId": share.bill_id}


async def charge_share(session: AsyncSession, settings: Settings, pey, share_id: int) -> Share:
    """Crea el cobro CoDi de una parte ya apartada. Se llama FUERA del bloqueo de la cuenta.

    Cobro a celular (push) con respaldo automático a QR si Pey lo rechaza.
    Si tampoco se puede crear el QR, la parte pasa a `failed` (libera el monto).
    """
    from .pey import PeyError

    share = await session.get(Share, share_id)
    bill = await session.get(Bill, share.bill_id)
    await session.commit()  # no retener la conexión mientras se llama a Pey
    concept = f"{bill.table_label} {settings.restaurant_name}"
    args = dict(
        amount=share.charge_amount,
        concept=concept,
        expiration=settings.hold_seconds,
        num_ref=share.num_ref,
        metadata=pey_metadata(share),
    )

    fields: dict = {}
    if share.method == "pn":
        try:
            res = await pey.create_pn(phone=share.phone, **args)
            fields = {"pey_transaction_id": res.get("transactionId")}
        except PeyError as exc:
            fields = {"notice": PN_FALLBACK_NOTICE, "method": "qr", "error": f"push: {exc}"[:500]}

    if not fields or fields.get("method") == "qr":
        try:
            res = await pey.create_qr(**args)
        except PeyError as exc:
            await mark_share_failed(session, share.id, f"qr: {exc}")
            raise ServiceError(502, "No pudimos generar el cobro con CoDi. Intenta de nuevo.")
        fields |= {
            "codi_qr_id": res.get("id"),
            "qr_string": res.get("qrString"),
            "qr_image": res.get("qrImage"),
        }

    share = await session.get(Share, share_id, with_for_update=True, populate_existing=True)
    for key, value in fields.items():
        setattr(share, key, value)
    await session.commit()
    events.publish_bill(share.bill_id, "share_updated", {"share_id": share.id, "status": share.status})
    return share


# --- Aplicar pago (webhook) ---------------------------------------------------

PAYMENT_EVENTS = ("codi.qr.payment_received", "codi.pn.payment_received")
REVIEW_OUTCOMES = ("duplicate", "late", "underpaid", "unmatched")


def _external_metadata(payload: dict) -> dict:
    """Pey regresa nuestro metadata en metadata.externalMetadata (valores como string)."""
    meta = payload.get("metadata") or {}
    if not isinstance(meta, dict):
        return {}
    ext = meta.get("externalMetadata")
    return ext if isinstance(ext, dict) else meta


def _to_int(value) -> int | None:
    try:
        return int(str(value))
    except (TypeError, ValueError):
        return None


async def _find_share_id(session: AsyncSession, payload: dict) -> int | None:
    share_id = _to_int(_external_metadata(payload).get("shareId"))
    if share_id is not None and await session.get(Share, share_id) is not None:
        return share_id
    if payload.get("codiQrId"):
        found = await session.scalar(select(Share.id).where(Share.codi_qr_id == payload["codiQrId"]))
        if found:
            return found
    if payload.get("transactionId"):
        return await session.scalar(
            select(Share.id).where(Share.pey_transaction_id == payload["transactionId"])
        )
    return None


def _paid_at(payload: dict) -> datetime:
    try:
        return datetime.fromtimestamp(float(payload["datePaid"]), UTC)
    except (KeyError, TypeError, ValueError, OverflowError):
        return now_utc()


async def apply_payment(
    session: AsyncSession, payload: dict, webhook_id: str | None = None,
    now: datetime | None = None,
) -> str:
    """Concilia un pago de Pey. Idempotente por transactionId. Regresa el resultado."""
    from sqlalchemy.exc import IntegrityError

    now = now or now_utc()
    event_type = payload.get("type")
    if event_type not in PAYMENT_EVENTS:
        return "ignored"
    tx = str(payload.get("transactionId") or "")
    if not tx:
        raise ServiceError(400, "Evento sin transactionId.")
    try:
        amount = money(Decimal(str(payload.get("amount"))))
    except ArithmeticError:
        raise ServiceError(400, "Evento con monto inválido.")

    share_id = await _find_share_id(session, payload)
    share = bill = None
    if share_id is not None:
        bill_id = await session.scalar(select(Share.bill_id).where(Share.id == share_id))
        # Orden de bloqueo: cuenta y luego parte (igual que al apartar) para evitar deadlocks.
        bill = await lock_bill(session, id=bill_id)
        share = await session.get(Share, share_id, with_for_update=True, populate_existing=True)

    # Se revisa después de bloquear: dos entregas simultáneas del mismo pago se serializan aquí.
    if await session.get(Payment, tx) is not None:
        await session.rollback()
        return "already_processed"

    if share is None:
        outcome = "unmatched"
    elif share.status == "paid":
        outcome = "duplicate"
    elif amount < share.charge_amount:
        outcome = "underpaid"
    elif share.status == "pending" and share.expires_at >= now:
        outcome = "applied"
    else:  # vencida, fallida o pendiente fuera de tiempo: revivir solo si cabe
        others = [s for s in await load_shares(session, bill.id) if s.id != share.id]
        totals = compute_totals(bill, others, now)
        outcome = "revived" if bill.status == "open" and share.amount <= totals.available else "late"

    closed = False
    if outcome in ("applied", "revived"):
        share.status = "paid"
        share.paid_at = _paid_at(payload)
        await session.flush()
        totals = compute_totals(bill, await load_shares(session, bill.id), now)
        if totals.paid >= bill.total and bill.status == "open":
            bill.status = "paid"
            bill.closed_at = now
            closed = True

    session.add(
        Payment(
            transaction_id=tx,
            webhook_id=webhook_id,
            share_id=share.id if share else None,
            bill_id=bill.id if bill else None,
            event_type=event_type,
            amount=amount,
            outcome=outcome,
            payload=payload,
        )
    )
    try:
        await session.commit()
    except IntegrityError:  # misma transacción procesada en paralelo (sin parte que bloquear)
        await session.rollback()
        return "already_processed"

    if share is not None:
        events.publish_bill(
            bill.id, "share_updated",
            {"share_id": share.id, "status": share.status, "outcome": outcome},
        )
    if closed:
        events.publish_bill(bill.id, "bill_updated", {"status": "paid"})
    if outcome in REVIEW_OUTCOMES:
        events.publish(events.CAJA, "review_added", {"transaction_id": tx, "outcome": outcome})
    return outcome
