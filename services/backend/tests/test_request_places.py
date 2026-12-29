"""Many requests at once get their turn, instead of all waiting for each other.

The app here has the real ``get_db`` and the shape that got stuck: a first query
in one dependency, then a sync endpoint that needs a worker thread, with fewer
connections than requests.
"""

import asyncio
from types import SimpleNamespace

import anyio.to_thread
import httpx
import pytest
from fastapi import Depends, FastAPI
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import QueuePool

import database

THREADS = 4
CONNECTIONS = 3


@pytest.fixture
def small(tmp_path, monkeypatch):
    """A server with 3 connections, 2 places and 4 threads."""
    engine = create_engine(
        f"sqlite:///{tmp_path}/places.db", poolclass=QueuePool, pool_size=CONNECTIONS,
        max_overflow=0, pool_timeout=2, connect_args={"check_same_thread": False},
    )
    maker = sessionmaker(class_=database.RequestSession, bind=engine)
    monkeypatch.delenv("TESTING", raising=False)
    monkeypatch.setattr(database, "_db_manager", SimpleNamespace(engine=engine, SessionLocal=maker))
    monkeypatch.setattr(database, "_places", database.RequestPlaces(2))
    yield engine
    engine.dispose()


def _app() -> FastAPI:
    app = FastAPI()
    app.state.early = asyncio.Event()

    def first(db: Session = Depends(database.get_db)):
        db.execute(text("SELECT 1"))
        return db

    @app.get("/work")
    def work(db: Session = Depends(first)):
        return {"n": db.execute(text("SELECT 7")).scalar_one()}

    @app.get("/broken")
    def broken(db: Session = Depends(first)):
        raise RuntimeError("no")

    @app.get("/long")
    async def long(db: Session = Depends(first)):
        db.close()
        await app.state.early.wait()
        return {}

    return app


def _run(scenario):
    async def main():
        anyio.to_thread.current_default_thread_limiter().total_tokens = THREADS
        app = _app()
        transport = httpx.ASGITransport(app=app, raise_app_exceptions=False)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            return await scenario(app, client)

    return asyncio.run(asyncio.wait_for(main(), 30))


def test_a_rush_is_answered_and_leaves_nothing_behind(small):
    async def rush(app, client):
        return await asyncio.gather(*(client.get("/work") for _ in range(80)))

    answers = _run(rush)
    assert [a.status_code for a in answers] == [200] * 80
    assert small.pool.checkedout() == 0


def test_a_failing_request_gives_its_place_back(small):
    async def fail_then_work(app, client):
        await asyncio.gather(*(client.get("/broken") for _ in range(10)))
        return await client.get("/work")

    assert _run(fail_then_work).status_code == 200
    assert small.pool.checkedout() == 0


def test_a_session_closed_early_does_not_keep_the_place(small):
    async def long_ones_first(app, client):
        long = [asyncio.create_task(client.get("/long")) for _ in range(6)]
        await asyncio.sleep(0.3)
        answer = await client.get("/work")
        app.state.early.set()
        await asyncio.gather(*long)
        return answer

    assert _run(long_ones_first).status_code == 200


def test_waiting_too_long_says_so(small, monkeypatch):
    monkeypatch.setattr(database, "WAIT_SECONDS", 0.2)

    async def no_place(app, client):
        taken = [await database._places.take() for _ in range(2)]
        refused = await client.get("/work")
        for give_back in taken:
            give_back()
        return refused, await client.get("/work")

    refused, after = _run(no_place)
    assert refused.status_code == 503 and refused.headers["retry-after"]
    assert refused.json()["detail"] == "HoppyBrew is busy right now. Nothing was changed. Try again in a moment."
    assert after.status_code == 200


def test_fewer_places_than_connections():
    assert database.REQUESTS_AT_ONCE < database.POOL_SIZE + database.MAX_OVERFLOW
