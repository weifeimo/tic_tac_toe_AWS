import psycopg2

from helpers import COOKIE_NAME, fetch_one


def session_row(session_id):
    return fetch_one("SELECT 1 FROM sessions WHERE id = %s", (session_id,))


def test_me_returns_the_username(client):
    expected = fetch_one("SELECT username FROM users WHERE id = %s", (client.user_id,))[0]

    response = client.get("/api/me")

    assert response.status_code == 200
    assert response.get_json() == {"username": expected}


def test_me_without_login_returns_401(anonymous_client):
    response = anonymous_client.get("/api/me")

    assert response.status_code == 401
    assert response.get_json() == {"error": "unauthorized"}


def test_logout_deletes_the_session_and_the_cookie(client):
    response = client.post("/api/logout")

    assert response.status_code == 204
    assert session_row(client.session_id) is None
    assert client.get_cookie(COOKIE_NAME) is None
    assert client.get("/api/me").status_code == 401


def test_logout_without_login_succeeds(anonymous_client):
    assert anonymous_client.post("/api/logout").status_code == 204


def test_failed_logout_keeps_the_cookie(client, monkeypatch):
    def fail(session_id):
        raise psycopg2.OperationalError("db is down")

    monkeypatch.setattr("auth_routes.delete_session_row", fail)

    response = client.post("/api/logout")

    assert response.status_code == 500
    assert "message" in response.get_json()
    assert client.get_cookie(COOKIE_NAME) is not None
    assert session_row(client.session_id) is not None