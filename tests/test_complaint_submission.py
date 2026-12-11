from app import create_app
from app.database import get_db, init_db


def make_client(tmp_path):
    class TestConfig:
        TESTING = True
        SECRET_KEY = "test-secret"
        DEBUG = False
        DATABASE = str(tmp_path / "complaints.sqlite3")
    app = create_app(TestConfig)
    with app.app_context():
        init_db()
        db = get_db()
        db.execute("INSERT INTO users (full_name, email, password_hash) VALUES (?, ?, ?)", ("Citizen", "citizen@example.com", "hash"))
        db.execute("INSERT INTO wards (name, area) VALUES (?, ?)", ("Ward 1", "Central"))
        db.commit()
    client = app.test_client()
    client.post("/login", data={"email": "citizen@example.com", "password": "not-a-real-hash"})
    with client.session_transaction() as session:
        session["user_id"] = 1
    return client, app


def test_valid_complaint_is_saved_with_initial_history(tmp_path):
    client, app = make_client(tmp_path)
    response = client.post("/citizen/complaints/new", data={
        "title": "Broken street light", "category": "Street lighting",
        "description": "The street light near the bus stop has not worked for three nights.", "ward_id": "1"
    })
    assert response.status_code == 302
    with app.app_context():
        row = get_db().execute("SELECT title, status, ward_id FROM complaints").fetchone()
        history = get_db().execute("SELECT new_status FROM complaint_history").fetchone()
    assert row["title"] == "Broken street light"
    assert row["status"] == "submitted"
    assert row["ward_id"] == 1
    assert history["new_status"] == "submitted"


def test_short_complaint_description_is_rejected(tmp_path):
    client, _app = make_client(tmp_path)
    response = client.post("/citizen/complaints/new", data={
        "title": "Broken road", "category": "Road and potholes", "description": "Bad"
    }, follow_redirects=True)
    assert b"between 20 and 5000 characters" in response.data
