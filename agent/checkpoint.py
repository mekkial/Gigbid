"""Durable async checkpointer: Postgres when DATABASE_URL is reachable (C6), SQLite file otherwise."""
from __future__ import annotations

import os


async def make_checkpointer(url: str | None = None, sqlite_path: str = ".local/checkpoints.sqlite"):
    url = os.environ.get("DATABASE_URL", "") if url is None else url
    if url.startswith("postgres"):
        pool = None
        try:
            from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
            from psycopg.rows import dict_row

            from psycopg_pool import AsyncConnectionPool

            # a pool that validates connections before use: a single long-lived connection to a serverless database (Neon)
            # is closed by the server when idle, and every later checkpoint read then fails with "the connection is closed"
            pool = AsyncConnectionPool(url, min_size=1, max_size=4, open=False, max_idle=120, check=AsyncConnectionPool.check_connection,
                                       kwargs={"autocommit": True, "row_factory": dict_row, "prepare_threshold": 0, "connect_timeout": 5})
            await pool.open(wait=True, timeout=10)
            cp = AsyncPostgresSaver(pool)
            await cp.setup()
            return cp
        except Exception:  # noqa: BLE001
            if pool is not None:
                await pool.close()   # otherwise the pool keeps reconnecting in the background after we fall back to SQLite
    import aiosqlite
    from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver

    os.makedirs(os.path.dirname(sqlite_path) or ".", exist_ok=True)
    cp = AsyncSqliteSaver(await aiosqlite.connect(sqlite_path))
    await cp.setup()
    return cp
