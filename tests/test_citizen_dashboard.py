from app import create_app
from app.database import get_db, init_db


def test_citizen_dashboard_shows_summary_and_recent_complaints(tmp_path):
    class TestConfig:
        TESTING = True
        SECRET_KEY = "test-secret"
        DEBUG = False
        DATABASE = str(tmp_path / "citizen-dashboard.sqlite3")
    app = create_app(TestConfig)
    with app.app_context():
        init_db()
        db = get_db()
        db.execute("INSERT INTO users (full_name, email, password_hash) VALUES ('Citizen', 'citizen@example.com', 'x')")
        db.execute("INSERT INTO complaints (citizen_id, title, category, description, status) VALUES (1, 'Road issue', 'Other', 'A road issue near the local school.', 'resolved')")
        db.execute("INSERT INTO complaints (citizen_id, title, category, description, status) VALUES (1, 'Water issue', 'Other', 'A water issue near the local school.', 'submitted')")
        db.commit()
    client = app.test_client()
    with client.session_transaction() as session:
        session["user_id"] = 1
    response = client.get("/citizen/")
    assert response.status_code == 200
    assert b"Total complaints" in response.data
    assert b"Water issue" in response.data
    assert b"Road issue" in response.data
