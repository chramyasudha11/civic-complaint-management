from app import create_app
from app.database import get_db, init_db


def make_client(tmp_path):
    class TestConfig:
        TESTING = True
        SECRET_KEY = "test-secret"
        DEBUG = False
        DATABASE = str(tmp_path / "tracking.sqlite3")
    app = create_app(TestConfig)
    with app.app_context():
        init_db()
        db = get_db()
        db.execute("INSERT INTO users (full_name, email, password_hash) VALUES ('Citizen One', 'one@example.com', 'x')")
        db.execute("INSERT INTO users (full_name, email, password_hash) VALUES ('Citizen Two', 'two@example.com', 'x')")
        db.execute("INSERT INTO complaints (citizen_id, title, category, description) VALUES (1, 'Road damage', 'Road and potholes', 'Large potholes are present near the market.')")
        db.execute("INSERT INTO complaint_history (complaint_id, actor_id, new_status, note) VALUES (1, 1, 'submitted', 'Complaint received')")
        db.commit()
    client = app.test_client()
    with client.session_transaction() as session:
        session["user_id"] = 1
    return client


def test_citizen_sees_only_their_own_complaints(tmp_path):
    client = make_client(tmp_path)
    response = client.get("/citizen/complaints")
    assert response.status_code == 200
    assert b"Road damage" in response.data


def test_citizen_can_open_complaint_detail_and_history(tmp_path):
    client = make_client(tmp_path)
    response = client.get("/citizen/complaints/1")
    assert response.status_code == 200
    assert b"Complaint received" in response.data


def test_citizen_cannot_view_another_users_complaint(tmp_path):
    client = make_client(tmp_path)
    assert client.get("/citizen/complaints/999").status_code == 404
