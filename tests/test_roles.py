from app import create_app
from app.database import get_db, init_db
from werkzeug.security import generate_password_hash


def make_client(tmp_path, role=None):
    class TestConfig:
        TESTING = True
        SECRET_KEY = "test-secret"
        DEBUG = False
        DATABASE = str(tmp_path / "roles.sqlite3")
    app = create_app(TestConfig)
    with app.app_context():
        init_db()
        if role:
            get_db().execute("INSERT INTO users (full_name, email, password_hash, role) VALUES (?, ?, ?, ?)",
                             ("Test User", "test@example.com", generate_password_hash("password-123"), role))
            get_db().commit()
    return app.test_client()


def test_staff_page_requires_login(tmp_path):
    response = make_client(tmp_path).get("/staff")
    assert response.status_code == 302
    assert "/login" in response.headers["Location"]


def test_citizen_cannot_open_admin_page(tmp_path):
    client = make_client(tmp_path, "citizen")
    client.post("/login", data={"email": "test@example.com", "password": "password-123"})
    assert client.get("/admin").status_code == 403


def test_employee_can_open_staff_but_not_admin_page(tmp_path):
    client = make_client(tmp_path, "employee")
    client.post("/login", data={"email": "test@example.com", "password": "password-123"})
    assert client.get("/staff").status_code == 200
    assert client.get("/admin").status_code == 403
