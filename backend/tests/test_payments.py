"""Cobro con Pey (cliente falso), webhook firmado e idempotente y conciliación."""

import json
import secrets
from datetime import UTC, datetime, timedelta
from decimal import Decimal as D

import pytest
import pytest_asyncio
from sqlalchemy import select, update
from standardwebhooks.webhooks import Webhook

from app import services
from app.config import get_settings
from app.main import app
from app.models import Bill, Payment, Share
from app.pey import PeyError, get_pey


class FakePey:
    def __init__(self):
        self.calls: list[tuple[str, dict]] = []
        self.fail_pn = False
        self.fail_qr = False

    async def create_qr(self, **kw):
        self.calls.append(("qr", kw))
        if self.fail_qr:
            raise PeyError(500, "INTERNAL_SERVER_ERROR", "Error creating CoDi QR")
        idc = "IDC" + secrets.token_hex(4)
        return {"id": idc, "qrString": f'{{"IDC":"{idc}"}}', "qrImage": "iVBORw0KGgo="}

    async def create_pn(self, **kw):
        self.calls.append(("pn", kw))
        if self.fail_pn:
            raise PeyError(400, "INVALID_PARAMETER", "Phone not registered in CoDi")
        return {"transactionId": "01PN" + secrets.token_hex(8), "codiId": "1" * 20}


@pytest_asyncio.fixture
async def pey(db):
    fake = FakePey()
    app.dependency_overrides[get_pey] = lambda: fake
    yield fake
    app.dependency_overrides.pop(get_pey, None)


def signed(payload: dict, msg_id: str | None = None) -> tuple[bytes, dict]:
    body = json.dumps(payload)
    msg_id = msg_id or "msg_" + secrets.token_hex(6)
    ts = datetime.now(UTC)
    sig = Webhook(get_settings().pey_webhook_secret).sign(msg_id, ts, body)
    headers = {
        "webhook-id": msg_id,
        "webhook-timestamp": str(int(ts.timestamp())),
        "webhook-signature": sig,
        "content-type": "application/json",
    }
    return body.encode(), headers


def event(share: Share | None, amount, tx=None, kind="qr", **extra) -> dict:
    payload = {
        "type": f"codi.{kind}.payment_received",
        "amount": float(amount),
        "transactionId": tx or "01TX" + secrets.token_hex(8),
        "concept": "Mesa 4",
        "datePaid": int(datetime.now(UTC).timestamp()),
        "numRef": share.num_ref if share else "1",
        "metadata": {
            "clabe": "012180015826225713",
            "bankCode": 40012,
            "externalMetadata": (
                {"shareId": str(share.id), "billId": str(share.bill_id)} if share else {}
            ),
        },
    }
    if share is not None and share.codi_qr_id and kind == "qr":
        payload["codiQrId"] = share.codi_qr_id
    payload.update(extra)
    return payload


async def post_webhook(client, payload, msg_id=None):
    body, headers = signed(payload, msg_id)
    return await client.post("/webhooks/pey", content=body, headers=headers)


@pytest_asyncio.fixture
async def new_share(anon, session, pey, make_bill):
    async def _new(bill=None, **kw) -> Share:
        bill = bill or await make_bill()
        body = {"payer_name": "Ana", "method": "qr", "mode": "equal"} | kw
        r = await anon.post(f"/api/public/bills/{bill['public_token']}/shares", json=body)
        assert r.status_code == 201, r.text
        session.expunge_all()
        return await session.scalar(select(Share).where(Share.token == r.json()["share_token"]))

    return _new


async def reload(session, model, pk):
    session.expunge_all()
    return await session.get(model, pk)


# --- Cobro ---------------------------------------------------------------------


async def test_qr_crea_cobro_con_metadata(new_share, pey):
    share = await new_share()
    kind, kw = pey.calls[-1]
    assert kind == "qr"
    assert kw["amount"] == D("33.33") and kw["num_ref"] == share.num_ref
    assert kw["expiration"] == get_settings().hold_seconds
    assert kw["metadata"] == {"shareId": share.id, "billId": share.bill_id}
    assert share.codi_qr_id and share.qr_image and share.status == "pending"


async def test_push_ok(new_share, pey):
    share = await new_share(method="pn", phone="5512345678")
    assert [c[0] for c in pey.calls] == ["pn"]
    assert share.method == "pn" and share.pey_transaction_id.startswith("01PN")
    assert share.notice is None


