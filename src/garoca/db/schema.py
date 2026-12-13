from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent.parent.parent
schema_file = ROOT_DIR / "src" / "garoca" / "db" / "schema.sql"


def create_database(con):
    with open(schema_file, "r") as f:
        schema_sql = f.read()
    con.sql(schema_sql)

# TODO: remove this code later, it's only for testing purposes
# create persistent database for testing purposes
if __name__ == "__main__":
    import duckdb

    try:
        con = duckdb.connect(database="data/garoca.db", read_only=False)
        create_database(con)
    except Exception as e:
        print(f"Error occurred while connecting to database: {e}")
        exit(1)
    finally:
        con.close()
