# api/endpoints/homeassistant.py

"""
HomeAssistant Integration Endpoints

This module provides REST API endpoints for HomeAssistant integration,
enabling monitoring of brewing batches through HomeAssistant's REST sensor platform.

Off by default. Set ``HOPPYBREW_HOME_ASSISTANT=true`` to turn them on; until
then every route here is a plain 404 and none appears in the OpenAPI document
(``api/router.py``). With auth on, the sensor still needs a sign-in token in
its ``Authorization: Bearer`` header, and that token expires with the sign-in
(``ACCESS_TOKEN_EXPIRE_MINUTES``, 7 days by default).

Home Assistant does not say where it stands. Add ``?tz=America/New_York`` to the
address, and the age of a batch and the day it is ready go by the brewer's
calendar; without it by UTC, where an evening in America is the next day (#443).
"""

from collections import Counter
from datetime import date, tzinfo

from fastapi import APIRouter, HTTPException, Depends, Query
from sqlalchemy.orm import Session, joinedload
import config
from database import get_db
import Database.Models as models
from typing import List, Dict, Any, Optional
from pydantic import BaseModel
from Database.enums import DEFAULT_BEVERAGE_TYPE
from Database.timestamps import utc_now
from api.endpoints.batch_dates import brewer_zone
from modules.dashboard_summary import brew_day


def require_home_assistant_enabled() -> None:
    """404 unless ``HOPPYBREW_HOME_ASSISTANT`` is on, read per request."""
    if not config.settings.HOME_ASSISTANT_ENABLED:
        raise HTTPException(status_code=404, detail="Not Found")


router = APIRouter(dependencies=[Depends(require_home_assistant_enabled)])

# Constants
UNKNOWN_RECIPE_NAME = "Unknown"


class HomeAssistantBatchSensor(BaseModel):
    """Batch sensor data formatted for HomeAssistant"""

    entity_id: str
    name: str
    state: str
    attributes: Dict[str, Any]
    unit_of_measurement: Optional[str] = None
    device_class: Optional[str] = None
    icon: str = "mdi:beer"


def sensor_zone(
    tz: Optional[str] = Query(
        None,
        max_length=64,
        description="Your time zone, such as America/New_York; defaults to UTC",
    ),
) -> Optional[tzinfo]:
    return brewer_zone(tz)


def _today(zone: Optional[tzinfo]) -> date:
    now = utc_now()
    return (now.astimezone(zone) if zone else now).date()


def batch_age_days_of(batch: "models.Batches", zone: Optional[tzinfo] = None) -> int:
    """Days since the brew day; 0 for one that is still to come."""
    return max((_today(zone) - brew_day(batch.brew_date, zone)).days, 0)


def batch_state(batch: "models.Batches", zone: Optional[tzinfo] = None) -> str:
    """The batch's own phase: what the brewer moved it to, not its age.

    ``complete`` is ``ready``, as it always was here, and so is a conditioning
    batch from its ready-to-drink date on. The others are named as in the app:
    ``planning``, ``brewing``, ``fermenting``, ``conditioning``, ``archived``.
    """
    status = batch.status
    if status in ("conditioning", "packaging"):
        ready = batch.ready_to_drink_date
        return "ready" if ready is not None and ready <= _today(zone) else "conditioning"
    return "ready" if status == "complete" else status


@router.get(
    "/homeassistant/batches",
    response_model=List[HomeAssistantBatchSensor],
    summary="Get all batches as HomeAssistant sensors",
    response_description="List of batches formatted for HomeAssistant REST sensors",
    tags=["homeassistant"],
)
def get_batches_for_homeassistant(
    zone: Optional[tzinfo] = Depends(sensor_zone), db: Session = Depends(get_db)
):
    """
    Returns all batches in a format optimized for HomeAssistant REST sensors.

    This endpoint can be used with HomeAssistant's RESTful sensor platform:

    ```yaml
    sensor:
      - platform: rest
        resource: http://your-hoppybrew-instance:8000/api/homeassistant/batches
        name: "HoppyBrew Batches"
        value_template: "{{ value_json | length }}"
        json_attributes_path: "$[0]"
        json_attributes:
          - name
          - state
          - attributes
    ```
    """
    batches = (
        db.query(models.Batches)
        .options(
            joinedload(models.Batches.recipe),
            joinedload(models.Batches.batch_log),
        )
        .all()
    )

    sensors = []
    for batch in batches:
        batch_age_days = batch_age_days_of(batch, zone)
        state = batch_state(batch, zone)

        # Build attributes
        attributes = {
            "batch_id": batch.id,
            "batch_number": batch.batch_number,
            "batch_size": batch.batch_size,
            "batch_size_unit": "L",
            # What the batch makes: "beer" or "cider" (docs/beverage-types.md).
            "beverage_type": batch.beverage_type or DEFAULT_BEVERAGE_TYPE,
            "brewer": batch.brewer,
            "brew_date": batch.brew_date.isoformat(),
            "created_at": batch.created_at.isoformat(),
            "updated_at": batch.updated_at.isoformat(),
            "age_days": batch_age_days,
            "recipe_id": batch.recipe_id,
            "recipe_name": batch.recipe.name if batch.recipe else UNKNOWN_RECIPE_NAME,
        }

        # Add latest log activity if available
        if batch.batch_log:
            attributes["last_activity"] = batch.batch_log.activity
            attributes["last_activity_time"] = batch.batch_log.timestamp.isoformat()
            attributes["notes"] = batch.batch_log.notes

        sensor = HomeAssistantBatchSensor(
            entity_id=f"sensor.hoppybrew_batch_{batch.id}",
            name=f"HoppyBrew - {batch.batch_name}",
            state=state,
            attributes=attributes,
            icon="mdi:beer" if state == "ready" else "mdi:flask",
        )
        sensors.append(sensor)

    return sensors


