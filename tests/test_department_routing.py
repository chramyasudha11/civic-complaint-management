from app import create_app
from app.database import get_db, init_db


def test_supervisor_can_route_complaint_to_department(tmp_path):
    class TestConfig:
        TESTING = True
        SECRET_KEY = "test-secret"
        DEBUG = False
        DATABASE = str(tmp_path / "routing.sqlite3")
    app = create_app(TestConfig)
    with app.app_context():
        init_db()
        db = get_db()
        db.execute("INSERT INTO users (full_name, email, password_hash, role) VALUES ('Citizen', 'citizen@example.com', 'x', 'citizen')")
        db.execute("INSERT INTO users (full_name, email, password_hash, role) VALUES ('Supervisor', 'supervisor@example.com', 'x', 'supervisor')")
        db.execute("INSERT INTO departments (name) VALUES ('Public Works')")
        db.execute("INSERT INTO complaints (citizen_id, title, category, description) VALUES (1, 'Road damage', 'Road and potholes', 'Road damage near the school crossing.')")
        db.commit()
    client = app.test_client()
    with client.session_transaction() as session:
        session["user_id"] = 2
    response = client.post("/staff/complaints/1/department", data={"department_id": "1"})
    assert response.status_code == 302
    with app.app_context():
        assert get_db().execute("SELECT department_id FROM complaints WHERE id = 1").fetchone()[0] == 1
        assert "Public Works" in get_db().execute("SELECT note FROM complaint_history WHERE complaint_id = 1").fetchone()[0]


def test_invalid_department_is_rejected(tmp_path):
    class TestConfig:
        TESTING = True
        SECRET_KEY = "test-secret"
        DEBUG = False
        DATABASE = str(tmp_path / "routing-invalid.sqlite3")
    app = create_app(TestConfig)
    with app.app_context():
        init_db()
        db = get_db()
        db.execute("INSERT INTO users (full_name, email, password_hash, role) VALUES ('Citizen', 'citizen@example.com', 'x', 'citizen')")
        db.execute("INSERT INTO users (full_name, email, password_hash, role) VALUES ('Supervisor', 'supervisor@example.com', 'x', 'supervisor')")
        db.execute("INSERT INTO complaints (citizen_id, title, category, description) VALUES (1, 'Road damage', 'Road and potholes', 'Road damage near the school crossing.')")
        db.commit()
    client = app.test_client()
    with client.session_transaction() as session:
        session["user_id"] = 2
    response = client.post("/staff/complaints/1/department", data={"department_id": "999"}, follow_redirects=True)
    assert b"Choose a valid department" in response.data
