from app import create_app
from app.database import get_db, init_db


def make_client(tmp_path):
    class TestConfig:
        TESTING = True
        SECRET_KEY = "test-secret"
        DEBUG = False
        DATABASE = str(tmp_path / "filters.sqlite3")
    app = create_app(TestConfig)
    with app.app_context():
        init_db()
        db = get_db()
        db.execute("INSERT INTO users (full_name, email, password_hash, role) VALUES ('Citizen', 'citizen@example.com', 'x', 'citizen')")
        db.execute("INSERT INTO users (full_name, email, password_hash, role) VALUES ('Supervisor', 'supervisor@example.com', 'x', 'supervisor')")
        db.execute("INSERT INTO wards (name, area) VALUES ('Central Ward', 'City centre')")
        db.execute("INSERT INTO wards (name, area) VALUES ('North Ward', 'Northern area')")
        db.execute("INSERT INTO complaints (citizen_id, ward_id, title, category, description, status) VALUES (1, 1, 'Road pothole', 'Road and potholes', 'Large pothole near the school gate.', 'submitted')")
        db.execute("INSERT INTO complaints (citizen_id, ward_id, title, category, description, status) VALUES (1, 2, 'Water leak', 'Water supply', 'Water pipe leaking near the market.', 'in_progress')")
        db.commit()
    client = app.test_client()
    with client.session_transaction() as session:
        session["user_id"] = 2
    return client


def test_staff_can_search_complaints_by_title(tmp_path):
    response = make_client(tmp_path).get("/staff/complaints?q=Water")
    assert b"Water leak" in response.data
    assert b"Road pothole" not in response.data


def test_staff_can_filter_by_status_and_category(tmp_path):
    response = make_client(tmp_path).get("/staff/complaints?status=submitted&category=Road+and+potholes")
    assert b"Road pothole" in response.data
    assert b"Water leak" not in response.data


def test_staff_can_filter_complaints_by_ward(tmp_path):
    response = make_client(tmp_path).get("/staff/complaints?ward_id=1")
    assert response.status_code == 200
    assert b"Road pothole" in response.data
    assert b"Central Ward" in response.data
    assert b"Water leak" not in response.data


def test_invalid_ward_filter_returns_no_complaints(tmp_path):
    response = make_client(tmp_path).get("/staff/complaints?ward_id=not-a-number")
    assert response.status_code == 200
    assert b"No complaints match the selected filters." in response.data
