"""Applies sql/*.sql in order and (re)creates the database logins. Idempotent.

Runs as the database admin (MIGRATE_DATABASE_URL), e.g. from the Helm hook job.
Env: APP_DB_PASSWORD (login bank_app, used by the services)
     PIP_DB_PASSWORD (login plainid_pip, read-only on schema pip, for PlainID's PIP)
"""
import os
import pathlib
import sys
import time

import psycopg
from psycopg import sql

SQL_DIR = pathlib.Path(os.environ.get("SQL_DIR", pathlib.Path(__file__).resolve().parent.parent / "sql"))


def connect(dsn: str, attempts: int = 60) -> psycopg.Connection:
    for i in range(attempts):
        try:
            return psycopg.connect(dsn, autocommit=True)
        except psycopg.OperationalError as e:
            print(f"waiting for database ({i + 1}/{attempts}): {e}".strip(), flush=True)
            time.sleep(3)
    sys.exit("database never became reachable")


def ensure_login(cur, role: str, password: str) -> None:
    cur.execute("SELECT 1 FROM pg_roles WHERE rolname = %s", (role,))
    verb = "ALTER" if cur.fetchone() else "CREATE"
    cur.execute(sql.SQL(f"{verb} ROLE {{}} LOGIN PASSWORD {{}}").format(sql.Identifier(role), sql.Literal(password)))


def main() -> None:
    dsn = os.environ["MIGRATE_DATABASE_URL"]
    with connect(dsn) as conn, conn.cursor() as cur:
        for f in sorted(SQL_DIR.glob("*.sql")):
            print(f"applying {f.name}", flush=True)
            cur.execute(f.read_text())

        ensure_login(cur, "bank_app", os.environ["APP_DB_PASSWORD"])
        cur.execute("""
            GRANT USAGE ON SCHEMA bank TO bank_app;
            GRANT SELECT, INSERT, UPDATE ON ALL TABLES IN SCHEMA bank TO bank_app;
            GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA bank TO bank_app;
        """)
        if os.environ.get("PIP_DB_PASSWORD"):
            ensure_login(cur, "plainid_pip", os.environ["PIP_DB_PASSWORD"])
            cur.execute("""
                GRANT USAGE ON SCHEMA pip TO plainid_pip;
                GRANT SELECT ON ALL TABLES IN SCHEMA pip TO plainid_pip;
                REVOKE ALL ON SCHEMA bank FROM plainid_pip;
            """)
        print("migrations complete", flush=True)


if __name__ == "__main__":
    main()