async def test_push_rechazado_respaldo_a_qr(anon, new_share, pey):
    pey.fail_pn = True
    share = await new_share(method="pn", phone="5512345678")
    assert [c[0] for c in pey.calls] == ["pn", "qr"]
    assert share.method == "qr" and share.codi_qr_id and share.status == "pending"
    assert share.notice == services.PN_FALLBACK_NOTICE
    r = await anon.get(f"/api/public/shares/{share.token}")
    assert r.json()["share"]["notice"] == services.PN_FALLBACK_NOTICE


async def test_qr_falla_libera_cupo(anon, session, pey, make_bill):
    bill = await make_bill(parts=1)
    pey.fail_qr = True
    url = f"/api/public/bills/{bill['public_token']}/shares"
    r = await anon.post(url, json={"payer_name": "Ana", "method": "qr", "mode": "equal"})
    assert r.status_code == 502
    assert (await session.scalar(select(Share.status))) == "failed"
    pey.fail_qr = False
    r = await anon.post(url, json={"payer_name": "Ana", "method": "qr", "mode": "equal"})
    assert r.status_code == 201


async def test_demo_cobra_centavo_a_pey(session, pey, make_bill):
    tok = (await make_bill())["public_token"]
    demo = get_settings().model_copy(update={"demo_mode": True})
    share = await services.reserve_share(
        session, demo, public_token=tok, payer_name="Ana", phone=None,
        method="qr", mode="equal", amount=None,
    )
    await services.charge_share(session, demo, pey, share.id)
    assert pey.calls[-1][1]["amount"] == D("0.01")


# --- Webhook -------------------------------------------------------------------


async def test_webhook_aplica_una_vez(anon, session, new_share):
    share = await new_share()
    payload = event(share, "33.33")
    r = await post_webhook(anon, payload)
    assert r.status_code == 200 and r.json() == {"status": "applied"}
    # Reentrega (mismo transactionId, otro webhook-id): no se aplica dos veces.
    r = await post_webhook(anon, payload)
    assert r.json() == {"status": "already_processed"}

    share = await reload(session, Share, share.id)
    assert share.status == "paid" and share.paid_at is not None
    assert len((await session.scalars(select(Payment))).all()) == 1
    pub = (await anon.get(f"/api/public/shares/{share.token}")).json()
    assert pub["share"]["status"] == "paid" and pub["bill"]["paid"] == "33.33"


async def test_firma_invalida_401_sin_cambios(anon, session, new_share):
    share = await new_share()
    body, headers = signed(event(share, "33.33"))
    headers["webhook-signature"] = "v1,AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA="
    r = await anon.post("/webhooks/pey", content=body, headers=headers)
    assert r.status_code == 401
    # Cuerpo alterado con firma válida del original -> 401
    body2, headers2 = signed(event(share, "33.33"))
    r = await anon.post("/webhooks/pey", content=body2.replace(b"33.33", b"99.99"), headers=headers2)
    assert r.status_code == 401
    assert (await reload(session, Share, share.id)).status == "pending"
    assert (await session.scalars(select(Payment))).all() == []


async def test_evento_no_de_pago_se_ignora(anon):
    r = await post_webhook(anon, {"type": "bankAccount.updated", "id": "x"})
    assert r.status_code == 200 and r.json() == {"status": "ignored"}


async def test_segundo_pago_duplicate_en_revision(caja, anon, session, new_share):
    share = await new_share()
    assert (await post_webhook(anon, event(share, "33.33"))).json()["status"] == "applied"
    assert (await post_webhook(anon, event(share, "33.33"))).json()["status"] == "duplicate"

    detail = (await caja.get(f"/api/bills/{share.bill_id}")).json()
    assert detail["bill"]["paid"] == "33.33"  # no altera el total
    review = (await caja.get("/api/review")).json()["payments"]
    assert [p["outcome"] for p in review] == ["duplicate"]


async def test_vencida_con_cupo_revived(anon, session, new_share):
    share = await new_share()
    await session.execute(
        update(Share).values(expires_at=services.now_utc() - timedelta(seconds=1))
    )
    await session.commit()
    await anon.get(f"/api/public/shares/{share.token}")  # dispara la expiración
    assert (await reload(session, Share, share.id)).status == "expired"

    r = await post_webhook(anon, event(share, "33.33"))
    assert r.json()["status"] == "revived"
    assert (await reload(session, Share, share.id)).status == "paid"


