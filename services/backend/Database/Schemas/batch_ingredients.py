# services/backend/Database/Schemas/batch_ingredients.py

from pydantic import BaseModel, ConfigDict, Field
from typing import Literal, Optional
from datetime import datetime
from Database.Schemas.strict_input import (
    RequiredNonNegative,
    WriteModel,
)


class BatchIngredientBase(WriteModel):
    """Base schema for batch ingredient"""

    batch_id: int
    inventory_item_id: int
    inventory_item_type: str  # 'hop', 'fermentable', 'yeast', 'misc'
    quantity_used: RequiredNonNegative
    unit: str


class BatchIngredientCreate(BatchIngredientBase):
    """Schema for creating a batch ingredient"""


class BatchIngredient(BatchIngredientBase):
    """Schema for batch ingredient with ID"""

    id: int
    created_at: datetime

    model_config = ConfigDict(from_attributes=True, extra="ignore")


class InventoryTransactionBase(BaseModel):
    """Base schema for inventory transaction"""

    inventory_item_id: int
    inventory_item_type: str  # 'hop', 'fermentable', 'yeast', 'misc'
    transaction_type: str  # 'addition', 'consumption', 'adjustment'
    quantity_change: float
    quantity_before: float
    quantity_after: float
    unit: str
    reference_type: Optional[str] = None
    reference_id: Optional[int] = None
    notes: Optional[str] = None


class InventoryTransactionCreate(InventoryTransactionBase):
    """Schema for creating an inventory transaction"""


class InventoryTransaction(InventoryTransactionBase):
    """Schema for inventory transaction with ID"""

    id: int
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class ConsumeIngredientLine(BatchIngredientBase):
    """One line of ``POST /batches/{batch_id}/consume-ingredients``.

    The batch is the one in the path. ``batch_id`` is optional here and kept
    only so existing clients that send it still validate; a value that differs
    from the path id is refused with 422 (#523) instead of being ignored.

    ``stock_item_id`` is the stock item to take it from, as the person saw or
    picked it in the list. Left out, it is found by the batch's links and then
    by name (``inventory_service.StockBook.find``).
    """

    batch_id: Optional[int] = None
    inventory_item_type: Literal["hop", "fermentable", "yeast", "misc"]
    stock_item_id: Optional[int] = None


class ConsumeIngredientsRequest(WriteModel):
    """Request schema for consuming ingredients for a batch"""

    ingredients: list[ConsumeIngredientLine]


class ReturnIngredientLine(WriteModel):
    """One of the batch's ingredients to put back into stock."""

    inventory_item_type: Literal["hop", "fermentable", "yeast", "misc"]
    inventory_item_id: int


class ReturnIngredientsRequest(WriteModel):
    """Undo ``consume-ingredients`` for these lines."""

    ingredients: list[ReturnIngredientLine]


class TakenAmountLine(ReturnIngredientLine):
    """How much one of the batch's ingredients should have taken in all.

    ``unit`` is the one it was taken in (``BatchStockTaken.unit``).
    """

    quantity_used: float = Field(gt=0, allow_inf_nan=False)
    unit: str


class ChangeTakenRequest(WriteModel):
    """Take the rest, or put the extra back, of lines taken before (#242)."""

    ingredients: list[TakenAmountLine]


class BatchStockTaken(BaseModel):
    """What was taken for one of a batch's ingredients."""

    quantity: float
    unit: Optional[str] = None
    # What the batch asks for now, in ``unit``, when that is another amount
    # than was taken: the batch was scaled or the row edited since (#242).
    wanted: Optional[float] = None
    # Several, when it came from several. None when the use was recorded with
    # no stock item to take it from.
    stock_item_name: Optional[str] = None


class BatchStockByHand(BaseModel):
    """What was recorded for the batch on the stock pages, not by its list (#408)."""

    quantity: float
    unit: str


class BatchStockItem(BaseModel):
    """The stock item an ingredient would be taken from."""

    id: int
    name: str
    unit: str
    on_hand: float  # of this item, in ``unit``


class BatchStockAlso(BatchStockItem):
    """Another stock item of the same ingredient, for what the first is short of."""

    each: float  # how many of the first item's unit one of its own is


class BatchStockOther(BaseModel):
    """Another batch not brewed yet that needs the same stock (#381)."""

    batch_id: int
    batch_name: str
    batch_number: Optional[int] = None
    quantity: float
    unit: str


