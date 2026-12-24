import pytest

ALLOWED = "http://localhost:3000"
OTHER = "https://evil.example.com"


@pytest.fixture(autouse=True)
def origins(monkeypatch):
    monkeypatch.setenv("ALLOWED_ORIGINS", f"{ALLOWED}, http://localhost:8080/")


def test_preflight_from_allowed_origin(anonymous_client):
    response = anonymous_client.options(
        "/api/login",
        headers={"Origin": ALLOWED, "Access-Control-Request-Method": "POST"},
    )

    assert response.status_code == 200
    assert response.headers["Access-Control-Allow-Origin"] == ALLOWED
    assert response.headers["Access-Control-Allow-Credentials"] == "true"
    assert "Content-Type" in response.headers["Access-Control-Allow-Headers"]


def test_allowed_origin_can_post(client):
    response = client.post("/api/start", headers={"Origin": ALLOWED})

    assert response.status_code == 200
    assert response.headers["Access-Control-Allow-Origin"] == ALLOWED


def test_error_response_also_has_cors_headers(anonymous_client):
    response = anonymous_client.get("/api/me", headers={"Origin": ALLOWED})

    assert response.status_code == 401
    assert response.headers["Access-Control-Allow-Origin"] == ALLOWED


@pytest.mark.parametrize("url", ["/api/start", "/api/play/0", "/api/logout", "/api/login"])
def test_other_origin_cannot_post(client, url):
    response = client.post(url, headers={"Origin": OTHER})

    assert response.status_code == 403
    assert "Access-Control-Allow-Origin" not in response.headers


def test_other_origin_gets_no_cors_headers(client):
    response = client.get("/api/me", headers={"Origin": OTHER})

    assert "Access-Control-Allow-Origin" not in response.headers


def test_same_origin_post_is_allowed(client):
    response = client.post("/api/start", headers={"Origin": "http://localhost"})

    assert response.status_code == 200

@pytest.mark.parametrize("url", ["/api/start", "/api/play/0", "/api/logout", "/api/login"])
def test_post_without_origin_is_rejected(client, url):
    client.environ_base.pop("HTTP_ORIGIN")  # テスト用の既定の Origin を外す

    response = client.post(url)

    assert response.status_code == 403
    assert response.get_json() == {"error": "forbidden_origin"}


def test_get_without_origin_is_allowed(client):
    client.environ_base.pop("HTTP_ORIGIN")

    response = client.get("/api/me")

    assert response.status_code == 200