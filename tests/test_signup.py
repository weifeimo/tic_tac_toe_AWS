import uuid

import pytest

from helpers import connect, fetch_one
from passwords import verify_password

PASSWORD = "Passw0rd!"


@pytest.fixture
def username():
    """テストごとに重複しないユーザー名。テスト後に削除する。"""
    name = f"signup_{uuid.uuid4().hex[:12]}"
    yield name
    conn = connect()
    try:
        with conn:
            with conn.cursor() as cur:
                cur.execute("DELETE FROM users WHERE username = %s", (name,))
    finally:
        conn.close()


def signup(client, name, password=PASSWORD):
    return client.post("/api/signup", json={"name": name, "password": password})


def test_signup_saves_a_hashed_password(anonymous_client, username):
    response = signup(anonymous_client, f"  {username}  ")  # 名前の前後の空白は取り除く

    assert response.status_code == 201
    assert response.get_json() == {"username": username}
    stored = fetch_one("SELECT password FROM users WHERE username = %s", (username,))[0]
    assert verify_password(PASSWORD, stored) == (True, False)


def test_duplicate_username_returns_409(anonymous_client, username):
    signup(anonymous_client, username)
    response = signup(anonymous_client, username)

    assert response.status_code == 409
    assert response.get_json() == {"errors": {"name": ["This username is already taken."]}}


def test_invalid_input_returns_all_messages(anonymous_client):
    response = signup(anonymous_client, "a", "abc")

    assert response.status_code == 400
    errors = response.get_json()["errors"]
    assert errors["name"] == ["Name must be at least 2 characters long."]
    assert errors["password"] == [
        "Be at least 8 characters long",
        "Contain at least one number.",
        "Contain at least one special character.",
    ]


def test_non_json_request_is_rejected(anonymous_client):
    response = anonymous_client.post("/api/signup", data={"name": "abc", "password": PASSWORD})

    assert response.status_code == 400


def test_too_long_username_returns_400_with_message(anonymous_client):
    response = signup(anonymous_client, "x" * 51)

    assert response.status_code == 400
    assert response.get_json() == {"errors": {"name": ["Name must be no more than 50 characters long."]}}

def test_signup_is_blocked_after_too_many_attempts(anonymous_client):
    names = []
    try:
        for _ in range(10):  # SIGNUP_MAX
            name = f"signup_{uuid.uuid4().hex[:12]}"
            names.append(name)
            assert signup(anonymous_client, name).status_code == 201

        extra = f"signup_{uuid.uuid4().hex[:12]}"
        assert signup(anonymous_client, extra).status_code == 429
    finally:
        conn = connect()
        try:
            with conn:
                with conn.cursor() as cur:
                    cur.execute("DELETE FROM users WHERE username = ANY(%s)", (names,))
        finally:
            conn.close()