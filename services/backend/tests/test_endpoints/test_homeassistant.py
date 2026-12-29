"""
Tests for HomeAssistant integration endpoints
"""

import pytest
from fastapi.testclient import TestClient
from datetime import date, datetime, timedelta, timezone
from sqlalchemy.orm import Session

import config
from api.endpoints import homeassistant
from Database.timestamps import utc_now


@pytest.fixture(autouse=True)
def home_assistant_on(monkeypatch):
    """These endpoints answer only with HOPPYBREW_HOME_ASSISTANT=true; the
    off state is tested in tests/test_release_settings.py."""
    monkeypatch.setattr(config.settings, "HOME_ASSISTANT_ENABLED", True)


def test_homeassistant_summary_empty(client: TestClient):
    """Test brewery summary with no batches"""
    response = client.get("/homeassistant/summary")
    assert response.status_code == 200
    data = response.json()

    assert data["active_batches"] == 0
    assert data["total_batches"] == 0
    assert data["state"] == "idle"
    assert "icon" in data


def test_homeassistant_batches_empty(client: TestClient):
    """Test batches endpoint with no batches"""
    response = client.get("/homeassistant/batches")
    assert response.status_code == 200
    data = response.json()

    assert isinstance(data, list)
    assert len(data) == 0


def test_homeassistant_batch_not_found(client: TestClient):
    """Test getting a non-existent batch"""
    response = client.get("/homeassistant/batches/999")
    assert response.status_code == 404


def test_homeassistant_batch_sensor_format(client: TestClient, sample_batch):
    """Test that batch sensor has correct format"""
    batch_id = sample_batch["id"]
    response = client.get(f"/homeassistant/batches/{batch_id}")
    assert response.status_code == 200

    data = response.json()

    # Check required fields
    assert "entity_id" in data
    assert "name" in data
    assert "state" in data
    assert "attributes" in data
    assert "icon" in data

    # Validate entity_id format
    assert data["entity_id"].startswith("sensor.hoppybrew_batch_")

    # Validate state is one of the expected values
    assert data["state"] in ["planning", "brewing", "fermenting", "conditioning", "ready", "archived"]

    # Validate attributes
    attrs = data["attributes"]
    assert "batch_id" in attrs
    assert "batch_name" in attrs
    assert "batch_size" in attrs
    assert "age_days" in attrs
    assert "recipe_name" in attrs


def test_homeassistant_batches_list(client: TestClient, sample_batch):
    """Test getting all batches as sensors"""
    response = client.get("/homeassistant/batches")
    assert response.status_code == 200

    data = response.json()
    assert isinstance(data, list)
    assert len(data) >= 1

    # Check first batch has correct structure
    batch_sensor = data[0]
    assert "entity_id" in batch_sensor
    assert "name" in batch_sensor
    assert "state" in batch_sensor
    assert "attributes" in batch_sensor


def test_homeassistant_summary_with_batches(client: TestClient, sample_batch):
    """Test brewery summary with active batches"""
    response = client.get("/homeassistant/summary")
    assert response.status_code == 200

    data = response.json()

    assert data["active_batches"] >= 1
    assert data["total_batches"] >= 1
    assert data["state"] == "active"
    assert "brewing_batches" in data
    assert "fermenting_batches" in data
    assert "conditioning_batches" in data
    assert "ready_batches" in data


def add_batch(db: Session, status: str, *, brewed_days_ago: int = 0, **columns):
    """A batch in ``status``. It was always added 40 days ago, which says nothing."""
    from Database.Models.batches import Batches
    from Database.Models.recipes import Recipes

    recipe = Recipes(name="Test Recipe", version=1, batch_size=20.0)
    db.add(recipe)
    db.flush()
    batch = Batches(
        recipe_id=recipe.id,
        batch_name=status,
        batch_number=1,
        batch_size=20.0,
        brewer="Test Brewer",
        status=status,
        brew_date=utc_now() - timedelta(days=brewed_days_ago),
        created_at=utc_now() - timedelta(days=40),
        updated_at=utc_now(),
        **columns,
    )
    db.add(batch)
    db.commit()
    return batch


