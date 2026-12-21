import uuid
from pathlib import Path

import duckdb


ROOT_DIR = Path(__file__).resolve().parents[3]   # helpers -> garoca -> src -> repo root

# TODO: remove internal call so that upload can be called outside this file
def upload(conn: duckdb.DuckDBPyConnection):

    # FK prerequisites: reuse or create a test profile + vehicle
    conn.execute("USE app")

    # TODO: remove insert dummy data when testing finished
    profile_id = conn.execute(
        """INSERT INTO profiles (name, email, password_hash, color)
        VALUES ('Test', 'test@example.com', 'x', '#ff0000')
        ON CONFLICT (email) DO UPDATE SET name = excluded.name
        RETURNING id"""
    ).fetchone()[0]

    # TODO: same here
    vehicle_id = conn.execute(
        "INSERT INTO vehicles (profile_id, make, model, year) VALUES (?, 'VW', 'Golf', 2018) RETURNING id",
        [profile_id],
    ).fetchone()[0]

    # get the path of all images in data/receipts/ and insert them into the receipts table
    receipts_dir = ROOT_DIR / "data" / "receipts"
    # relative_to is necessary to make absolute paths relative
    # as_posix inserts forward slashes to make the paths work on windows and linux,
    receipt_paths_list = [p.relative_to(ROOT_DIR).as_posix() for p in receipts_dir.rglob("*.JPG")]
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
    db_path = ROOT_DIR / "data" / "garoca.db"
    upload(duckdb.connect(db_path, read_only=False))
