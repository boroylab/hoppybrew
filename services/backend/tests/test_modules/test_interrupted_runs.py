"""A restart in the middle of a refresh does not block it for ever (#218)."""

import pytest
from fastapi.testclient import TestClient

import main
import Database.Models as models
from Database.Models.Suppliers import ScraperLog, Supplier
from Database.Models.video_library import VideoLibraryConfig
from Database.timestamps import utc_now
from modules import video_library_sync
from modules.interrupted_runs import close_interrupted_runs


@pytest.mark.parametrize("status", ["queued", "running"])
def test_a_refresh_that_was_cut_off_can_be_started_again(client, db_session, status):
    db_session.add(models.BeerStyleRefreshRun(status=status))
    db_session.commit()
    close_interrupted_runs(db_session)
    run = client.get("/refresh-beer-styles/status").json()
    assert run["status"] == "failed"  # what the page offers "Try again" for
    assert run["finished_at"]
    assert run["error_message"] == "HoppyBrew was restarted in the middle of it."


def test_so_can_a_price_update_and_a_video_sync(client, db_session):
    shop = Supplier(name="Test shop", website_url="https://shop.example.org", country_code="SK")
    db_session.add(shop)
    db_session.flush()
    db_session.add(ScraperLog(supplier_id=shop.id, status="running", started_at=utc_now()))
    db_session.commit()
    assert video_library_sync.claim_sync(db_session)
    assert not video_library_sync.claim_sync(db_session)

    assert close_interrupted_runs(db_session) == 2
    log = db_session.query(ScraperLog).one()
    assert log.status == "interrupted"
    assert log.completed_at
    assert db_session.query(VideoLibraryConfig).one().last_sync_status == "failed"
    assert video_library_sync.claim_sync(db_session)


def test_what_ended_stays_as_it_ended(client, db_session):
    db_session.add(models.BeerStyleRefreshRun(status="success", total_count=168))
    db_session.commit()
    assert close_interrupted_runs(db_session) == 0
    assert db_session.query(models.BeerStyleRefreshRun).one().status == "success"


def test_the_start_of_the_app_does_it(client, monkeypatch):
    done = []
    monkeypatch.setattr("modules.interrupted_runs.close_interrupted_runs", lambda db: done.append(db))
    with TestClient(main.app):
        pass
    assert len(done) == 1