async def test_vencida_sin_cupo_late(caja, anon, session, new_share, make_bill):
    bill = await make_bill(parts=1)
    first = await new_share(bill=bill)
    await session.execute(
        update(Share).values(expires_at=services.now_utc() - timedelta(seconds=1))
    )
    await session.commit()
    second = await new_share(bill=bill)  # ocupa todo el cupo
    assert (await reload(session, Share, first.id)).status == "expired"

    r = await post_webhook(anon, event(first, "100.00"))
    assert r.json()["status"] == "late"
    assert (await reload(session, Share, first.id)).status == "expired"
    assert (await reload(session, Share, second.id)).status == "pending"
    review = (await caja.get("/api/review")).json()["payments"]
    assert [p["outcome"] for p in review] == ["late"]


async def test_pago_menor_underpaid(anon, session, new_share):
    share = await new_share()
    r = await post_webhook(anon, event(share, "10.00"))
    assert r.json()["status"] == "underpaid"
    assert (await reload(session, Share, share.id)).status == "pending"


async def test_pago_sin_parte_unmatched(anon, session):
    r = await post_webhook(anon, event(None, "50.00"))
    assert r.json()["status"] == "unmatched"
    p = (await session.scalars(select(Payment))).one()
    assert p.outcome == "unmatched" and p.share_id is None


async def test_respaldo_por_codi_qr_id(anon, session, new_share):
    share = await new_share()
    payload = event(share, "33.33")
    payload["metadata"] = {}  # sin metadata: se encuentra por codiQrId
    assert (await post_webhook(anon, payload)).json()["status"] == "applied"


async def test_push_respaldo_por_transaction_id(anon, session, new_share):
    share = await new_share(method="pn", phone="5512345678")
    payload = event(share, "33.33", tx=share.pey_transaction_id, kind="pn")
    payload["metadata"] = {}
    assert (await post_webhook(anon, payload)).json()["status"] == "applied"


async def test_cierre_automatico(caja, anon, session, new_share, make_bill):
    bill = await make_bill()
    shares = [await new_share(bill=bill, payer_name=n) for n in ("Ana", "Beto", "Caro")]
    for s in shares[:2]:
        await post_webhook(anon, event(s, s.amount))
    assert (await reload(session, Bill, bill["id"])).status == "open"
    await post_webhook(anon, event(shares[2], shares[2].amount))

    b = await reload(session, Bill, bill["id"])
    assert b.status == "paid" and b.closed_at is not None
    detail = (await caja.get(f"/api/bills/{bill['id']}")).json()["bill"]
    assert detail["paid"] == "100.00" and detail["remaining"] == "0.00"
    r = await anon.post(
        f"/api/public/bills/{bill['public_token']}/shares",
        json={"payer_name": "Dani", "method": "qr", "mode": "custom", "amount": "1.00"},
    )
    assert r.status_code == 409
    assert (await caja.post(f"/api/bills/{bill['id']}/cancel")).status_code == 409


async def test_demo_avance_usa_amount(anon, session, pey, make_bill):
    bill = await make_bill()
    demo = get_settings().model_copy(update={"demo_mode": True})
    share = await services.reserve_share(
        session, demo, public_token=bill["public_token"], payer_name="Ana", phone=None,
        method="qr", mode="equal", amount=None,
    )
    await services.charge_share(session, demo, pey, share.id)
    r = await post_webhook(anon, event(share, "0.01"))
    assert r.json()["status"] == "applied"
    pub = (await anon.get(f"/api/public/bills/{bill['public_token']}")).json()
    assert pub["paid"] == "33.33"


@pytest.mark.parametrize("n", [5])
async def test_reentregas_concurrentes(anon, session, new_share, n):
    import asyncio

    share = await new_share()
    payload = event(share, "33.33")
    results = await asyncio.gather(*[post_webhook(anon, payload) for _ in range(n)])
    statuses = sorted(r.json()["status"] for r in results)
    assert statuses == ["already_processed"] * (n - 1) + ["applied"]
    assert len((await session.scalars(select(Payment))).all()) == 1


async def test_simulador_solo_en_dry_run(anon, new_share):
    share = await new_share()
    r = await anon.post(f"/api/dev/simulate-payment/{share.token}")
    assert r.status_code == 200 and r.json()["status"] == "applied"
