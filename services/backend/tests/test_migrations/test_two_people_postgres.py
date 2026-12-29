"""Two people at the same stock, order or batch at once, on PostgreSQL.

SQLite has one writer at a time, so only here can both read before either has
written. Skips without a server; runs with the other PostgreSQL tests.
"""

import os
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from threading import Barrier
from types import SimpleNamespace

import pytest
from sqlalchemy import create_engine, event, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session

import Database.Models as models
import Database.Schemas as schemas
from database import Base
from modules import batch_service, inventory_service, stock_ledger_service

POSTGRES_URL = os.getenv("TEST_POSTGRES_URL")

pytestmark = pytest.mark.skipif(not POSTGRES_URL, reason="set TEST_POSTGRES_URL to a PostgreSQL server")

ROUNDS = 4


@pytest.fixture
def pg_engine():
    admin_url = make_url(POSTGRES_URL)
    name = "hb_two_people_%s" % uuid.uuid4().hex[:10]
    admin = create_engine(admin_url, isolation_level="AUTOCOMMIT")
    with admin.connect() as conn:
        conn.execute(text('CREATE DATABASE "%s"' % name))
    engine = create_engine(admin_url.set(database=name), pool_size=4)
    try:
        Base.metadata.create_all(engine)
        yield engine
    finally:
        engine.dispose()
        with admin.connect() as conn:
            conn.execute(text('DROP DATABASE IF EXISTS "%s" WITH (FORCE)' % name))
        admin.dispose()


def at_once(engine, *jobs):
    """Every job in its own session, none committing before all have begun.

    A short wait before each commit keeps the first one's work open while the
    other reads, which is what two people a moment apart do.
    """
    together = Barrier(len(jobs))

    def run(job):
        with Session(engine) as db:
            event.listen(db, "before_commit", lambda session: session.execute(text("SELECT pg_sleep(0.15)")))
            together.wait(timeout=20)
            try:
                return job(db)
            except Exception as exc:  # noqa: BLE001 - the test looks at what was refused
                db.rollback()
                return exc

    with ThreadPoolExecutor(len(jobs)) as pool:
        return list(pool.map(run, jobs))


def stock_item(db, amount=None, **values):
    item = models.StockItem(**{"name": "Test hop", "category": "hop", "default_unit": "g", **values})
    db.add(item)
    db.flush()
    if amount:
        db.add(models.StockTransaction(stock_item_id=item.id, transaction_type="purchase", quantity=amount, unit="g"))
    return item


def brewed(db, number, hop=100.0):
    recipe = models.Recipes(name="Test ale", is_batch=True, version=1, type="All Grain", brewer="A",
                            batch_size=20.0, boil_size=25.0, boil_time=60, efficiency=70.0)
    db.add(recipe)
    db.flush()
    batch = models.Batches(recipe_id=recipe.id, batch_name="Test ale %d" % number, batch_number=number,
                           batch_size=20.0, brewer="A", brew_date=datetime(2026, 12, 6, tzinfo=timezone.utc))
    db.add(batch)
    db.flush()
    row = models.InventoryHop(name="Test hop", amount=hop, batch_id=batch.id)
    db.add(row)
    db.flush()
    return batch.id, row.id


def on_hand(engine, item_id):
    with Session(engine) as db:
        return stock_ledger_service.get_stock_balance(db, item_id)["current_stock"]


def test_two_batches_take_the_last_100_g(pg_engine):
    with Session(pg_engine) as db:
        item_id = stock_item(db, 100).id
        batches = [brewed(db, number) for number in (1, 2)]
        db.commit()

    def take(batch_id, row_id):
        request = schemas.ConsumeIngredientsRequest(ingredients=[dict(
            inventory_item_id=row_id, inventory_item_type="hop", quantity_used=100, unit="g",
            stock_item_id=item_id)])
        return lambda db: inventory_service.consume_ingredients(db, batch_id, request)

    answers = at_once(pg_engine, *(take(*batch) for batch in batches))
    warned = [answer for answer in answers if answer["ledger_warnings"]]
    assert len(warned) == 1, answers
    assert on_hand(pg_engine, item_id) == -100


def test_the_same_batch_takes_its_hops_once(pg_engine):
    with Session(pg_engine) as db:
        item_id = stock_item(db, 100).id
        batch_id, row_id = brewed(db, 1)
        db.commit()
    request = schemas.ConsumeIngredientsRequest(ingredients=[dict(
        inventory_item_id=row_id, inventory_item_type="hop", quantity_used=100, unit="g", stock_item_id=item_id)])
    answers = at_once(pg_engine, *[lambda db: inventory_service.consume_ingredients(db, batch_id, request)] * 2)
    assert sorted(answer["consumed_count"] for answer in answers) == [0, 1]
    assert on_hand(pg_engine, item_id) == 0


