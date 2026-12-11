from app import create_app
from app.database import get_db, init_db


def test_supervisor_can_escalate_overdue_complaint(tmp_path):
    class TestConfig:
        TESTING = True
        SECRET_KEY = "test-secret"
        DEBUG = False
        DATABASE = str(tmp_path / "escalation.sqlite3")
    app = create_app(TestConfig)
    with app.app_context():
        init_db()
        db = get_db()
        db.execute("INSERT INTO users (full_name, email, password_hash, role) VALUES ('Citizen', 'citizen@example.com', 'x', 'citizen')")
        db.execute("INSERT INTO users (full_name, email, password_hash, role) VALUES ('Supervisor', 'supervisor@example.com', 'x', 'supervisor')")
        db.execute("INSERT INTO complaints (citizen_id, title, category, description, due_at) VALUES (1, 'Old road issue', 'Road and potholes', 'Road has been damaged for a long time.', '2000-01-01 00:00:00')")
        db.commit()
    client = app.test_client()
    with client.session_transaction() as session:
        session["user_id"] = 2
    response = client.post("/staff/complaints/1/escalate")
    assert response.status_code == 302
    with app.app_context():
        complaint = get_db().execute("SELECT priority, escalated_at FROM complaints WHERE id = 1").fetchone()
        assert complaint["priority"] == "urgent"
        assert complaint["escalated_at"] is not None
        assert get_db().execute("SELECT COUNT(*) FROM notifications WHERE complaint_id = 1").fetchone()[0] >= 2


def test_resolved_complaint_cannot_be_escalated(tmp_path):
    class TestConfig:
        TESTING = True
        SECRET_KEY = "test-secret"
        DEBUG = False
        DATABASE = str(tmp_path / "closed-escalation.sqlite3")
    app = create_app(TestConfig)
    with app.app_context():
        init_db()
        db = get_db()
        db.execute("INSERT INTO users (full_name, email, password_hash, role) VALUES ('Citizen', 'citizen@example.com', 'x', 'citizen')")
        db.execute("INSERT INTO users (full_name, email, password_hash, role) VALUES ('Supervisor', 'supervisor@example.com', 'x', 'supervisor')")
        db.execute("INSERT INTO complaints (citizen_id, title, category, description, status, due_at) VALUES (1, 'Resolved issue', 'Other', 'This issue has already been fixed.', 'resolved', '2000-01-01 00:00:00')")
        db.commit()
    client = app.test_client()
    with client.session_transaction() as session:
        session["user_id"] = 2
    client.post("/staff/complaints/1/escalate")
    with app.app_context():
        assert get_db().execute("SELECT escalated_at FROM complaints WHERE id = 1").fetchone()[0] is None
