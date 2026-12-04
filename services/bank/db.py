from contextlib import contextmanager
from typing import Any

from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

from .settings import settings

_pool: ConnectionPool | None = None


def pool() -> ConnectionPool:
    global _pool
    if _pool is None:
        _pool = ConnectionPool(settings.db_dsn, min_size=1, max_size=8, open=True,
                               kwargs={"row_factory": dict_row, "options": "-c search_path=bank"})
    return _pool


@contextmanager
def conn():
    with pool().connection() as c:
        yield c


def fetch_all(sql: str, params: Any = None) -> list[dict]:
    with conn() as c:
        return c.execute(sql, params).fetchall()


def fetch_one(sql: str, params: Any = None) -> dict | None:
    with conn() as c:
        return c.execute(sql, params).fetchone()


def execute(sql: str, params: Any = None) -> dict | None:
    with conn() as c:
        cur = c.execute(sql, params)
        return cur.fetchone() if cur.description else None
