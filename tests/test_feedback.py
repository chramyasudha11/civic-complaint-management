from app import create_app
from app.database import get_db, init_db


def make_client(tmp_path, status="resolved"):
    class TestConfig:
        TESTING = True
        SECRET_KEY = "test-secret"
        DEBUG = False
        DATABASE = str(tmp_path / "feedback.sqlite3")
    app = create_app(TestConfig)
    with app.app_context():
        init_db()
        db = get_db()
        db.execute("INSERT INTO users (full_name, email, password_hash) VALUES ('Citizen', 'citizen@example.com', 'x')")
        db.execute("INSERT INTO complaints (citizen_id, title, category, description, status) VALUES (1, 'Fixed street light', 'Street lighting', 'The street light outside the school was repaired.', ?)", (status,))
        db.commit()
    client = app.test_client()
    with client.session_transaction() as session:
        session["user_id"] = 1
    return client, app


def test_citizen_can_rate_resolved_complaint(tmp_path):
    client, app = make_client(tmp_path)
    response = client.post("/citizen/complaints/1/feedback", data={"rating": "5", "comment": "Resolved quickly."})
    assert response.status_code == 302
    with app.app_context():
        row = get_db().execute("SELECT rating, comment FROM feedback WHERE complaint_id = 1").fetchone()
    assert row["rating"] == 5
    assert row["comment"] == "Resolved quickly."


def test_feedback_is_rejected_before_resolution(tmp_path):
    client, app = make_client(tmp_path, "in_progress")
    response = client.post("/citizen/complaints/1/feedback", data={"rating": "4"}, follow_redirects=True)
    assert b"available after a complaint is resolved" in response.data
    with app.app_context():
        assert get_db().execute("SELECT COUNT(*) FROM feedback").fetchone()[0] == 0
