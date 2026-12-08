"""Pub/sub en memoria para SSE: un canal por cuenta (`bill:{id}`) y uno de caja (`caja`).

Vive en el proceso: suficiente para un solo servicio en Render.
"""

import asyncio
import json
from collections import defaultdict
from collections.abc import AsyncIterator

_subscribers: dict[str, set[asyncio.Queue]] = defaultdict(set)


def bill_channel(bill_id: int) -> str:
    return f"bill:{bill_id}"


CAJA = "caja"


def publish(channel: str, event: str, data: dict) -> None:
    for q in list(_subscribers.get(channel, ())):
        try:
            q.put_nowait((event, data))
        except asyncio.QueueFull:
            pass  # cliente lento: se pierde el evento; al reconectar recarga el estado


def publish_bill(bill_id: int, event: str, data: dict | None = None) -> None:
    payload = {"bill_id": bill_id, **(data or {})}
    publish(bill_channel(bill_id), event, payload)
    publish(CAJA, event, payload)


async def stream(channel: str, keepalive: float = 15.0) -> AsyncIterator[str]:
    """Genera texto SSE. Manda un comentario de keepalive para que los proxies no corten."""
    q: asyncio.Queue = asyncio.Queue(maxsize=100)
    _subscribers[channel].add(q)
    try:
        yield "event: ready\ndata: {}\n\n"
        while True:
            try:
                event, data = await asyncio.wait_for(q.get(), timeout=keepalive)
            except TimeoutError:
                yield ": keepalive\n\n"
                continue
            yield f"event: {event}\ndata: {json.dumps(data, default=str)}\n\n"
    finally:
        _subscribers[channel].discard(q)
        if not _subscribers[channel]:
            _subscribers.pop(channel, None)
