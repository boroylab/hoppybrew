"""Where a batch's fermentation stands (``api/endpoints/final_gravity.py``)."""

from datetime import datetime
from typing import Literal, Optional

from pydantic import BaseModel, Field

from Database.Schemas.strict_input import WriteModel


class RightFinalGravity(WriteModel):
    """The final gravity the brewer calls right for this beer."""

    gravity: float = Field(..., ge=0.98, le=1.25, description="E.g. 1.020")


class FermentationState(BaseModel):
    key: Optional[
        Literal[
            "no_reading",
            "working",
            "above_expected",
            "stopped_high",
            "measure_again",
            "end_not_known",
            "finished",
        ]
    ] = Field(
        None,
        description=(
            "Null when something else says it: a cider that can ferment again has "
            "a warning of its own (the batch's finishing.warning)"
        ),
    )
    says: Optional[str] = Field(None, description="Where the beer is, in a sentence")
    warning: bool = Field(False, description="Whether bottling it now is a risk")
    advice: Optional[str] = Field(None, description="What to do about a beer that is stuck")
    gravity: Optional[float] = Field(None, description="The gravity that counts")
    expected_fg: Optional[float] = Field(
        None, description="The FG expected, or the one the brewer called right"
    )
    right_fg: Optional[float] = Field(
        None, description="The final gravity the brewer called right for this beer"
    )
    can_be_right: bool = Field(
        False, description="Whether the brewer can say that this gravity is right"
    )
    co2_to_come: Optional[float] = Field(
        None, description="The most CO2 its own sugar can still make, in volumes"
    )
    measure_again_at: Optional[datetime] = Field(
        None, description="From when another reading says something"
    )
