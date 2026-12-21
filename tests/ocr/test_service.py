"""Tests for garoca.ocr.service with a fake Anthropic client and an in-memory DuckDB.

No real API calls: the client is a fake and settings are stubbed, so no .env is needed.
"""

import uuid
from types import SimpleNamespace

import duckdb
import pytest

from garoca.config import ROOT
from garoca.ocr import client as ocr_client
from garoca.ocr import service
from garoca.ocr.prompts import build_user_prompt
from garoca.ocr.schema import ExtractedReceiptData

CONF_KEYS = ["station_name", "station_address", "receipt_date", "fuel_type",
             "volume_liters", "price_per_liter", "total_amount"]

GOOD = ExtractedReceiptData.model_validate({
    "station_name": "Aral",
    "station_address": None,
    "receipt_date": "2026-03-04",
    "receipt_date_raw": "04.03.26",
    "country_code": "DE",
    "fuel_type": "Diesel",
    "volume_liters": 40.5,
    "price_per_liter": 1.759,
    "total_amount": 71.24,
    "currency": None,
    "field_confidence": {k: 0.9 for k in CONF_KEYS},
})


class FakeClient:
    """Stands in for anthropic.Anthropic: returns the queued stop reasons in order."""

    def __init__(self, *stop_reasons: str, parsed=GOOD):
        self.stop_reasons = list(stop_reasons)
        self.parsed = parsed
        self.calls: list[dict] = []
        self.messages = self

    def parse(self, **kwargs):
        self.calls.append(kwargs)
        return SimpleNamespace(stop_reason=self.stop_reasons.pop(0), parsed_output=self.parsed)


@pytest.fixture(autouse=True)
def fake_settings(monkeypatch):
    monkeypatch.setattr(
        ocr_client, "get_settings", lambda: SimpleNamespace(claude_model_id="test-model")
    )


@pytest.fixture
def conn():
    c = duckdb.connect()  # in-memory
    c.execute((ROOT / "src/garoca/db/schema.sql").read_text())
    yield c
    c.close()


def add_receipt(conn, image_path="pyproject.toml", status="uploaded") -> uuid.UUID:
    """Insert a receipt; any readable repo file works as the image, the fake ignores the bytes."""
    pid = conn.execute(
        "INSERT INTO app.profiles (name, email, password_hash, color) "
        "VALUES ('t', ?, 'x', '#000') RETURNING id",
        [f"{uuid.uuid4()}@example.com"],
    ).fetchone()[0]
    vid = conn.execute(
        "INSERT INTO app.vehicles (profile_id, make, model, year) "
        "VALUES (?, 'VW', 'Golf', 2018) RETURNING id",
        [pid],
    ).fetchone()[0]
    rid = uuid.uuid4()
    conn.execute(
        "INSERT INTO app.receipts (id, profile_id, vehicle_id, created_at, updated_at, image_path, status) "
        "VALUES (?, ?, ?, now(), now(), ?, ?)",
        [rid, pid, vid, image_path, status],
    )
    return rid


def get_row(conn, rid):
    return conn.execute(
        "SELECT status, error_message, station_name, receipt_date, total_amount, currency, "
        "field_confidence->>'$.fuel_type', raw_llm_response->>'$.country_code' "
        "FROM app.receipts WHERE id = ?",
        [rid],
    ).fetchone()


def test_success_sets_needs_review_and_fills_columns(conn):
    rid = add_receipt(conn)
    fake = FakeClient("end_turn")

    service.process_receipt(conn, rid, client=fake)

    status, error, station, rdate, total, currency, conf, country = get_row(conn, rid)
    assert status == "needs_review"
    assert error is None
    assert station == "Aral"
    assert str(rdate) == "2026-03-04"
    assert float(total) == 71.24
    assert currency == "EUR"  # model returned None -> column default kept
    assert conf == "0.9"
    assert country == "DE"  # extra fields survive in raw_llm_response


def test_request_shape(conn):
    rid = add_receipt(conn)
    fake = FakeClient("end_turn")

    service.process_receipt(conn, rid, client=fake)

    (call,) = fake.calls
    assert call["model"] == "test-model"
    assert call["output_format"] is ExtractedReceiptData
    assert call["system"]
    content = call["messages"][0]["content"]
    assert content[0]["type"] == "image"
    assert content[1]["type"] == "text"


@pytest.mark.parametrize("stop_reason", ["refusal", "max_tokens"])
def test_abnormal_stop_sets_failed(conn, stop_reason):
    rid = add_receipt(conn)

    service.process_receipt(conn, rid, client=FakeClient(stop_reason))

    status, error, station, *_ = get_row(conn, rid)
    assert status == "failed"
    assert stop_reason in error
    assert station is None


def test_missing_structured_output_sets_failed(conn):
    rid = add_receipt(conn)

    service.process_receipt(conn, rid, client=FakeClient("end_turn", parsed=None))

    status, error, *_ = get_row(conn, rid)
    assert status == "failed"
    assert "no structured output" in error


def test_missing_image_file_sets_failed(conn):
    rid = add_receipt(conn, image_path="data/receipts/does_not_exist.JPG")
    fake = FakeClient("end_turn")

    service.process_receipt(conn, rid, client=fake)

    status, error, *_ = get_row(conn, rid)
    assert status == "failed"
    assert error.startswith("FileNotFoundError")
    assert fake.calls == []  # never reached the API


def test_unknown_receipt_raises(conn):
    with pytest.raises(LookupError):
        service.process_receipt(conn, uuid.uuid4(), client=FakeClient())


def test_process_uploaded_only_touches_uploaded(conn):
    first = add_receipt(conn)
    second = add_receipt(conn)
    done = add_receipt(conn, status="needs_review")

    count = service.process_uploaded(conn, client=FakeClient("end_turn", "refusal"))

    assert count == 2
    statuses = {get_row(conn, r)[0] for r in (first, second)}
    assert statuses == {"needs_review", "failed"}
    assert get_row(conn, done)[0] == "needs_review"


def test_user_prompt_country_hint():
    assert "DE" not in build_user_prompt()
    assert "DE" in build_user_prompt("DE")
