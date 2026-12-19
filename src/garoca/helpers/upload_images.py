import uuid
from pathlib import Path

import duckdb

# TODO: remove internal call so that upload can be called outside this file
def upload(conn: duckdb.DuckDBPyConnection):

    # FK prerequisites: reuse or create a test profile + vehicle
    conn.execute("USE app")

    profile_id = conn.execute(
        """INSERT INTO profiles (name, email, password_hash, color)
        VALUES ('Test', 'test@example.com', 'x', '#ff0000')
        ON CONFLICT (email) DO UPDATE SET name = excluded.name
        RETURNING id"""
    ).fetchone()[0]

    vehicle_id = conn.execute(
        "INSERT INTO vehicles (profile_id, make, model, year) VALUES (?, 'VW', 'Golf', 2018) RETURNING id",
        [profile_id],
    ).fetchone()[0]

    # get the path of all images in data/receipts/ and insert them into the receipts table
    receipts = Path("data/receipts").rglob("*.JPG")
    receipt_paths_list = [path.__str__() for path in receipts]
    print(receipt_paths_list)
    # print number of found images
    print(f"Found {len(receipt_paths_list)} images in data/receipts/")

    image_path = Path("data/receipts/example_1/IMG_1965(2).JPG")

    for receipt_path in receipt_paths_list:
        conn.execute(
            """INSERT INTO receipts (id, profile_id, vehicle_id, created_at, updated_at,
                                    image_path, status)
            VALUES (?, ?, ?, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP, ?, 'uploaded')""",
            [uuid.uuid4(), profile_id, vehicle_id, receipt_path],
        )
    conn.close()

if __name__== "__main__":
    ROOT_DIR = Path(__file__).resolve().parent.parent.parent.parent
    db_path = ROOT_DIR / "data" / "garoca.db"
    upload(duckdb.connect(db_path, read_only=False))
