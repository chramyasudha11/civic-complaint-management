from app import create_app


class TestConfig:
    TESTING = True
    SECRET_KEY = "test-secret"
    DEBUG = False
    DATABASE = ":memory:"


def test_home_page_renders():
    client = create_app(TestConfig).test_client()
    response = client.get("/")
    assert response.status_code == 200
    assert b"Report a civic issue" in response.data


def test_health_endpoint_returns_ok():
    client = create_app(TestConfig).test_client()
    response = client.get("/health")
    assert response.status_code == 200
    assert response.get_json()["status"] == "ok"
