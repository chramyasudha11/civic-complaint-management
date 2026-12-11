from app import create_app
from app.database import get_db, init_db


def test_supervisor_analytics_summarizes_complaints_and_feedback(tmp_path):
    class TestConfig:
        TESTING = True
        SECRET_KEY = "test-secret"
        DEBUG = False
        DATABASE = str(tmp_path / "analytics.sqlite3")
    app = create_app(TestConfig)
    with app.app_context():
        init_db()
        db = get_db()
        db.execute("INSERT INTO users (full_name, email, password_hash, role) VALUES ('Citizen', 'citizen@example.com', 'x', 'citizen')")
        db.execute("INSERT INTO users (full_name, email, password_hash, role) VALUES ('Supervisor', 'supervisor@example.com', 'x', 'supervisor')")
        db.execute("INSERT INTO wards (name, area) VALUES ('Central Ward', 'City centre')")
        db.execute("INSERT INTO departments (name, description) VALUES ('Public Works', 'Road and infrastructure services')")
        db.execute("INSERT INTO complaints (citizen_id, department_id, ward_id, title, category, description, status, priority) VALUES (1, 1, 1, 'Road issue', 'Road and potholes', 'Road is damaged near the bus stop.', 'resolved', 'urgent')")
        db.execute("UPDATE complaints SET due_at = '2000-01-01 00:00:00', updated_at = '2000-01-02 00:00:00' WHERE id = 1")
        db.execute("INSERT INTO feedback (complaint_id, citizen_id, rating, comment) VALUES (1, 1, 5, 'Good')")
        db.commit()
    client = app.test_client()
    with client.session_transaction() as session:
        session["user_id"] = 2
    response = client.get("/staff/analytics")
    assert response.status_code == 200
    assert b"Total complaints" in response.data
    assert b"Average citizen rating" in response.data
    assert b"Road and potholes" in response.data
    assert b"Ward-level service demand" in response.data
    assert b"Department performance" in response.data
    assert b"Public Works" in response.data
    assert b"100.0%" in response.data
    assert b"Monthly complaint trends" in response.data
    assert b"Overdue open complaints" in response.data
    assert b"Resolved after target" in response.data
    assert b"Average resolution time" in response.data
    assert b"Submitted" in response.data
    assert b"Central Ward" in response.data
    assert b"<td>1</td>" in response.data


def test_citizen_cannot_access_analytics(tmp_path):
    class TestConfig:
        TESTING = True
        SECRET_KEY = "test-secret"
        DEBUG = False
        DATABASE = str(tmp_path / "analytics-access.sqlite3")
    app = create_app(TestConfig)
    with app.app_context():
        init_db()
        get_db().execute("INSERT INTO users (full_name, email, password_hash, role) VALUES ('Citizen', 'citizen@example.com', 'x', 'citizen')")
        get_db().commit()
    client = app.test_client()
    with client.session_transaction() as session:
        session["user_id"] = 1
    assert client.get("/staff/analytics").status_code == 403


def test_analytics_breaks_down_feedback_by_department(tmp_path):
    class TestConfig:
        TESTING = True
        SECRET_KEY = "test-secret"
        DEBUG = False
        DATABASE = str(tmp_path / "department-feedback.sqlite3")
    app = create_app(TestConfig)
    with app.app_context():
        init_db()
        db = get_db()
        db.execute("INSERT INTO users (full_name, email, password_hash, role) VALUES ('Citizen', 'citizen@example.com', 'x', 'citizen')")
        db.execute("INSERT INTO users (full_name, email, password_hash, role) VALUES ('Supervisor', 'supervisor@example.com', 'x', 'supervisor')")
        db.execute("INSERT INTO departments (name, description) VALUES ('Public Works', 'Road services')")
        db.execute("INSERT INTO complaints (citizen_id, department_id, title, category, description) VALUES (1, 1, 'Road repair', 'Road and potholes', 'Road surface is damaged near the bus stop.')")
        db.execute("INSERT INTO complaints (citizen_id, title, category, description) VALUES (1, 'Unassigned repair', 'Other', 'A public facility needs attention.')")
        db.execute("INSERT INTO complaints (citizen_id, department_id, title, category, description) VALUES (1, 1, 'Second road repair', 'Road and potholes', 'Another road needs repair.')")
        db.execute("INSERT INTO feedback (complaint_id, citizen_id, rating, comment) VALUES (1, 1, 5, 'Good repair')")
        db.execute("INSERT INTO feedback (complaint_id, citizen_id, rating, comment) VALUES (3, 1, 1, 'Still not fixed')")
        db.execute("INSERT INTO feedback (complaint_id, citizen_id, rating, comment) VALUES (2, 1, 3, 'Average')")
        db.commit()
    client = app.test_client()
    with client.session_transaction() as session:
        session["user_id"] = 2
    response = client.get("/staff/analytics")
    assert response.status_code == 200
    assert b"Citizen feedback by department" in response.data
    assert b"Public Works" in response.data
    assert b"3.0 / 5" in response.data
    assert b"Low ratings (1" in response.data
    assert b"Unassigned department" in response.data
    assert b"Average rating" in response.data
