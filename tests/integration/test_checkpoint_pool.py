"""Postgres checkpointer: survives the server dropping idle connections (serverless databases do this) and falls back cleanly."""
import asyncio
import os

import psycopg
import pytest

from agent.checkpoint import make_checkpointer

URL = os.environ.get("DATABASE_URL", "postgresql://gigbid:gigbid@localhost:5433/gigbid_test")
CFG = {"configurable": {"thread_id": "pool-test"}}


async def test_checkpointer_recovers_after_the_server_drops_its_connections():
    try:
        admin = psycopg.connect(URL, autocommit=True, connect_timeout=3)
    except psycopg.OperationalError:
        pytest.skip("needs Postgres")
    cp = await make_checkpointer(URL)
    try:
        assert type(cp).__name__ == "AsyncPostgresSaver"
        assert await cp.aget_tuple(CFG) is None
        own = [c.info.backend_pid for c in cp.conn._pool]
        assert own
        for pid in own:
            admin.execute("SELECT pg_terminate_backend(%s)", (pid,))
        assert await cp.aget_tuple(CFG) is None   # raised AdminShutdown / "the connection is closed" with a single connection
    finally:
        admin.close()
        if hasattr(cp.conn, "close"):
            await cp.conn.close()


async def test_unreachable_postgres_falls_back_to_sqlite_without_leaking_a_pool(tmp_path):
    before = {t.get_name() for t in asyncio.all_tasks()}
    cp = await make_checkpointer("postgresql://x:x@127.0.0.1:1/none", sqlite_path=str(tmp_path / "cp.sqlite"))
    try:
        assert type(cp).__name__ == "AsyncSqliteSaver"
        await asyncio.sleep(0)
        assert not [n for n in {t.get_name() for t in asyncio.all_tasks()} - before if "pool" in n]
    finally:
        await cp.conn.close()
