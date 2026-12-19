"""Writes and reads for the ``bestellungen`` table."""

from datetime import date
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlmodel.ext.asyncio.session import AsyncSession

from db.models.bestellung import Bestellung


async def upsert_bestellungen(session: AsyncSession, rows: list[Bestellung]) -> tuple[int, int]:
    """Insert new bestellungen, update existing ones by bestellnummer.

    Returns (inserted, updated) counts.
    """
    if not rows:
        return (0, 0)
    stmt = insert(Bestellung).values([row.model_dump() for row in rows])
    stmt = stmt.on_conflict_do_update(
        index_elements=["bestellnummer"],
        set_={
            "bestelldatum": stmt.excluded.bestelldatum,
            "warengruppe": stmt.excluded.warengruppe,
            "bestellwert": stmt.excluded.bestellwert,
            "menge": stmt.excluded.menge,
            "lieferant": stmt.excluded.lieferant,
        },
    )
    result = await session.execute(stmt)
    await session.commit()
    return (result.rowcount or 0, len(rows) - (result.rowcount or 0))


async def auswertung(
    session: AsyncSession,
    *,
    von: date | None = None,
    bis: date | None = None,
    warengruppen: list[str] | None = None,
) -> list[dict]:
    """Aggregate bestellungen per warengruppe within the given period."""
    conditions = []
    if von is not None:
        conditions.append(Bestellung.bestelldatum >= von)
    if bis is not None:
        conditions.append(Bestellung.bestelldatum <= bis)
    if warengruppen:
        conditions.append(Bestellung.warengruppe.in_(warengruppen))

    stmt = (
        select(
            Bestellung.warengruppe,
            func.count().label("anzahl"),
            func.sum(Bestellung.bestellwert).label("gesamtwert"),
        )
        .where(*conditions)
        .group_by(Bestellung.warengruppe)
        .order_by(func.sum(Bestellung.bestellwert).desc())
    )
    result = await session.execute(stmt)
    return [
        {"warengruppe": row.warengruppe, "anzahl": row.anzahl, "gesamtwert": row.gesamtwert}
        for row in result.all()
    ]


async def warengruppen(session: AsyncSession) -> list[str]:
    """All distinct warengruppen present in the database."""
    stmt = select(Bestellung.warengruppe).distinct().order_by(Bestellung.warengruppe)
    result = await session.execute(stmt)
    return list(result.scalars().all())


async def bestellungen_liste(
    session: AsyncSession,
    *,
    von: date | None = None,
    bis: date | None = None,
    warengruppen: list[str] | None = None,
    limit: int = 500,
) -> list[Bestellung]:
    """Raw bestellungen rows for the detail view."""
    conditions = []
    if von is not None:
        conditions.append(Bestellung.bestelldatum >= von)
    if bis is not None:
        conditions.append(Bestellung.bestelldatum <= bis)
    if warengruppen:
        conditions.append(Bestellung.warengruppe.in_(warengruppen))
    stmt = select(Bestellung).where(*conditions).order_by(Bestellung.bestelldatum.desc()).limit(limit)
    result = await session.execute(stmt)
    return list(result.scalars().all())
