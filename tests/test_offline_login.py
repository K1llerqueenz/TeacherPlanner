import json

from planner_app import auth_api, storage

USER = {"id": "u1", "username": "Dom", "email": "dom@example.com"}


def _remembered():
    data = {}
    storage.set_current_user(data, USER, token="tok")
    storage.remember_offline_login(data, USER, "correct horse")
    return data


def test_password_is_not_stored_in_plain_text():
    data = _remembered()
    assert "correct horse" not in json.dumps(data)


def test_offline_login_with_username_or_email():
    data = _remembered()
    assert storage.check_offline_login(data, " dom ", "correct horse") == USER
    assert storage.check_offline_login(data, "DOM@example.com", "correct horse") == USER


def test_offline_login_rejects_wrong_details():
    data = _remembered()
    assert storage.check_offline_login(data, "dom", "wrong") is None
    assert storage.check_offline_login(data, "someone-else", "correct horse") is None
    assert storage.check_offline_login(data, "", "correct horse") is None
    assert storage.check_offline_login({}, "dom", "correct horse") is None


def test_offline_login_survives_logout():
    data = _remembered()
    storage.logout_current_user(data)
    assert storage.check_offline_login(data, "dom", "correct horse") == USER


def test_damaged_record_is_ignored():
    data = _remembered()
    data["auth"]["offline_login"]["salt"] = "not hex"
    assert storage.check_offline_login(data, "dom", "correct horse") is None


def test_older_version_sign_in_carries_on_offline():
    # data.json from an older build: signed in, auto-login on, no session token.
    data = {"auth": {"current_user": USER, "auto_login": True, "last_user_id": "u1"}}
    assert storage.still_signed_in_from_older_version(data, "dom") == USER
    assert storage.still_signed_in_from_older_version(data, "other") is None


def test_older_version_rule_does_not_apply_after_logout_or_with_a_hash():
    data = {"auth": {"current_user": USER, "auto_login": True, "last_user_id": "u1"}}
    storage.logout_current_user(data)
    assert storage.still_signed_in_from_older_version(data, "dom") is None

    data = _remembered()
    data["auth"]["token"] = None
    assert storage.still_signed_in_from_older_version(data, "dom") is None


def test_password_change_updates_offline_login(monkeypatch):
    data = _remembered()
    monkeypatch.setattr(auth_api, "change_password", lambda token, cur, new: (True, "Password updated."))
    ok, _ = storage.update_current_user_password(data, "correct horse", "battery staple")
    assert ok
    assert storage.check_offline_login(data, "dom", "battery staple") == USER
    assert storage.check_offline_login(data, "dom", "correct horse") is None
