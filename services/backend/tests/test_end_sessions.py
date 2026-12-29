"""A new password ends the account's other sign-ins."""

import pytest

import config
from auth import AUTH_COOKIE_NAME, CSRF_HEADER, create_access_token, get_password_hash
from Database.Models.users import Users, UserRole

PASSWORD, NEW = "first-pass-123", "second-pass-456"
APP = {CSRF_HEADER: "1"}


@pytest.fixture(autouse=True)
def auth_enabled(monkeypatch):
    monkeypatch.setattr(config.settings, "AUTH_ENABLED", True)


def _user(db, name="anna", role=UserRole.brewer):
    user = Users(
        username=name, email=f"{name}@example.com", role=role, is_active=True,
        hashed_password=get_password_hash(PASSWORD),
    )
    db.add(user)
    db.commit()
    return user


def _sign_in(client, name="anna", password=PASSWORD):
    response = client.post("/auth/token", data={"username": name, "password": password}, headers=APP)
    client.cookies.clear()  # each device brings its own
    assert response.status_code == 200, response.text
    return response.json()["access_token"]


def _browser(token):
    return {"Cookie": f"{AUTH_COOKIE_NAME}={token}", **APP}


def _bearer(token):
    return {"Authorization": f"Bearer {token}"}


def _change_password(client, user, headers, current=PASSWORD):
    body = {"password": NEW, "current_password": current}
    return client.put(f"/users/{user.id}", json=body, headers=headers)


def _works(client, token):
    """On a route with the plain dependency and on one with a router guard."""
    answers = [client.get(path, headers=_bearer(token)).status_code for path in ("/auth/me", "/recipes")]
    assert len(set(answers)) == 1, answers
    return answers[0] == 200


def _new_cookie(client, response):
    client.cookies.clear()
    return response.cookies.get(AUTH_COOKIE_NAME)


def test_a_new_password_ends_the_other_sign_ins_and_keeps_this_browser(client, db_session):
    user = _user(db_session)
    phone, laptop = _sign_in(client), _sign_in(client)

    changed = _change_password(client, user, _browser(laptop))

    assert changed.status_code == 200, changed.text
    fresh = _new_cookie(client, changed)
    assert not _works(client, phone)
    assert not _works(client, laptop)  # a copy of the old cookie
    assert _works(client, fresh)
    assert _works(client, _sign_in(client, password=NEW))


def test_a_script_gets_no_cookie_for_its_new_password(client, db_session):
    user = _user(db_session)
    token = _sign_in(client)
    changed = _change_password(client, user, _bearer(token))
    assert changed.status_code == 200
    assert _new_cookie(client, changed) is None


def test_a_refused_password_ends_nothing(client, db_session):
    user = _user(db_session)
    token = _sign_in(client)
    refused = _change_password(client, user, _bearer(token), "wrong-pass-1")
    assert refused.status_code == 403
    assert _works(client, token)


def test_an_administrator_resetting_or_deactivating_ends_them_too(client, db_session):
    user = _user(db_session)
    _user(db_session, "boss", UserRole.admin)
    boss = _sign_in(client, "boss")

    token = _sign_in(client)
    assert client.put(f"/users/{user.id}", json={"password": NEW}, headers=_bearer(boss)).status_code == 200
    assert not _works(client, token)

    token = _sign_in(client, password=NEW)
    for active in (False, True):
        assert client.put(f"/users/{user.id}", json={"is_active": active}, headers=_bearer(boss)).status_code == 200
    assert not _works(client, token)  # turned back on, but not signed in again
    assert _works(client, boss)


def test_other_changes_end_nothing(client, db_session):
    user = _user(db_session)
    token = _sign_in(client)
    assert client.put(f"/users/{user.id}", json={"first_name": "Anna"}, headers=_bearer(token)).status_code == 200
    assert _works(client, token)


def test_sign_out_of_the_other_devices(client, db_session):
    _user(db_session)
    phone, laptop = _sign_in(client), _sign_in(client)

    response = client.post("/auth/logout-others", headers=_browser(laptop))

    assert response.status_code == 204
    fresh = _new_cookie(client, response)
    assert not _works(client, phone)
    assert _works(client, fresh)
    assert client.post("/auth/logout-others").status_code == 401


def test_a_new_account_with_an_old_name_does_not_take_over_its_sign_ins(client, db_session):
    user = _user(db_session)
    token = _sign_in(client)
    _user(db_session, "bert")  # keeps the id of the deleted row from being used again
    db_session.delete(user)
    db_session.commit()
    _user(db_session)
    assert not _works(client, token)


def test_a_sign_in_from_before_the_update_goes_on_until_the_password_changes(client, db_session):
    user = _user(db_session)
    old = create_access_token({"sub": "anna"})
    assert _works(client, old)
    _change_password(client, user, _bearer(old))
    assert not _works(client, old)
