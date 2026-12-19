"""Bestellvorgang der Einkaufsabteilung."""

from datetime import date
from decimal import Decimal

from sqlmodel import Field, SQLModel


class Bestellung(SQLModel, table=True):
    __tablename__ = "bestellungen"

    bestellnummer: str = Field(primary_key=True, max_length=100)
    bestelldatum: date = Field(index=True)
    warengruppe: str = Field(index=True, max_length=200)
    bestellwert: Decimal = Field(max_digits=14, decimal_places=2)
    menge: int | None = None
    lieferant: str | None = Field(default=None, max_length=200)
