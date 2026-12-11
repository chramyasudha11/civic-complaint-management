from app import create_app
from app.database import get_db, init_db


def make_staff_client(tmp_path, assigned=True):
    class TestConfig:
        TESTING = True
        SECRET_KEY = "test-secret"
        DEBUG = False
        DATABASE = str(tmp_path / "status.sqlite3")
    app = create_app(TestConfig)
    with app.app_context():
        init_db()
        db = get_db()
        db.execute("INSERT INTO users (full_name, email, password_hash, role) VALUES ('Citizen', 'citizen@example.com', 'x', 'citizen')")
        db.execute("INSERT INTO users (full_name, email, password_hash, role) VALUES ('Employee', 'employee@example.com', 'x', 'employee')")
        db.execute("INSERT INTO complaints (citizen_id, assigned_to, title, category, description) VALUES (1, ?, 'Road damage', 'Road and potholes', 'Potholes near the public market entrance.')", (2 if assigned else None,))
        db.commit()
    client = app.test_client()
    with client.session_transaction() as session:
        session["user_id"] = 2
    return client, app


def test_assigned_employee_can_advance_complaint_and_history_is_saved(tmp_path):
    client, app = make_staff_client(tmp_path)
    response = client.post("/staff/complaints/1/status", data={"status": "under_review", "note": "Inspection started"})
    assert response.status_code == 302
    with app.app_context():
        complaint = get_db().execute("SELECT status FROM complaints WHERE id = 1").fetchone()
        history = get_db().execute("SELECT old_status, new_status, note FROM complaint_history WHERE complaint_id = 1").fetchone()
    assert complaint["status"] == "under_review"
    assert history["old_status"] == "submitted"
    assert history["new_status"] == "under_review"
    assert history["note"] == "Inspection started"


def test_employee_cannot_update_unassigned_complaint(tmp_path):
    client, _app = make_staff_client(tmp_path, assigned=False)
    assert client.post("/staff/complaints/1/status", data={"status": "under_review"}).status_code == 403


def test_invalid_status_transition_is_rejected(tmp_path):
    client, app = make_staff_client(tmp_path)
    client.post("/staff/complaints/1/status", data={"status": "resolved"})
    with app.app_context():
        status = get_db().execute("SELECT status FROM complaints WHERE id = 1").fetchone()["status"]
    assert status == "submitted"
