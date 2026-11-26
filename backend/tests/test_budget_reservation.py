"""Budget admission is atomic: concurrent requests cannot overspend, and money is compared exactly.

Each admitted request reserves its estimated charge under a per-consumer lock; the reservation counts as
spent until the request finishes, and is then replaced by the real charge in its audit record.
"""
import asyncio
import dataclasses
from datetime import timedelta
from decimal import Decimal

import pytest
from sqlalchemy import select

from app.catalog import get_catalog
from app.constants import RESERVATION_TTL_SECONDS
from app.models import AuditRecord, Budget, BudgetReservation
from app.services import budget, cost, providers, repository, semantic_cache, timeutil

from .conftest import HEADERS, TestSession

pytestmark = pytest.mark.asyncio

CONSUMER = "equipo-marketing"


def _ask(text: str) -> dict:
    return {"model": "auto", "messages": [{"role": "user", "content": text}]}


@pytest.fixture
def no_cache(monkeypatch):
    """The two concurrent prompts are the same request; without this the second is a free cache hit."""

    async def _miss(*args, **kwargs):
        return None

    monkeypatch.setattr(semantic_cache, "lookup", _miss)


async def _reservations() -> list[BudgetReservation]:
    async with TestSession() as s:
        return list((await s.execute(select(BudgetReservation))).scalars())


async def _audits() -> list[AuditRecord]:
    async with TestSession() as s:
        return list((await s.execute(select(AuditRecord))).scalars())


async def _set_budget(amount: Decimal) -> None:
    async with TestSession() as s:
        row = await s.get(Budget, CONSUMER)
        if row is None:
            s.add(Budget(consumer=CONSUMER, budget=amount))
        else:
            row.budget = amount
        await s.commit()


async def _clear_audits() -> None:
    async with TestSession() as s:
        await s.execute(AuditRecord.__table__.delete())
        await s.commit()


async def test_two_concurrent_requests_cannot_both_pass_a_budget_that_fits_one(
    client, mock_providers, no_cache, monkeypatch
):
    # The estimated charge of this request, from a first run with the default budget.
    first = await client.post("/v1/chat/completions", headers=HEADERS["marketing"], json=_ask("hola"))
    assert first.status_code == 200
    (audit,) = await _audits()
    estimate = audit.estimated_budget_charge
    assert estimate and estimate > 0
    await _clear_audits()
    await _set_budget(estimate * Decimal("1.5"))  # room for one request, not two

    # A slow provider: without the reservation, both requests read a spend of 0 and both pass.
    fast = providers.call_backend

    async def slow(*args, **kwargs):
        await asyncio.sleep(0.3)
        return await fast(*args, **kwargs)

    monkeypatch.setattr(providers, "call_backend", slow)
    responses = await asyncio.gather(
        *(client.post("/v1/chat/completions", headers=HEADERS["marketing"], json=_ask("hola")) for _ in range(2))
    )

    assert sorted(r.status_code for r in responses) == [200, 429]
    statuses = sorted(a.status for a in await _audits())
    assert statuses == ["blocked", "completed"]
    assert await _reservations() == []


async def test_the_reservation_is_given_back_however_the_request_ends(
    client, mock_providers, monkeypatch
):
    ok = await client.post("/v1/chat/completions", headers=HEADERS["marketing"], json=_ask("hola"))
    assert ok.status_code == 200
    assert await _reservations() == []

    cached = await client.post("/v1/chat/completions", headers=HEADERS["marketing"], json=_ask("hola"))
    assert cached.status_code == 200
    assert await _reservations() == []

    async def broken(*args, **kwargs):
        raise providers.ProviderError("down")

    monkeypatch.setattr(providers, "call_backend", broken)
    failed = await client.post("/v1/chat/completions", headers=HEADERS["marketing"], json=_ask("otra cosa"))
    assert failed.status_code == 502
    assert await _reservations() == []

    streamed = await client.post(
        "/v1/chat/completions", headers=HEADERS["marketing"], json={**_ask("y otra más"), "stream": True}
    )
    assert streamed.status_code == 200
    assert await _reservations() == []


async def test_live_reservations_count_and_stale_ones_do_not(session):
    now = timeutil.now_utc()
    stale = now - timedelta(seconds=RESERVATION_TTL_SECONDS + 60)
    session.add(BudgetReservation(consumer=CONSUMER, amount=Decimal("0.5"), created_at=now))
    session.add(BudgetReservation(consumer=CONSUMER, amount=Decimal("0.4"), created_at=stale))
    session.add(BudgetReservation(consumer="equipo-producto", amount=Decimal("0.3"), created_at=now))
    await session.commit()

    assert await repository.budget_in_use(session, CONSUMER) == Decimal("0.5")


async def test_the_budget_check_compares_money_exactly():
    # 0.2 spent, a 0.3 budget and a request of exactly 0.1: it fits. In floats, 0.2 + 0.1 > 0.3.
    model = dataclasses.replace(
        get_catalog().model_for_route("misc", "low"),
        input_price_per_1m_tokens=1.0,
        output_price_per_1m_tokens=1.0,
    )
    assert 0.2 + cost.model_cost(100_000, 0, 1.0, 1.0) > 0.3
    decision = budget.evaluate(
        get_catalog(),
        baseline=model,
        required_capabilities=["text"],
        estimated_prompt_tokens=100_000,
        estimated_output_tokens=0,
        current_spend=Decimal("0.2"),
        budget_limit=Decimal("0.3"),
    )
    assert decision.action != "blocked"
    assert decision.estimated_budget_charge == Decimal("0.1")
