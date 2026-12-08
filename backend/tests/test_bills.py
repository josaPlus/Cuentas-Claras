import asyncio
from datetime import timedelta
from decimal import Decimal as D

from sqlalchemy import select, update

from app import services
from app.config import get_settings
from app.models import Share


def share_body(**kw):
    body = {"payer_name": "Ana", "method": "qr", "mode": "equal"}
    body.update(kw)
    return body


async def test_caja_sin_sesion_401(anon):
    assert (await anon.get("/api/bills")).status_code == 401
    assert (await anon.post("/api/bills", json={})).status_code == 401
    assert (await anon.get("/api/review")).status_code == 401


async def test_crear_y_listar_cuenta(caja, make_bill):
    bill = await make_bill()
    assert bill["total"] == "100.00" and bill["per_part"] == "33.33"
    assert bill["public_url"] == f"https://cuentas.test/m/{bill['public_token']}"
    r = await caja.get("/api/bills?status=open")
    assert [b["id"] for b in r.json()["bills"]] == [bill["id"]]


async def test_crear_cuenta_validaciones(caja):
    r = await caja.post("/api/bills", json={"table_label": "M1", "total": "10.001", "parts": 2})
    assert r.status_code == 422
    r = await caja.post("/api/bills", json={"table_label": "M1", "total": "0", "parts": 2})
    assert r.status_code == 422
    r = await caja.post("/api/bills", json={"table_label": "M1", "total": "10", "parts": 0})
    assert r.status_code == 422


async def test_tres_partes_iguales_y_no_cuarta(anon, make_bill):
    bill = await make_bill()
    tok = bill["public_token"]
    amounts = []
    for name in ("Ana", "Beto", "Caro"):
        r = await anon.post(f"/api/public/bills/{tok}/shares", json=share_body(payer_name=name))
        assert r.status_code == 201, r.text
        s = (await anon.get(f"/api/public/shares/{r.json()['share_token']}")).json()["share"]
        amounts.append(s["amount"])
    assert amounts == ["33.33", "33.33", "33.34"]

    r = await anon.post(f"/api/public/bills/{tok}/shares", json=share_body(payer_name="Dani"))
    assert r.status_code == 409
    r = await anon.post(
        f"/api/public/bills/{tok}/shares", json=share_body(mode="custom", amount="0.01")
    )
    assert r.status_code == 409

    pub = (await anon.get(f"/api/public/bills/{tok}")).json()
    assert pub["available"] == "0.00" and pub["equal_amount"] is None
    assert [s["payer_name"] for s in pub["shares"]] == ["Ana", "Beto", "Caro"]


async def test_otra_cantidad_no_excede_lo_que_falta(anon, make_bill):
    tok = (await make_bill())["public_token"]
    url = f"/api/public/bills/{tok}/shares"
    r = await anon.post(url, json=share_body(mode="custom", amount="70.00"))
    assert r.status_code == 201
    r = await anon.post(url, json=share_body(mode="custom", amount="30.01"))
    assert r.status_code == 409
    assert r.json()["detail"] == "Solo faltan $30.00 por pagar."
    r = await anon.post(url, json=share_body(mode="custom", amount="30.00"))
    assert r.status_code == 201


async def test_concurrencia_no_sobre_aparta(anon, make_bill):
    tok = (await make_bill())["public_token"]
    url = f"/api/public/bills/{tok}/shares"
    results = await asyncio.gather(
        *[anon.post(url, json=share_body(mode="custom", amount="30.00")) for _ in range(8)]
    )
    codes = sorted(r.status_code for r in results)
    assert codes.count(201) == 3 and codes.count(409) == 5
    pub = (await anon.get(f"/api/public/bills/{tok}")).json()
    assert pub["reserved"] == "90.00" and pub["available"] == "10.00"


async def test_cobro_a_celular_requiere_telefono(anon, make_bill):
    tok = (await make_bill())["public_token"]
    url = f"/api/public/bills/{tok}/shares"
    r = await anon.post(url, json=share_body(method="pn"))
    assert r.status_code == 422
    r = await anon.post(url, json=share_body(method="pn", phone="55123"))
    assert r.status_code == 422
    r = await anon.post(url, json=share_body(method="pn", phone="5512345678"))
    assert r.status_code == 201


async def test_parte_vencida_libera_cupo(anon, session, make_bill):
    tok = (await make_bill(parts=1))["public_token"]
    url = f"/api/public/bills/{tok}/shares"
    assert (await anon.post(url, json=share_body())).status_code == 201
    assert (await anon.post(url, json=share_body())).status_code == 409

    past = services.now_utc() - timedelta(seconds=1)
    await session.execute(update(Share).values(expires_at=past))
    await session.commit()

    pub = (await anon.get(f"/api/public/bills/{tok}")).json()
    assert pub["available"] == "100.00" and pub["shares"] == []
    assert (await anon.post(url, json=share_body())).status_code == 201
    statuses = sorted((await session.scalars(select(Share.status))).all())
    assert statuses == ["expired", "pending"]


async def test_num_ref_y_expiracion(anon, session, make_bill):
    tok = (await make_bill())["public_token"]
    r = await anon.post(f"/api/public/bills/{tok}/shares", json=share_body())
    share = await session.scalar(select(Share).where(Share.token == r.json()["share_token"]))
    s = get_settings()
    assert share.num_ref == str(share.id % 10_000_000)
    hold = (share.expires_at - share.created_at).total_seconds()
    assert abs(hold - (s.hold_seconds + s.grace_seconds)) < 5


async def test_demo_cobra_centavo_pero_avance_usa_amount(session, make_bill):
    tok = (await make_bill())["public_token"]
    demo = get_settings().model_copy(update={"demo_mode": True})
    share = await services.reserve_share(
        session, demo, public_token=tok, payer_name="Ana", phone=None,
        method="qr", mode="equal", amount=None,
    )
    assert share.amount == D("33.33") and share.charge_amount == D("0.01")


async def test_cancelar_cuenta(caja, anon, make_bill):
    bill = await make_bill()
    tok = bill["public_token"]
    await anon.post(f"/api/public/bills/{tok}/shares", json=share_body())
    r = await caja.post(f"/api/bills/{bill['id']}/cancel")
    assert r.status_code == 200
    data = r.json()
    assert data["bill"]["status"] == "cancelled"
    assert [s["status"] for s in data["shares"]] == ["expired"]
    r = await anon.post(f"/api/public/bills/{tok}/shares", json=share_body())
    assert r.status_code == 409


async def test_cuenta_inexistente(anon):
    assert (await anon.get("/api/public/bills/nope")).status_code == 404
    r = await anon.post("/api/public/bills/nope/shares", json=share_body())
    assert r.status_code == 404
