"""Output schema for receipt extraction, sent to Claude as the structured-output format.

Rules that concern a single field go in its Field(description=...); task-wide rules go in prompts.py.
"""

from datetime import date

from pydantic import BaseModel, Field


class FieldConfidence(BaseModel):
    station_name: float
    station_address: float
    receipt_date: float
    fuel_type: float
    volume_liters: float
    price_per_liter: float
    total_amount: float


class ExtractedReceiptData(BaseModel):
    station_name: str | None
    station_address: str | None = Field(description="Full street address as printed")
    receipt_date: date | None
    receipt_date_raw: str | None = Field(
        description="The date exactly as printed, e.g. '02/25/2026'"
    )
    country_code: str | None = Field(
        description="ISO 3166-1 alpha-2 country of the station, inferred from address/currency/language"
    )
    fuel_type: str | None = Field(
        description="e.g. 'Super E10', 'Diesel', 'Super Plus', 'Super', 'LPG'"
    )
    volume_liters: float | None
    price_per_liter: float | None
    total_amount: float | None = Field(description="Amount paid for the fuel only")
    currency: str | None = Field(description="ISO 4217 code, e.g. 'EUR'")
    field_confidence: FieldConfidence = Field(description="0.0-1.0 per field")
