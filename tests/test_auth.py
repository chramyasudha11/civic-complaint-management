from app import create_app
from app.database import init_db


class AuthConfig:
    TESTING = True
    SECRET_KEY = "test-secret"
    DEBUG = False
    DATABASE = ":memory:"


def make_client(tmp_path):
    class TestConfig(AuthConfig):
        DATABASE = str(tmp_path / "auth.sqlite3")
    app = create_app(TestConfig)
    with app.app_context():
        init_db()
    return app.test_client()


def test_registration_creates_citizen_and_starts_session(tmp_path):
    client = make_client(tmp_path)
    response = client.post("/register", data={
        "full_name": "Test Citizen", "email": "CITIZEN@example.com", "password": "secure-pass-123"
    })
    assert response.status_code == 302
    assert response.headers["Location"].endswith("/citizen/")
    assert client.get("/citizen/").status_code == 200


def test_duplicate_email_is_rejected(tmp_path):
    client = make_client(tmp_path)
    payload = {"full_name": "Test Citizen", "email": "citizen@example.com", "password": "secure-pass-123"}
    client.post("/register", data=payload)
    client.post("/logout")
    response = client.post("/register", data=payload, follow_redirects=True)
    assert b"already exists" in response.data


def test_login_rejects_incorrect_password(tmp_path):
    client = make_client(tmp_path)
    client.post("/register", data={"full_name": "Test Citizen", "email": "citizen@example.com", "password": "secure-pass-123"})
    client.post("/logout")
    response = client.post("/login", data={"email": "citizen@example.com", "password": "wrong-password"}, follow_redirects=True)
    assert b"Incorrect email or password" in response.data
