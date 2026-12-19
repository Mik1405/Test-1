"""Tests for the Excel parsing of the bestellungen import."""

import io
from datetime import date
from decimal import Decimal

import openpyxl
import pytest
from api.routers.api.v1.bestellungen import _lies_excel
from fastapi import HTTPException


def _excel_bytes(rows: list[list[object]]) -> bytes:
    workbook = openpyxl.Workbook()
    sheet = workbook.active
    for row in rows:
        sheet.append(row)
    buffer = io.BytesIO()
    workbook.save(buffer)
    return buffer.getvalue()


def test_parse_standard_layout() -> None:
    content = _excel_bytes(
        [
            ["Bestellnummer", "Bestelldatum", "Warengruppe", "Bestellwert", "Menge", "Lieferant"],
            ["B-1001", "2025-01-15", "Buromaterial", "1.234,56", 3, "Muster GmbH"],
            ["B-1002", "15.02.2025", "IT", 499.99, 1, None],
        ]
    )
    result = _lies_excel(content)
    assert len(result) == 2
    first = result[0]
    assert first.bestellnummer == "B-1001"
    assert first.bestelldatum == date(2025, 1, 15)
    assert first.warengruppe == "Buromaterial"
    assert first.bestellwert == Decimal("1234.56")
    assert first.menge == 3
    assert first.lieferant == "Muster GmbH"
    second = result[1]
    assert second.bestelldatum == date(2025, 2, 15)
    assert second.bestellwert == Decimal("499.99")
    assert second.menge == 1
    assert second.lieferant is None


def test_parse_column_aliases_and_case() -> None:
    content = _excel_bytes(
        [
            ["Bestell-Nr", "Datum", "Gruppe", "Betrag"],
            ["B-1", "2025-03-01", "Service", "250"],
        ]
    )
    result = _lies_excel(content)
    assert result[0].bestellnummer == "B-1"
    assert result[0].warengruppe == "Service"
    assert result[0].bestellwert == Decimal("250")
    assert result[0].menge is None


def test_missing_required_column_rejected() -> None:
    content = _excel_bytes(
        [
            ["Bestellnummer", "Bestelldatum"],
            ["B-1", "2025-01-15"],
        ]
    )
    with pytest.raises(HTTPException) as exc_info:
        _lies_excel(content)
    assert exc_info.value.status_code == 400
    assert "warengruppe" in str(exc_info.value.detail)
    assert "bestellwert" in str(exc_info.value.detail)


def test_invalid_date_rejected() -> None:
    content = _excel_bytes(
        [
            ["Bestellnummer", "Bestelldatum", "Warengruppe", "Bestellwert"],
            ["B-1", "kein-datums", "IT", "10"],
        ]
    )
    with pytest.raises(HTTPException) as exc_info:
        _lies_excel(content)
    assert exc_info.value.status_code == 400
    assert "Zeile 2" in str(exc_info.value.detail)


def test_invalid_amount_rejected() -> None:
    content = _excel_bytes(
        [
            ["Bestellnummer", "Bestelldatum", "Warengruppe", "Bestellwert"],
            ["B-1", "2025-01-15", "IT", "kein-betrag"],
        ]
    )
    with pytest.raises(HTTPException) as exc_info:
        _lies_excel(content)
    assert exc_info.value.status_code == 400


def test_empty_rows_are_skipped() -> None:
    content = _excel_bytes(
        [
            ["Bestellnummer", "Bestelldatum", "Warengruppe", "Bestellwert"],
            ["B-1", "2025-01-15", "IT", "10"],
            [None, None, None, None],
            ["", "", "", ""],
            ["B-2", "2025-01-16", "IT", "20"],
        ]
    )
    result = _lies_excel(content)
    assert len(result) == 2


def test_no_data_rows_rejected() -> None:
    content = _excel_bytes(
        [
            ["Bestellnummer", "Bestelldatum", "Warengruppe", "Bestellwert"],
        ]
    )
    with pytest.raises(HTTPException) as exc_info:
        _lies_excel(content)
    assert exc_info.value.status_code == 400
    assert "Keine Datenzeilen" in str(exc_info.value.detail)


def test_german_number_format() -> None:
    content = _excel_bytes(
        [
            ["Bestellnummer", "Bestelldatum", "Warengruppe", "Bestellwert"],
            ["B-1", "2025-01-15", "IT", "1.234.567,89"],
        ]
    )
    result = _lies_excel(content)
    assert result[0].bestellwert == Decimal("1234567.89")