class BatchStockLine(BaseModel):
    """One of a batch's ingredients with its stock.

    ``unit`` is what ``amount`` is in, ``None`` when the row does not say (a
    misc that lost its unit, a yeast in BeerXML's kilograms).
    ``on_hand`` is counted as the recipe counts the ingredient: kilograms for
    a fermentable, grams for a hop, a misc in its own ``unit`` (grams without
    one), a yeast as its stock is counted. Stock that cannot be counted so
    (millilitres of a malt) is in ``on_hand_unit``, which is ``None`` otherwise.
    ``stock_item`` is what a brew takes it from, and ``matched_by`` why: the
    brewer said so for the batch, the shop's product linked for it, the
    recipe's link, or the name. What it holds too little of comes from
    ``also``, in that order (#342).
    ``suggestions`` may be the same under another name (#250). The batch takes
    from one only when the brewer says so (``PATCH .../ingredient-stock``).
    ``by_hand`` has left the stock too, for this ingredient of this batch.
    ``needed_by`` are the other batches after the same stock, while there is not
    enough of it for all of them.
    """

    inventory_item_type: Literal["hop", "fermentable", "yeast", "misc"]
    inventory_item_id: int
    name: Optional[str] = None
    amount: Optional[float] = None
    unit: Optional[str] = None
    on_hand: float
    on_hand_unit: Optional[str] = None
    stock_item: Optional[BatchStockItem] = None
    also: list[BatchStockAlso] = []
    matched_by: Optional[Literal["chosen", "product", "recipe", "name"]] = None
    suggestions: list[BatchStockItem] = []
    # "imported": the Brewfather import took it.
    status: Literal["open", "taken", "imported"]
    taken: Optional[BatchStockTaken] = None
    by_hand: Optional[BatchStockByHand] = None
    needed_by: list[BatchStockOther] = []


class BatchLedgerUse(BaseModel):
    """A stock-ledger ``use`` row with the batch on it (#577)."""

    id: int
    stock_item_id: int
    stock_item_name: Optional[str] = None
    quantity: float  # negative: what left the stock item, in ``unit``
    unit: Optional[str] = None
    transaction_date: Optional[datetime] = None
    notes: Optional[str] = None
    created_by: Optional[str] = None


class ConsumptionEntry(BaseModel):
    """One use of an ingredient by a batch, however many records it has (#577).

    ``source`` says where it is recorded: ``"both"`` -- a ``batch_ingredients``
    line and its stock-ledger ``use``; ``"legacy"`` -- a line with no ledger
    row (consumed before #222, or skipped: no stock item, a unit it cannot be
    counted in); ``"ledger"`` -- a ``use`` with the batch on it that is no
    line's. ``quantity_used``/``unit`` are as the line said (for a
    ledger-only entry, the use's own); ``stock_quantity``/``stock_unit`` are
    the ledger row's, in the stock item's unit, negative.
    """

    source: Literal["both", "legacy", "ledger"]
    inventory_item_type: Optional[str] = None
    inventory_item_id: Optional[int] = None
    name: Optional[str] = None
    quantity_used: float
    unit: Optional[str] = None
    consumed_at: Optional[datetime] = None
    batch_ingredient_id: Optional[int] = None
    inventory_transaction_id: Optional[int] = None
    stock_transaction_id: Optional[int] = None
    stock_item_id: Optional[int] = None
    stock_quantity: Optional[float] = None
    stock_unit: Optional[str] = None


class IngredientTrackingResponse(BaseModel):
    """Response schema for ingredient tracking"""

    batch_id: int
    batch_name: str
    consumed_ingredients: list[BatchIngredient]
    transactions: list[InventoryTransaction]
    # #577: the stock ledger's ``use`` rows for the batch, and the merged
    # list -- one entry per use; see ``inventory_service.ingredient_tracking``.
    ledger_transactions: list[BatchLedgerUse] = []
    consumption: list[ConsumptionEntry] = []

    model_config = ConfigDict(from_attributes=True)


class InventoryAvailability(BaseModel):
    """Schema for checking inventory availability

    Two ingredients that are the same stock share it (#268): the second one's
    ``available_quantity`` is what the first leaves.
    """

    inventory_item_id: int
    inventory_item_type: str
    # An imported recipe can have an ingredient without a name.
    name: Optional[str] = None
    available_quantity: float
    required_quantity: float
    unit: str
    # What ``available_quantity`` is counted in when that is not ``unit``: packs
    # of a yeast the recipe weighs. The two cannot be compared then.
    available_unit: Optional[str] = None
    is_available: bool
    warning_level: Optional[str] = None  # 'low_stock', 'out_of_stock', None
    # Stock that may be it under another name (#250); not counted above.
    suggestions: list[BatchStockItem] = []
