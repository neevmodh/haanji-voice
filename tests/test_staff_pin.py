import pytest
from fastapi.testclient import TestClient

from haanji import api


@pytest.fixture
def site(monkeypatch):
    monkeypatch.setenv("HAANJI_ADMIN_TOKEN", "a-long-staff-password")
    monkeypatch.setenv("HAANJI_STAFF_PIN", "0471")
    monkeypatch.setattr(api, "_pin_wrong", [])
    monkeypatch.setattr(api, "_hits", {})
    return TestClient(api.app)


def _login(site, said, ip="1.1.1.1"):
    return site.post("/api/staff/login", json={"token": said}, headers={"x-forwarded-for": ip}).status_code


def test_the_pin_signs_in(site):
    assert site.get("/api/desk/queue").status_code == 401
    assert _login(site, "0471") == 200 and site.get("/api/desk/queue").status_code == 200


def test_the_pin_is_only_for_the_sign_in_page_and_never_signs_the_cookie(site):
    assert site.get("/api/desk/queue", headers={"x-admin-token": "0471"}).status_code == 401
    site.cookies.set(api.STAFF_COOKIE, api._staff_pass(9_999_999_999, "0471"))
    assert site.get("/api/desk/queue").status_code == 401


def test_five_wrong_pins_from_anywhere_lock_the_pin_but_not_the_password(site):
    assert [_login(site, f"900{i}", f"2.2.2.{i}") for i in range(5)] == [401] * 5
    assert _login(site, "0471", "3.3.3.3") == 429
    assert _login(site, "a-long-staff-password", "3.3.3.3") == 200


def test_without_a_pin_setting_four_digits_are_just_a_wrong_password(site, monkeypatch):
    monkeypatch.delenv("HAANJI_STAFF_PIN")
    assert _login(site, "0471") == 401 and _login(site, "") in (401, 422)
