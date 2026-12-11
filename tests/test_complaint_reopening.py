from app import create_app
from app.database import get_db, init_db


def make_client(tmp_path):
    class TestConfig:
        TESTING = True
        SECRET_KEY = "test-secret"
        DEBUG = False
        DATABASE = str(tmp_path / "reopening.sqlite3")

    app = create_app(TestConfig)
    with app.app_context():
        init_db()
        db = get_db()
        db.execute("INSERT INTO users (full_name, email, password_hash, role) VALUES ('Citizen', 'citizen@example.com', 'x', 'citizen')")
        db.execute("INSERT INTO users (full_name, email, password_hash, role) VALUES ('Supervisor', 'supervisor@example.com', 'x', 'supervisor')")
        db.execute(
            "INSERT INTO complaints (citizen_id, title, category, description, status) VALUES (1, 'Street light still broken', 'Street lighting', 'The street light remains broken after the reported repair.', 'resolved')"
        )
        db.commit()

    client = app.test_client()
    with client.session_transaction() as session:
        session["user_id"] = 1
    return client, app


def test_citizen_can_reopen_recently_resolved_complaint(tmp_path):
    client, app = make_client(tmp_path)

    response = client.post("/citizen/complaints/1/reopen", data={"reason": "The street light is still broken after the repair visit."})
    assert response.status_code == 302

    with app.app_context():
        db = get_db()
        complaint = db.execute("SELECT status FROM complaints WHERE id = 1").fetchone()
        history = db.execute(
            "SELECT old_status, new_status, note FROM complaint_history WHERE complaint_id = 1"
        ).fetchone()
        notification = db.execute(
            "SELECT user_id, message FROM notifications WHERE complaint_id = 1"
        ).fetchone()

    assert complaint["status"] == "under_review"
    assert history["old_status"] == "resolved"
    assert history["new_status"] == "under_review"
    assert "Citizen requested reopening" in history["note"]
    assert "still broken after the repair visit" in history["note"]
    assert notification["user_id"] == 2
    assert "reopened" in notification["message"]


def test_citizen_cannot_reopen_complaint_after_seven_days(tmp_path):
    client, app = make_client(tmp_path)
    with app.app_context():
        get_db().execute(
            "UPDATE complaints SET updated_at = datetime('now', '-8 days') WHERE id = 1"
        )
        get_db().commit()

    response = client.post("/citizen/complaints/1/reopen", data={"reason": "The street light is still broken after the repair visit."}, follow_redirects=True)
    assert b"within 7 days" in response.data

    with app.app_context():
        assert get_db().execute("SELECT status FROM complaints WHERE id = 1").fetchone()["status"] == "resolved"


def test_citizen_cannot_reopen_after_submitting_feedback(tmp_path):
    client, app = make_client(tmp_path)
    with app.app_context():
        get_db().execute(
            "INSERT INTO feedback (complaint_id, citizen_id, rating, comment) VALUES (1, 1, 4, 'Thanks')"
        )
        get_db().commit()

    response = client.post("/citizen/complaints/1/reopen", data={"reason": "The street light is still broken after the repair visit."}, follow_redirects=True)
    assert b"submitted resolution feedback cannot be reopened" in response.data

    with app.app_context():
        assert get_db().execute("SELECT status FROM complaints WHERE id = 1").fetchone()["status"] == "resolved"


def test_citizen_cannot_reopen_another_users_complaint(tmp_path):
    client, app = make_client(tmp_path)
    with app.app_context():
        db = get_db()
        db.execute("INSERT INTO users (full_name, email, password_hash) VALUES ('Other Citizen', 'other@example.com', 'x')")
        db.execute(
            "INSERT INTO complaints (citizen_id, title, category, description, status) VALUES (3, 'Other issue', 'Drainage', 'Drainage remains blocked near the bus stop.', 'resolved')"
        )
        db.commit()

    assert client.post("/citizen/complaints/2/reopen", data={"reason": "The drainage problem is still not fixed after repair."}).status_code == 404


def test_reopening_requires_a_meaningful_reason(tmp_path):
    client, app = make_client(tmp_path)
    response = client.post("/citizen/complaints/1/reopen", data={"reason": "Still broken"}, follow_redirects=True)
    assert b"20 to 500 characters" in response.data
    with app.app_context():
        assert get_db().execute("SELECT status FROM complaints WHERE id = 1").fetchone()["status"] == "resolved"
