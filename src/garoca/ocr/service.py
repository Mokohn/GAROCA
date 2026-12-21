"""Run extraction for stored receipts and write the result back to app.receipts.

Success -> status 'needs_review' with the extracted fields filled in.
Any failure -> status 'failed' with error_message set.
"""

import mimetypes
import uuid
from pathlib import Path

import anthropic
import duckdb
from pydantic import ValidationError

from garoca.config import ROOT
from garoca.ocr.client import ExtractionError, extract


def process_receipt(
    conn: duckdb.DuckDBPyConnection,
    receipt_id: uuid.UUID,
    *,
    client: anthropic.Anthropic | None = None,
) -> None:
    """Extract one receipt by id. image_path is stored relative to the repo root."""
    row = conn.execute(
        "SELECT image_path FROM app.receipts WHERE id = ?", [receipt_id]
    ).fetchone()
    if row is None:
        raise LookupError(f"Receipt {receipt_id} not found")
    image_path = ROOT / row[0]

    conn.execute(
        "UPDATE app.receipts SET status = 'processing', updated_at = CURRENT_TIMESTAMP WHERE id = ?",
        [receipt_id],
    )

    try:
        media_type = mimetypes.guess_type(image_path.name)[0] or "image/jpeg"
        data = extract(image_path.read_bytes(), media_type, client=client)
    except (ExtractionError, ValidationError, anthropic.APIError, OSError) as e:
        conn.execute(
            """UPDATE app.receipts
               SET status = 'failed', error_message = ?, updated_at = CURRENT_TIMESTAMP
               WHERE id = ?""",
            [f"{type(e).__name__}: {e}", receipt_id],
        )
        return

    conn.execute(
        """UPDATE app.receipts SET
               status = 'needs_review',
               error_message = NULL,
               raw_llm_response = ?,
               station_name = ?,
               station_address = ?,
               receipt_date = ?,
               fuel_type = ?,
               volume_liters = ?,
               price_per_liter = ?,
               total_amount = ?,
               currency = COALESCE(?, currency),
               field_confidence = ?,
               updated_at = CURRENT_TIMESTAMP
           WHERE id = ?""",
        [
            data.model_dump_json(),
            data.station_name,
            data.station_address,
            data.receipt_date,
            data.fuel_type,
            data.volume_liters,
            data.price_per_liter,
            data.total_amount,
            data.currency,
            data.field_confidence.model_dump_json(),
            receipt_id,
        ],
    )


def process_uploaded(
    conn: duckdb.DuckDBPyConnection, *, client: anthropic.Anthropic | None = None
) -> int:
    """Extract every receipt still in status 'uploaded'. Returns how many were processed."""
    ids = [
        r[0]
        for r in conn.execute(
            "SELECT id FROM app.receipts WHERE status = 'uploaded' ORDER BY created_at"
        ).fetchall()
    ]
    for receipt_id in ids:
        process_receipt(conn, receipt_id, client=client)
    return len(ids)


if __name__ == "__main__":
    # Local testing only: process all uploaded receipts in data/garoca.db.
    # Don't run this while the FastAPI server holds the DB file open.
    from garoca.db.connection import get_connection

    with get_connection() as conn:
        print(f"Processed {process_uploaded(conn)} receipts")
