from app import create_app
from app.database import get_db, init_db


def make_client(tmp_path):
    class TestConfig:
        TESTING = True
        SECRET_KEY = "test-secret"
        DEBUG = False
        DATABASE = str(tmp_path / "status_notifications.sqlite3")

    app = create_app(TestConfig)
    with app.app_context():
        init_db()
        db = get_db()
        db.execute(
            "INSERT INTO users (full_name, email, password_hash, role) VALUES ('Citizen', 'citizen@example.com', 'x', 'citizen')"
        )
        db.execute(
            "INSERT INTO users (full_name, email, password_hash, role) VALUES ('Employee', 'employee@example.com', 'x', 'employee')"
        )
        db.execute(
            """INSERT INTO complaints
               (citizen_id, assigned_to, title, category, description)
               VALUES (1, 2, 'Damaged road', 'Road and potholes',
                       'A large pothole is blocking the road near the market.')"""
        )
        db.commit()

    client = app.test_client()
    with client.session_transaction() as session:
        session["user_id"] = 2
    return client, app


def test_status_change_notifies_the_complaint_owner(tmp_path):
    client, app = make_client(tmp_path)

    response = client.post(
        "/staff/complaints/1/status",
        data={"status": "under_review", "note": "Inspection scheduled"},
    )
    assert response.status_code == 302

    with app.app_context():
        db = get_db()
        notification = db.execute(
            "SELECT user_id, complaint_id, message, is_read FROM notifications"
        ).fetchone()

    assert notification["user_id"] == 1
    assert notification["complaint_id"] == 1
    assert "submitted to under review" in notification["message"]
    assert notification["is_read"] == 0


def test_status_change_notification_is_not_sent_when_transition_is_invalid(tmp_path):
    client, app = make_client(tmp_path)

    response = client.post(
        "/staff/complaints/1/status",
        data={"status": "resolved"},
    )
    assert response.status_code == 302

    with app.app_context():
        assert get_db().execute(
            "SELECT COUNT(*) FROM notifications"
        ).fetchone()[0] == 0

 
def test_resolution_requires_a_meaningful_note(tmp_path):
    client, app = make_client(tmp_path)
    with app.app_context():
        db = get_db()
        db.execute("UPDATE complaints SET status = 'in_progress' WHERE id = 1")
        db.commit()
    response = client.post("/staff/complaints/1/status", data={"status": "resolved", "note": "Fixed"}, follow_redirects=True)
    assert b"at least 20 characters" in response.data
    with app.app_context():
        db = get_db()
        assert db.execute("SELECT status FROM complaints WHERE id = 1").fetchone()[0] == "in_progress"
        assert db.execute("SELECT COUNT(*) FROM complaint_history").fetchone()[0] == 0
        assert db.execute("SELECT COUNT(*) FROM notifications").fetchone()[0] == 0


def test_resolution_note_is_saved_in_complaint_history(tmp_path):
    client, app = make_client(tmp_path)
    with app.app_context():
        db = get_db()
        db.execute("UPDATE complaints SET status = 'in_progress' WHERE id = 1")
        db.commit()
    note = "Pothole filled and road surface inspected."
    response = client.post("/staff/complaints/1/status", data={"status": "resolved", "note": note})
    assert response.status_code == 302
    with app.app_context():
        db = get_db()
        history = db.execute("SELECT note, old_status, new_status FROM complaint_history").fetchone()
        assert history["note"] == note
        assert history["old_status"] == "in_progress"
        assert history["new_status"] == "resolved"
        assert db.execute("SELECT status FROM complaints WHERE id = 1").fetchone()[0] == "resolved"
