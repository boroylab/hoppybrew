"""Saves of one batch at the same moment, on PostgreSQL (#212).

SQLite has one writer at a time, so only here can two saves both read the
brew day before either has written it. Skips without a server; runs with the
other PostgreSQL tests.
"""

import os
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from threading import Barrier

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session

import Database.Models as models
from database import Base
from modules import batch_service

POSTGRES_URL = os.getenv("TEST_POSTGRES_URL")

pytestmark = pytest.mark.skipif(not POSTGRES_URL, reason="set TEST_POSTGRES_URL to a PostgreSQL server")

DEVICES = 6


@pytest.fixture
def pg_engine():
    admin_url = make_url(POSTGRES_URL)
    name = "hb_two_devices_%s" % uuid.uuid4().hex[:10]
    admin = create_engine(admin_url, isolation_level="AUTOCOMMIT")
    with admin.connect() as conn:
        conn.execute(text('CREATE DATABASE "%s"' % name))
    engine = create_engine(admin_url.set(database=name), pool_size=DEVICES)
    try:
        Base.metadata.create_all(engine)
        yield engine
    finally:
        engine.dispose()
        with admin.connect() as conn:
            conn.execute(text('DROP DATABASE IF EXISTS "%s" WITH (FORCE)' % name))
        admin.dispose()


def test_every_device_s_tick_is_kept(pg_engine):
    with Session(pg_engine) as db:
        recipe = models.Recipes(name="Pale ale", is_batch=True, version=1, type="All Grain", brewer="A",
                                batch_size=20.0, boil_size=25.0, boil_time=60, efficiency=70.0)
        db.add(recipe)
        db.flush()
        batch = models.Batches(recipe_id=recipe.id, batch_name="Pale ale", batch_number=1, batch_size=20.0,
                               brewer="A", brew_date=datetime(2026, 12, 6, tzinfo=timezone.utc), brew_day_state={})
        db.add(batch)
        db.commit()
        batch_id = batch.id
    together = Barrier(DEVICES)

    def tick(device):
        key = "task%d" % device
        with Session(pg_engine) as db:
            row = db.get(models.Batches, batch_id)
            assert row.brew_day_state == {}
            together.wait(timeout=20)
            batch_service.update_batch(db, row, {
                "brew_day_state": {"init": {key: True}}, "base": {"brew_day_state": {"init": {key: None}}},
            })

    with ThreadPoolExecutor(DEVICES) as pool:
        list(pool.map(tick, range(DEVICES)))
    with Session(pg_engine) as db:
        ticks = db.get(models.Batches, batch_id).brew_day_state["init"]
    assert ticks == {"task%d" % device: True for device in range(DEVICES)}
