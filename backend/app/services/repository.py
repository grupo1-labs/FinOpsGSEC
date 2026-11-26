"""Database queries for spend, budgets, audit and aggregates."""
from __future__ import annotations

from datetime import datetime, timedelta
from decimal import Decimal

from sqlalchemy import delete, func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from ..catalog import get_catalog
from ..constants import RESERVATION_TTL_SECONDS
from ..models import AuditRecord, Budget, BudgetReservation
from . import timeutil


async def lock_budget(session: AsyncSession, consumer: str) -> None:
    """Serialise budget admission per consumer until the transaction ends: a Postgres advisory lock,
    so it also holds across processes. Commit soon after; the provider call runs without it."""
    await session.execute(
        text("SELECT pg_advisory_xact_lock(hashtext(:key))"), {"key": f"budget:{consumer}"}
    )


async def budget_in_use(session: AsyncSession, consumer: str) -> Decimal:
    """What the admission check counts as spent this month: the recorded charges plus the live
    reservations of requests still running. Exact (NUMERIC)."""
    since = timeutil.month_start()
    charged = await session.execute(
        select(func.coalesce(func.sum(AuditRecord.budget_charge), 0)).where(
            AuditRecord.consumer == consumer,
            AuditRecord.timestamp_started >= since,
            AuditRecord.budget_charge.is_not(None),
        )
    )
    live_since = timeutil.now_utc() - timedelta(seconds=RESERVATION_TTL_SECONDS)
    reserved = await session.execute(
        select(func.coalesce(func.sum(BudgetReservation.amount), 0)).where(
            BudgetReservation.consumer == consumer,
            BudgetReservation.created_at >= live_since,
        )
    )
    return Decimal(charged.scalar_one()) + Decimal(reserved.scalar_one())


async def reserve_budget(session: AsyncSession, consumer: str, amount: Decimal) -> str:
    reservation = BudgetReservation(consumer=consumer, amount=amount, created_at=timeutil.now_utc())
    session.add(reservation)
    await session.flush()
    return reservation.id


async def release_budget(session: AsyncSession, reservation_id: str) -> None:
    await session.execute(delete(BudgetReservation).where(BudgetReservation.id == reservation_id))


async def get_or_create_budget(session: AsyncSession, consumer: str) -> Budget:
    budget = await session.get(Budget, consumer)
    if budget is not None:
        return budget
    cfg = get_catalog().budget(consumer)
    budget = Budget(
        consumer=consumer,
        budget=Decimal(str(cfg.budget)) if cfg else Decimal("10"),
        warning_threshold=cfg.warning_threshold if cfg else 0.8,
        currency="USD",
    )
    session.add(budget)
    await session.flush()
    return budget


async def current_spend(
    session: AsyncSession, consumer: str, since: datetime | None = None
) -> float:
    """Sum of budget_charge for a consumer since period start (default month)."""
    since = since or timeutil.month_start()
    stmt = select(func.coalesce(func.sum(AuditRecord.budget_charge), 0)).where(
        AuditRecord.consumer == consumer,
        AuditRecord.timestamp_started >= since,
        AuditRecord.budget_charge.is_not(None),
    )
    result = await session.execute(stmt)
    value = result.scalar_one()
    return float(value or 0)


async def total_spend(
    session: AsyncSession, consumers: list[str], since: datetime | None = None
) -> float:
    since = since or timeutil.month_start()
    stmt = select(func.coalesce(func.sum(AuditRecord.budget_charge), 0)).where(
        AuditRecord.consumer.in_(consumers),
        AuditRecord.timestamp_started >= since,
        AuditRecord.budget_charge.is_not(None),
    )
    result = await session.execute(stmt)
    return float(result.scalar_one() or 0)
