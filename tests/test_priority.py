from app import create_app
from app.database import get_db, init_db


def make_supervisor(tmp_path):
    class TestConfig:
        TESTING = True
        SECRET_KEY = "test-secret"
        DEBUG = False
        DATABASE = str(tmp_path / "priority.sqlite3")
    app = create_app(TestConfig)
    with app.app_context():
        init_db()
        db = get_db()
        db.execute("INSERT INTO users (full_name, email, password_hash, role) VALUES ('Citizen', 'citizen@example.com', 'x', 'citizen')")
        db.execute("INSERT INTO users (full_name, email, password_hash, role) VALUES ('Supervisor', 'supervisor@example.com', 'x', 'supervisor')")
        db.execute("INSERT INTO users (full_name, email, password_hash, role) VALUES ('Employee', 'employee@example.com', 'x', 'employee')")
        db.execute("INSERT INTO complaints (citizen_id, assigned_to, title, category, description) VALUES (1, 3, 'Road damage', 'Road and potholes', 'Road is damaged near the main crossing.')")
        db.commit()
    client = app.test_client()
    with client.session_transaction() as session:
        session["user_id"] = 2
    return client, app


def test_supervisor_can_raise_priority_and_notify_citizen(tmp_path):
    client, app = make_supervisor(tmp_path)
    response = client.post("/staff/complaints/1/priority", data={"priority": "urgent"})
    assert response.status_code == 302
    with app.app_context():
        assert get_db().execute("SELECT priority FROM complaints WHERE id = 1").fetchone()[0] == "urgent"
        assert "priority" in get_db().execute("SELECT message FROM notifications WHERE user_id = 1").fetchone()[0]


def test_invalid_priority_is_not_saved(tmp_path):
    client, app = make_supervisor(tmp_path)
    client.post("/staff/complaints/1/priority", data={"priority": "emergency"})
    with app.app_context():
        assert get_db().execute("SELECT priority FROM complaints WHERE id = 1").fetchone()[0] == "normal"


def test_priority_change_also_notifies_assigned_employee(tmp_path):
    client, app = make_supervisor(tmp_path)
    response = client.post("/staff/complaints/1/priority", data={"priority": "high"})
    assert response.status_code == 302

    with app.app_context():
        db = get_db()
        citizen_notice = db.execute(
            "SELECT message FROM notifications WHERE user_id = 1"
        ).fetchone()
        employee_notice = db.execute(
            "SELECT message FROM notifications WHERE user_id = 3"
        ).fetchone()

    assert "high" in citizen_notice["message"]
    assert "assigned complaint changed to high" in employee_notice["message"]
