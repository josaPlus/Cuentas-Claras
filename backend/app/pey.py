"""Cliente de la API de Pey (CoDi). Docs: https://docs.pey.mx · openapi: /openapi.json

- POST /codi/qr → 201 {id (IDC Banxico), qrString, qrImage}
- POST /codi/pn → 200 {transactionId, codiId}
- Errores: {"error": {"message", "type", "requestId"}}
"""

import logging
import secrets
import unicodedata
from decimal import Decimal

import httpx

from .config import Settings, get_settings

log = logging.getLogger("cuentas_claras.pey")
CONCEPT_MAX = 40


class PeyError(Exception):
    def __init__(self, status: int | None, type_: str, message: str):
        super().__init__(f"[{status} {type_}] {message}")
        self.status = status
        self.type = type_
        self.message = message


def clean_concept(text: str) -> str:
    """Concepto CoDi: ASCII y máximo 40 caracteres."""
    ascii_text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    return " ".join(ascii_text.split())[:CONCEPT_MAX]


class PeyClient:
    def __init__(self, settings: Settings):
        self.settings = settings

    def _body(self, amount: Decimal, concept: str, expiration: int, num_ref: str, metadata: dict):
        body = {
            "amount": float(amount),  # Pey recibe number en MXN
            "concept": clean_concept(concept),
            "expiration": expiration,
            "numRef": num_ref,
            "metadata": metadata,
        }
        if self.settings.pey_bank_account_id:
            body["bankAccountId"] = self.settings.pey_bank_account_id
        return body

    async def _post(self, path: str, body: dict) -> dict:
        url = self.settings.pey_api_base.rstrip("/") + path
        headers = {"Authorization": f"Bearer {self.settings.pey_api_key}"}
        try:
            async with httpx.AsyncClient(timeout=25) as client:
                r = await client.post(url, json=body, headers=headers)
        except httpx.HTTPError as exc:
            raise PeyError(None, "NETWORK_ERROR", str(exc)) from exc
        try:
            data = r.json()
        except ValueError:
            data = {}
        if r.status_code >= 400:
            err = data.get("error") if isinstance(data, dict) else None
            err = err if isinstance(err, dict) else {}
            exc = PeyError(r.status_code, err.get("type", "HTTP_ERROR"), err.get("message", r.text[:300]))
            log.warning("Pey %s falló: %s (requestId=%s)", path, exc, err.get("requestId"))
            raise exc
        return data

    async def create_qr(
        self, amount: Decimal, concept: str, expiration: int, num_ref: str, metadata: dict
    ) -> dict:
        body = self._body(amount, concept, expiration, num_ref, metadata) | {"generateImage": True}
        if self.settings.pey_dry_run:
            idc = "DRY" + secrets.token_hex(4)
            return {"id": idc, "qrString": f'{{"TYP":1,"v":"01","ic":0,"IDC":"{idc}"}}', "qrImage": None}
        return await self._post("/codi/qr", body)

    async def create_pn(
        self, amount: Decimal, phone: str, concept: str, expiration: int, num_ref: str,
        metadata: dict,
    ) -> dict:
        body = self._body(amount, concept, expiration, num_ref, metadata) | {"phoneNumber": phone}
        if self.settings.pey_dry_run:
            return {"transactionId": "DRY" + secrets.token_hex(8), "codiId": "0" * 20}
        return await self._post("/codi/pn", body)


def get_pey() -> PeyClient:
    """Dependencia de FastAPI (se reemplaza en pruebas)."""
    return PeyClient(get_settings())