def test_an_adjustment_does_not_put_back_what_was_just_used(pg_engine):
    """100 g; one uses 40 g while another sets it to 80: never 40 g too many or few without a word."""
    for _ in range(ROUNDS):
        with Session(pg_engine) as db:
            item_id = stock_item(db, 100).id
            db.commit()
        use = schemas.UsageTransaction(stock_item_id=item_id, quantity=40, unit="g")
        adjust = schemas.AdjustmentTransaction(
            stock_item_id=item_id, new_quantity=80, unit="g", reason="count", expected_quantity=100)
        _, adjusted = at_once(
            pg_engine,
            lambda db: stock_ledger_service.record_usage(db, use).id,
            lambda db: stock_ledger_service.record_adjustment(db, adjust).id,
        )
        if isinstance(adjusted, Exception):
            assert isinstance(adjusted, stock_ledger_service.StockChangedWhileAdjusting)
            assert "(100 → 60 g)" in adjusted.detail
            assert on_hand(pg_engine, item_id) == 60
        else:
            assert on_hand(pg_engine, item_id) == 40


def product(db):
    shop = models.ScrapingSupplier(name="Test shop", website_url="https://example.com", country_code="SK")
    db.add(shop)
    db.flush()
    row = models.SupplierProduct(supplier_id=shop.id, product_url="https://example.com/1", name="Test hop",
                                 category="hop", price=5, package_size="100g", package_unit="g", product_data={})
    db.add(row)
    db.flush()
    return row.id


def line(db, **values):
    row = models.WantedItem(category="hop", quantity=100, unit="g", status="ordered", **values)
    db.add(row)
    db.flush()
    return row.id


RECEIVE = SimpleNamespace(
    received_quantity=100, unit="g", unit_cost=0.05, create_stock_item=True, stock_item_name=None,
    storage_location=None, lot_number=None, expiry_date=None, manufacture_date=None, notes=None, rest=None,
    price_paid=False)


def receive(item_id):
    return lambda db: stock_ledger_service.receive_order(db, item_id, RECEIVE)


def test_two_people_receive_the_same_line(pg_engine):
    with Session(pg_engine) as db:
        line_id = line(db, custom_name="Test hop")
        db.commit()
    answers = at_once(pg_engine, receive(line_id), receive(line_id))
    refused = [answer for answer in answers if isinstance(answer, Exception)]
    assert [type(answer) for answer in refused] == [stock_ledger_service.WantedItemStateConflict], answers
    with Session(pg_engine) as db:
        assert [row.quantity for row in db.query(models.StockTransaction)] == [100]


def test_two_lines_of_one_product_make_one_stock_item(pg_engine):
    with Session(pg_engine) as db:
        product_id = product(db)
        lines = [line(db, product_id=product_id) for _ in range(2)]
        db.commit()
    answers = at_once(pg_engine, *(receive(line_id) for line_id in lines))
    assert all(isinstance(answer, dict) for answer in answers), answers
    assert len({answer["stock_item_id"] for answer in answers}) == 1
    assert on_hand(pg_engine, answers[0]["stock_item_id"]) == 200


@pytest.mark.parametrize("other", [
    lambda line_id: lambda db: stock_ledger_service.delete_wanted_item(db, line_id),
    lambda line_id: lambda db: stock_ledger_service.update_wanted_item(
        db, line_id, schemas.WantedItemUpdate(status="cancelled")).status,
])
def test_a_line_received_and_deleted_or_cancelled_at_once(pg_engine, other):
    """One of the two is refused: no stock without its order line, none on a cancelled one."""
    for _ in range(ROUNDS):
        with Session(pg_engine) as db:
            line_id = line(db, custom_name="Test hop")
            db.commit()
        received, second = at_once(pg_engine, receive(line_id), other(line_id))
        assert [isinstance(received, Exception), isinstance(second, Exception)].count(True) == 1
        with Session(pg_engine) as db:
            row = db.get(models.WantedItem, line_id)
            bought = db.query(models.StockTransaction).filter_by(order_id=line_id).count()
            assert (row is not None and row.status == "received") == (bought == 1)
            assert db.query(models.StockTransaction).filter_by(order_id=None).count() == 0


def test_two_people_scale_the_same_batch(pg_engine):
    with Session(pg_engine) as db:
        batch_id, row_id = brewed(db, 1, hop=100.0)
        db.commit()

    def scale(db):
        batch = db.get(models.Batches, batch_id)
        assert batch.batch_size
        return batch_service.scale_batch(db, batch, 40).batch_size

    assert at_once(pg_engine, scale, scale) == [40, 40]
    with Session(pg_engine) as db:
        assert db.get(models.InventoryHop, row_id).amount == 200


def test_an_amount_changed_while_the_batch_is_scaled(pg_engine):
    """100 g at 20 L, changed to 150 g while scaled to 40 L: 300 g, or the change is refused."""
    for number in range(1, ROUNDS + 1):
        with Session(pg_engine) as db:
            batch_id, row_id = brewed(db, number, hop=100.0)
            db.commit()

        def loaded(db):
            batch = db.get(models.Batches, batch_id)
            assert [row.amount for row in batch.inventory_hops]
            return batch

        _, changed = at_once(
            pg_engine,
            lambda db: batch_service.scale_batch(db, loaded(db), 40).batch_size,
            lambda db: batch_service.set_ingredient_amount(db, loaded(db), "hops", row_id, 150, {"amount": 100}).id,
        )
        with Session(pg_engine) as db:
            amount = db.get(models.InventoryHop, row_id).amount
        if isinstance(changed, Exception):
            assert isinstance(changed, batch_service.ChangedElsewhere)
            assert amount == 200
        else:
            assert amount == 300
