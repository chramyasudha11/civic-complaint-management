from app import create_app
from app.database import get_db, init_db


def make_supervisor_client(tmp_path):
    class TestConfig:
        TESTING = True
        SECRET_KEY = "test-secret"
        DEBUG = False
        DATABASE = str(tmp_path / "assignment.sqlite3")
    app = create_app(TestConfig)
    with app.app_context():
        init_db()
        db = get_db()
        db.execute("INSERT INTO users (full_name, email, password_hash, role) VALUES ('Citizen', 'citizen@example.com', 'x', 'citizen')")
        db.execute("INSERT INTO users (full_name, email, password_hash, role) VALUES ('Supervisor', 'supervisor@example.com', 'x', 'supervisor')")
        db.execute("INSERT INTO users (full_name, email, password_hash, role) VALUES ('Employee', 'employee@example.com', 'x', 'employee')")
        db.execute("INSERT INTO complaints (citizen_id, title, category, description) VALUES (1, 'Blocked drain', 'Drainage', 'Drain is blocked outside the community hall.')")
        db.commit()
    client = app.test_client()
    with client.session_transaction() as session:
        session["user_id"] = 2
    return client, app


def test_supervisor_can_assign_complaint_and_notify_employee(tmp_path):
    client, app = make_supervisor_client(tmp_path)
    response = client.post("/staff/complaints/1/assign", data={"employee_id": "3"})
    assert response.status_code == 302
    with app.app_context():
        complaint = get_db().execute("SELECT assigned_to FROM complaints WHERE id = 1").fetchone()
        notification = get_db().execute("SELECT user_id, message FROM notifications WHERE complaint_id = 1").fetchone()
        history = get_db().execute("SELECT note FROM complaint_history WHERE complaint_id = 1").fetchone()
    assert complaint["assigned_to"] == 3
    assert notification["user_id"] == 3
    assert "assigned" in notification["message"]
    assert "assigned" in history["note"]


def test_supervisor_cannot_assign_to_citizen_account(tmp_path):
    client, app = make_supervisor_client(tmp_path)
    response = client.post("/staff/complaints/1/assign", data={"employee_id": "1"}, follow_redirects=True)
    assert b"Choose an active employee" in response.data
    with app.app_context():
        assert get_db().execute("SELECT assigned_to FROM complaints WHERE id = 1").fetchone()[0] is None
