"""What a purchase cost in EUR, when the shop charged another currency (#269).

The ledger adds up ``unit_cost`` and ``total_cost``, so both are in EUR. What
was paid stays beside them in ``original_unit_cost`` and
``original_total_cost``, in the purchase's ``currency``, as an order keeps its
``original_cost_gross``.

Until 0116 the price was stored as typed: 500 CZK counted as 500 EUR. That
migration moved those prices to the original columns and left the EUR ones
empty, since it cannot know the rate. ``fill_missing_euros`` looks it up: the
ECB's rate of the day it was bought, never a built-in one.
"""

from __future__ import annotations

import asyncio
import os
import threading
from datetime import date
from decimal import Decimal
from typing import Optional

from sqlalchemy.orm import Session

from Database.Models.stock_ledger import StockTransaction
from logger_config import get_logger
from Services.currency_service import get_currency_service

logger = get_logger(__name__)

CENT = Decimal("0.01")
# The places ``unit_cost`` stores.
UNIT_COST_PLACES = Decimal("0.00000001")


def is_foreign(currency: Optional[str]) -> bool:
    return (currency or "EUR").strip().upper() != "EUR"


def cost_columns(
    unit_cost, total_cost, currency: Optional[str], day: Optional[date]
) -> dict:
    """The four cost columns of a transaction paid in ``currency`` on ``day``.

    A currency there is no rate for leaves the EUR ones empty: an unknown
    price, not a wrong one.
    """
    if not is_foreign(currency):
        return {"unit_cost": unit_cost, "total_cost": total_cost}
    to_eur = get_currency_service().to_eur
    in_eur = [
        None if cost is None else to_eur(cost, currency, on=day)
        for cost in (unit_cost, total_cost)
    ]
    return {
        "unit_cost": None if in_eur[0] is None else in_eur[0].quantize(UNIT_COST_PLACES),
        "total_cost": None if in_eur[1] is None else in_eur[1].quantize(CENT),
        "original_unit_cost": unit_cost,
        "original_total_cost": total_cost,
    }


def use_rate_of_its_day(row: StockTransaction, patient: bool = True) -> bool:
    """Work ``row``'s euros out at the ECB's rate of the day it was bought; no commit.

    False, and nothing changed, when the ECB gives none for that day.
    """
    rate = get_currency_service().rate_on(row.currency, row.transaction_date.date(), patient)
    if rate is None:
        return False
    if row.original_unit_cost is not None:
        row.unit_cost = (Decimal(str(row.original_unit_cost)) * rate).quantize(UNIT_COST_PLACES)
    if row.original_total_cost is not None:
        row.total_cost = (Decimal(str(row.original_total_cost)) * rate).quantize(CENT)
    return True


def fill_missing_euros(db: Session) -> int:
    """Work out the EUR cost of the purchases that have none yet; commit.

    Only where the ECB gives the rate of that day. The others stay as they
    are, with what was paid, and are asked for again at the next start or restore.
    """
    rows = (
        db.query(StockTransaction)
        .filter(
            (
                StockTransaction.unit_cost.is_(None)
                & StockTransaction.original_unit_cost.isnot(None)
            )
            | (
                StockTransaction.total_cost.is_(None)
                & StockTransaction.original_total_cost.isnot(None)
            ),
        )
        .order_by(StockTransaction.id)
        .all()
    )
    filled = 0
    no_answer = set()
    for row in rows:
        if row.currency in no_answer:
            continue
        if not use_rate_of_its_day(row):
            no_answer.add(row.currency)
            continue
        filled += 1
    db.commit()
    if rows:
        logger.info(
            "Purchases in another currency: %d of %d now have their cost in EUR",
            filled, len(rows),
        )
    return filled


def _fill() -> None:
    from database import SessionLocal

    try:
        with SessionLocal() as db:
            fill_missing_euros(db)
    except Exception:
        logger.exception("The cost in EUR of older purchases could not be worked out")


def start_fill() -> Optional["asyncio.Task[None]"]:
    """Fill them in once, beside the app starting; not under ``TESTING=1``."""
    if os.getenv("TESTING") == "1":
        return None
    return asyncio.create_task(asyncio.to_thread(_fill), name="purchase-euros")


def fill_after_restore() -> None:
    """The same for a restored backup, which may be from before 0116. Beside
    the answer: without internet the ECB is waited for."""
    if os.getenv("TESTING") != "1":
        threading.Thread(target=_fill, name="purchase-euros", daemon=True).start()
