"""Reglas de dinero puras (sin base de datos)."""

from datetime import UTC, datetime, timedelta
from decimal import Decimal as D

from app.config import Settings
from app.models import Bill, Share
from app.services import charge_amount_for, compute_totals

NOW = datetime(2026, 12, 9, 20, 0, tzinfo=UTC)


def bill(total="100.00", parts=3):
    return Bill(total=D(total), parts=parts)


def share(amount, status="pending", expires_in=600):
    return Share(amount=D(amount), status=status, expires_at=NOW + timedelta(seconds=expires_in))


def test_partes_iguales_absorben_centavos():
    b = bill()
    t = compute_totals(b, [], NOW)
    assert t.per_part == D("33.33") and t.equal_amount == D("33.33")
    t = compute_totals(b, [share("33.33")], NOW)
    assert t.equal_amount == D("33.33")
    t = compute_totals(b, [share("33.33"), share("33.33", "paid")], NOW)
    assert t.equal_amount == D("33.34")  # última parte libre: exactamente lo que falta
    assert not t.equal_is_rest
    t = compute_totals(b, [share("33.33"), share("33.33"), share("33.34")], NOW)
    assert t.equal_amount is None and t.available == 0


def test_vencidas_no_ocupan_cupo():
    t = compute_totals(bill(), [share("33.33", expires_in=-1), share("33.33", "expired")], NOW)
    assert t.active_parts == 0 and t.available == D("100.00")


def test_sin_partes_libres_ofrece_lo_que_falta():
    # 2 partes de $100; alguien pagó $10 por consumo y otro su parte de $50 -> sin partes libres
    t = compute_totals(bill("100.00", 2), [share("10.00", "paid"), share("50.00")], NOW)
    assert t.free_parts == 0
    assert t.equal_amount == D("40.00") and t.equal_is_rest


def test_falta_menos_que_una_parte():
    t = compute_totals(bill("100.00", 4), [share("80.00", "paid")], NOW)
    assert t.free_parts == 3 and t.per_part == D("25.00")
    assert t.equal_amount == D("20.00") and t.equal_is_rest


def test_pagado_y_faltante():
    t = compute_totals(bill(), [share("33.33", "paid"), share("20.00")], NOW)
    assert t.paid == D("33.33") and t.reserved == D("20.00")
    assert t.remaining == D("66.67") and t.available == D("46.67")


def test_demo_cobra_un_centavo():
    assert charge_amount_for(D("120.00"), Settings(demo_mode=True)) == D("0.01")
    assert charge_amount_for(D("120.00"), Settings(demo_mode=False)) == D("120.00")
