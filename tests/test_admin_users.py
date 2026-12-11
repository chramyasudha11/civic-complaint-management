from app import create_app
from app.database import get_db, init_db
from werkzeug.security import check_password_hash


def test_admin_can_create_employee_account_with_hashed_password(tmp_path):
    class TestConfig:
        TESTING = True
        SECRET_KEY = "test-secret"
        DEBUG = False
        DATABASE = str(tmp_path / "staff-users.sqlite3")
    app = create_app(TestConfig)
    with app.app_context():
        init_db()
        get_db().execute("INSERT INTO users (full_name, email, password_hash, role) VALUES ('Admin', 'admin@example.com', 'x', 'admin')")
        get_db().commit()
    client = app.test_client()
    with client.session_transaction() as session:
        session["user_id"] = 1
    response = client.post("/admin/users", data={"full_name": "New Employee", "email": "employee@example.com", "password": "long-secure-password", "role": "employee"})
    assert response.status_code == 302
    with app.app_context():
        row = get_db().execute("SELECT role, password_hash FROM users WHERE email = 'employee@example.com'").fetchone()
    assert row["role"] == "employee"
    assert check_password_hash(row["password_hash"], "long-secure-password")


def test_admin_cannot_create_privileged_admin_through_staff_form(tmp_path):
    class TestConfig:
        TESTING = True
        SECRET_KEY = "test-secret"
        DEBUG = False
        DATABASE = str(tmp_path / "staff-role.sqlite3")
    app = create_app(TestConfig)
    with app.app_context():
        init_db()
        get_db().execute("INSERT INTO users (full_name, email, password_hash, role) VALUES ('Admin', 'admin@example.com', 'x', 'admin')")
        get_db().commit()
    client = app.test_client()
    with client.session_transaction() as session:
        session["user_id"] = 1
    response = client.post("/admin/users", data={"full_name": "Other Admin", "email": "other@example.com", "password": "long-secure-password", "role": "admin"}, follow_redirects=True)
    assert b"Choose employee or supervisor" in response.data
    with app.app_context():
        assert get_db().execute("SELECT COUNT(*) FROM users WHERE email = 'other@example.com'").fetchone()[0] == 0