@router.get(
    "/homeassistant/batches/{batch_id}",
    response_model=HomeAssistantBatchSensor,
    summary="Get specific batch as HomeAssistant sensor",
    response_description="Single batch formatted for HomeAssistant",
    tags=["homeassistant"],
)
def get_batch_for_homeassistant(
    batch_id: int,
    zone: Optional[tzinfo] = Depends(sensor_zone),
    db: Session = Depends(get_db),
):
    """
    Returns a specific batch in HomeAssistant sensor format.

    Useful for creating individual sensors per batch:

    ```yaml
    sensor:
      - platform: rest
        resource: http://your-hoppybrew-instance:8000/api/homeassistant/batches/1
        name: "Current Batch"
        value_template: "{{ value_json.state }}"
        json_attributes_path: "$.attributes"
        json_attributes:
          - batch_name
          - age_days
          - batch_size
    ```
    """
    batch = (
        db.query(models.Batches)
        .options(
            joinedload(models.Batches.recipe),
            joinedload(models.Batches.batch_log),
        )
        .filter(models.Batches.id == batch_id)
        .first()
    )

    if not batch:
        raise HTTPException(status_code=404, detail="Batch not found")

    batch_age_days = batch_age_days_of(batch, zone)
    state = batch_state(batch, zone)

    attributes = {
        "batch_id": batch.id,
        "batch_number": batch.batch_number,
        "batch_name": batch.batch_name,
        "batch_size": batch.batch_size,
        "batch_size_unit": "L",
        "beverage_type": batch.beverage_type or DEFAULT_BEVERAGE_TYPE,
        "brewer": batch.brewer,
        "brew_date": batch.brew_date.isoformat(),
        "created_at": batch.created_at.isoformat(),
        "updated_at": batch.updated_at.isoformat(),
        "age_days": batch_age_days,
        "recipe_id": batch.recipe_id,
        "recipe_name": batch.recipe.name if batch.recipe else UNKNOWN_RECIPE_NAME,
    }

    if batch.batch_log:
        attributes["last_activity"] = batch.batch_log.activity
        attributes["last_activity_time"] = batch.batch_log.timestamp.isoformat()
        attributes["notes"] = batch.batch_log.notes

    return HomeAssistantBatchSensor(
        entity_id=f"sensor.hoppybrew_batch_{batch.id}",
        name=f"HoppyBrew - {batch.batch_name}",
        state=state,
        attributes=attributes,
        icon="mdi:beer" if state == "ready" else "mdi:flask",
    )


@router.get(
    "/homeassistant/summary",
    summary="Get brewery summary for HomeAssistant",
    response_description="Overall brewery status",
    tags=["homeassistant"],
)
def get_brewery_summary(
    zone: Optional[tzinfo] = Depends(sensor_zone), db: Session = Depends(get_db)
):
    """
    Returns a summary of the brewery status for HomeAssistant dashboard.

    Example configuration:
    ```yaml
    sensor:
      - platform: rest
        resource: http://your-hoppybrew-instance:8000/api/homeassistant/summary
        name: "Brewery Status"
        value_template: "{{ value_json.active_batches }}"
        json_attributes:
          - total_batches
          - fermenting_batches
          - conditioning_batches
          - ready_batches
    ```
    """
    states = Counter(batch_state(batch, zone) for batch in db.query(models.Batches))
    total = sum(states.values())
    # Still being made: not archived, and not finished by ``ready``.
    active = total - states["ready"] - states["archived"]

    return {
        "active_batches": active,
        "total_batches": total,
        "planned_batches": states["planning"],
        "brewing_batches": states["brewing"],
        "fermenting_batches": states["fermenting"],
        "conditioning_batches": states["conditioning"],
        "ready_batches": states["ready"],
        "state": "active" if active else "idle",
        "icon": "mdi:brewery" if active else "mdi:beer-outline",
    }


@router.get(
    "/homeassistant/discovery/batch/{batch_id}",
    summary="Get MQTT discovery configuration for a batch",
    response_description="MQTT discovery JSON for HomeAssistant",
    tags=["homeassistant"],
)
def get_batch_mqtt_discovery(batch_id: int, db: Session = Depends(get_db)):
    """
    Returns MQTT discovery configuration for automatic sensor setup.

    This endpoint generates the configuration that would be published to:
    `homeassistant/sensor/hoppybrew_batch_{batch_id}/config`

    For manual MQTT setup, publish this JSON to the topic above.
    """
    batch = db.query(models.Batches).filter(models.Batches.id == batch_id).first()

    if not batch:
        raise HTTPException(status_code=404, detail="Batch not found")

    discovery_config = {
        "name": f"HoppyBrew Batch {batch.batch_name}",
        "state_topic": f"hoppybrew/batch/{batch_id}/state",
        "json_attributes_topic": f"hoppybrew/batch/{batch_id}/attributes",
        "unique_id": f"hoppybrew_batch_{batch_id}",
        "device": {
            "identifiers": [f"hoppybrew_batch_{batch_id}"],
            "name": f"HoppyBrew Batch {batch.batch_number}",
            "model": "HoppyBrew Batch",
            "manufacturer": "HoppyBrew",
            "sw_version": "1.0.0",
        },
        "icon": "mdi:beer",
        "device_class": None,
    }

    return discovery_config
