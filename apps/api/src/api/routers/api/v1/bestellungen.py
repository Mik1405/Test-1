"""Bestellvorgänge: Excel-Import und Auswertung."""

import asyncio
import io
from collections.abc import AsyncGenerator
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from typing import Annotated

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from db.accessors import bestellung as accessor
from db.engine import get_session_maker
from db.models.bestellung import Bestellung

router = APIRouter()

REQUIRED_COLUMNS = {"bestellnummer", "bestelldatum", "warengruppe", "bestellwert"}

_COLUMN_ALIASES = {
    "bestellnummer": "bestellnummer",
    "bestellnr": "bestellnummer",
    "nummer": "bestellnummer",
    "bestelldatum": "bestelldatum",
    "datum": "bestelldatum",
    "bestelldate": "bestelldatum",
    "warengruppe": "warengruppe",
    "gruppe": "warengruppe",
    "waregroup": "warengruppe",
    "category": "warengruppe",
    "bestellwert": "bestellwert",
    "wert": "bestellwert",
    "betrag": "bestellwert",
    "amount": "bestellwert",
    "menge": "menge",
    "quantity": "menge",
    "lieferant": "lieferant",
    "supplier": "lieferant",
    "vendor": "lieferant",
}


async def _get_session() -> AsyncGenerator[AsyncSession, None]:
    async with get_session_maker()() as session:
        yield session


SessionDep = Annotated[AsyncSession, Depends(_get_session)]


class ImportResult(BaseModel):
    inserted: int
    updated: int


class AuswertungEintrag(BaseModel):
    warengruppe: str
    anzahl: int
    gesamtwert: Decimal


class AuswertungResponse(BaseModel):
    von: date | None = None
    bis: date | None = None
    summe_gesamtwert: Decimal
    summe_anzahl: int
    eintraege: list[AuswertungEintrag]


class BestellungOut(BaseModel):
    bestellnummer: str
    bestelldatum: date
    warengruppe: str
    bestellwert: Decimal
    menge: int | None = None
    lieferant: str | None = None


def _normiere_spaltenname(name: object) -> str:
    return str(name or "").strip().lower().replace(" ", "").replace("_", "").replace("-", "")


def _parse_datum(value: object) -> date:
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    text = str(value or "").strip()
    for fmt in ("%Y-%m-%d", "%d.%m.%Y", "%d/%m/%Y", "%Y/%m/%d"):
        try:
            return datetime.strptime(text, fmt).date()
        except ValueError:
            continue
    raise ValueError(f"ungültiges Datum: {value!r}")


def _parse_dezimal(value: object) -> Decimal:
    if isinstance(value, Decimal):
        return value
    if isinstance(value, (int, float)):
        return Decimal(str(value))
    text = str(value or "").strip().replace("€", "").replace(" ", "")
    if "," in text and "." in text:
        text = text.replace(".", "").replace(",", ".")
    elif "," in text:
        text = text.replace(",", ".")
    try:
        return Decimal(text)
    except InvalidOperation:
        raise ValueError(f"ungültiger Betrag: {value!r}")


def _parse_menge(value: object) -> int | None:
    if value is None or str(value).strip() == "":
        return None
    if isinstance(value, int):
        return value
    try:
        return int(float(str(value).strip()))
    except ValueError:
        raise ValueError(f"ungültige Menge: {value!r}")


def _lies_excel(content: bytes) -> list[Bestellung]:
    import openpyxl

    try:
        workbook = openpyxl.load_workbook(io.BytesIO(content), read_only=True, data_only=True)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Excel-Datei konnte nicht gelesen werden: {exc}")
    sheet = workbook.active
    rows = sheet.iter_rows(values_only=True)
    try:
        header_row = next(rows)
    except StopIteration:
        raise HTTPException(status_code=400, detail="Excel-Datei ist leer")

    spalten_map: dict[int, str] = {}
    for idx, cell in enumerate(header_row):
        norm = _normiere_spaltenname(cell)
        if norm in _COLUMN_ALIASES:
            spalten_map[idx] = _COLUMN_ALIASES[norm]

    gefundene = set(spalten_map.values())
    fehlend = REQUIRED_COLUMNS - gefundene
    if fehlend:
        raise HTTPException(
            status_code=400,
            detail=f"Fehlende Spalten: {', '.join(sorted(fehlend))}. Gefunden: {sorted(gefundene)}",
        )

    bestellungen: list[Bestellung] = []
    for row_num, row in enumerate(rows, start=2):
        if all(cell is None or str(cell).strip() == "" for cell in row):
            continue
        record: dict[str, object] = {}
        for idx, feld in spalten_map.items():
            if idx < len(row):
                record[feld] = row[idx]
        try:
            bestellungen.append(
                Bestellung(
                    bestellnummer=str(record["bestellnummer"]).strip(),
                    bestelldatum=_parse_datum(record["bestelldatum"]),
                    warengruppe=str(record["warengruppe"]).strip(),
                    bestellwert=_parse_dezimal(record["bestellwert"]),
                    menge=_parse_menge(record.get("menge")),
                    lieferant=(str(record["lieferant"]).strip() if record.get("lieferant") else None),
                )
            )
        except (ValueError, KeyError) as exc:
            raise HTTPException(status_code=400, detail=f"Zeile {row_num}: {exc}")
    if not bestellungen:
        raise HTTPException(status_code=400, detail="Keine Datenzeilen gefunden")
    return bestellungen


@router.post("/import", operation_id="bestellungen_import", summary="Excel-Bestelldaten importieren (Upsert)")
async def import_bestellungen(
    session: SessionDep,
    datei: Annotated[UploadFile, File()],
) -> ImportResult:
    content = await datei.read()
    bestellungen = await asyncio.to_thread(_lies_excel, content)
    inserted, updated = await accessor.upsert_bestellungen(session, bestellungen)
    return ImportResult(inserted=inserted, updated=updated)


@router.get("/auswertung", operation_id="bestellungen_auswertung", summary="Auswertung nach Zeitraum und Warengruppe")
async def get_auswertung(
    session: SessionDep,
    von: Annotated[date | None, None] = None,
    bis: Annotated[date | None, None] = None,
    warengruppe: Annotated[list[str] | None, None] = None,
) -> AuswertungResponse:
    filter_gruppen = warengruppe or []
    eintraege = await accessor.auswertung(session, von=von, bis=bis, warengruppen=filter_gruppen or None)
    summe_wert = sum((e["gesamtwert"] for e in eintraege), Decimal("0"))
    summe_anzahl = sum(e["anzahl"] for e in eintraege)
    return AuswertungResponse(
        von=von,
        bis=bis,
        summe_gesamtwert=summe_wert,
        summe_anzahl=summe_anzahl,
        eintraege=[AuswertungEintrag(**e) for e in eintraege],
    )


@router.get("/warengruppen", operation_id="bestellungen_warengruppen", summary="Liste aller Warengruppen")
async def get_warengruppen(session: SessionDep) -> list[str]:
    return await accessor.warengruppen(session)


@router.get("", operation_id="bestellungen_liste", summary="Bestellvorgänge (Rohdaten)")
async def get_bestellungen(
    session: SessionDep,
    von: Annotated[date | None, None] = None,
    bis: Annotated[date | None, None] = None,
    warengruppe: Annotated[list[str] | None, None] = None,
    limit: Annotated[int, None] = 500,
) -> list[BestellungOut]:
    rows = await accessor.bestellungen_liste(
        session, von=von, bis=bis, warengruppen=warengruppe or None, limit=min(limit, 1000)
    )
    return [BestellungOut.model_validate(row, from_attributes=True) for row in rows]