@pytest.mark.parametrize("status, state", [
    ("planning", "planning"),
    ("brewing", "brewing"),
    ("fermenting", "fermenting"),
    ("conditioning", "conditioning"),
    ("complete", "ready"),
    ("archived", "archived"),
])
def test_the_state_is_the_batch_s_own_and_not_its_age(client, db_session, status, state):
    batch = add_batch(db_session, status, brewed_days_ago=7)
    sensor = client.get(f"/homeassistant/batches/{batch.id}").json()
    assert sensor["state"] == state
    assert sensor["attributes"]["age_days"] == 7
    assert client.get("/homeassistant/batches").json()[0]["state"] == state


@pytest.mark.parametrize("days, state", [(5, "conditioning"), (-1, "ready")])
def test_a_conditioning_batch_is_ready_from_its_date_on(client, db_session, days, state):
    ready = utc_now().date() + timedelta(days=days)
    batch = add_batch(db_session, "conditioning", ready_to_drink_date=ready)
    assert client.get(f"/homeassistant/batches/{batch.id}").json()["state"] == state


def test_a_batch_that_is_still_to_be_brewed_has_no_age(client, db_session):
    batch = add_batch(db_session, "planning", brewed_days_ago=-5)
    assert client.get(f"/homeassistant/batches/{batch.id}").json()["attributes"]["age_days"] == 0


def test_homeassistant_mqtt_discovery(client: TestClient, sample_batch):
    """Test MQTT discovery configuration endpoint"""
    batch_id = sample_batch["id"]
    response = client.get(f"/homeassistant/discovery/batch/{batch_id}")
    assert response.status_code == 200

    data = response.json()

    # Check required MQTT discovery fields
    assert "name" in data
    assert "state_topic" in data
    assert "unique_id" in data
    assert "device" in data

    # Validate topics
    assert f"hoppybrew/batch/{batch_id}" in data["state_topic"]

    # Validate device info
    device = data["device"]
    assert "identifiers" in device
    assert "name" in device
    assert "manufacturer" in device
    assert device["manufacturer"] == "HoppyBrew"


def test_homeassistant_batch_attributes_completeness(client: TestClient, sample_batch):
    """Test that batch attributes include all expected fields"""
    batch_id = sample_batch["id"]
    response = client.get(f"/homeassistant/batches/{batch_id}")
    assert response.status_code == 200

    attrs = response.json()["attributes"]

    # Essential attributes
    required_attrs = [
        "batch_id",
        "batch_name",
        "batch_number",
        "batch_size",
        "batch_size_unit",
        "brewer",
        "brew_date",
        "created_at",
        "updated_at",
        "age_days",
        "recipe_id",
        "recipe_name",
    ]

    for attr in required_attrs:
        assert attr in attrs, f"Missing required attribute: {attr}"

    # Validate types
    assert isinstance(attrs["batch_id"], int)
    assert isinstance(attrs["batch_number"], int)
    assert isinstance(attrs["batch_size"], (int, float))
    assert isinstance(attrs["age_days"], int)
    assert attrs["batch_size_unit"] == "L"


def test_homeassistant_summary_counts(client: TestClient, db_session: Session):
    for status in ("planning", "fermenting", "fermenting", "conditioning", "complete", "archived"):
        add_batch(db_session, status)

    data = client.get("/homeassistant/summary").json()

    assert {key: value for key, value in data.items() if key.endswith("batches")} == {
        "active_batches": 4,
        "total_batches": 6,
        "planned_batches": 1,
        "brewing_batches": 0,
        "fermenting_batches": 2,
        "conditioning_batches": 1,
        "ready_batches": 1,
    }
    assert data["state"] == "active"


def test_the_day_is_the_brewer_s_own(client, db_session, monkeypatch):
    # Brewed on the 26th, ready on the 27th; it is 20:00 on the 26th in New York (#443).
    monkeypatch.setattr(homeassistant, "utc_now", lambda: datetime(2026, 12, 27, 1, tzinfo=timezone.utc))
    batch = add_batch(db_session, "conditioning", ready_to_drink_date=date(2026, 12, 27))
    batch.brew_date = datetime(2026, 12, 26, tzinfo=timezone.utc)
    db_session.commit()

    def sensor(**params):
        one = client.get(f"/homeassistant/batches/{batch.id}", params=params).json()
        assert client.get("/homeassistant/batches", params=params).json()[0]["state"] == one["state"]
        ready = client.get("/homeassistant/summary", params=params).json()["ready_batches"]
        assert (ready == 1) is (one["state"] == "ready")
        return one["attributes"]["age_days"], one["state"]

    assert sensor(tz="America/New_York") == (0, "conditioning")
    assert sensor() == (1, "ready")
