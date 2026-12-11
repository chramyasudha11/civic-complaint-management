from app import create_app
from app.database import get_db, init_db


def test_supervisor_sees_employee_workload_totals(tmp_path):
    class TestConfig:
        TESTING = True
        SECRET_KEY = "test-secret"
        DEBUG = False
        DATABASE = str(tmp_path / "workload.sqlite3")
    app = create_app(TestConfig)
    with app.app_context():
        init_db()
        db = get_db()
        db.execute("INSERT INTO users (full_name, email, password_hash, role) VALUES ('Citizen', 'citizen@example.com', 'x', 'citizen')")
        db.execute("INSERT INTO users (full_name, email, password_hash, role) VALUES ('Supervisor', 'supervisor@example.com', 'x', 'supervisor')")
        db.execute("INSERT INTO users (full_name, email, password_hash, role) VALUES ('Employee', 'employee@example.com', 'x', 'employee')")
        db.execute("INSERT INTO complaints (citizen_id, assigned_to, title, category, description, priority) VALUES (1, 3, 'Urgent road', 'Other', 'Road needs urgent attention.', 'urgent')")
        db.execute("INSERT INTO complaints (citizen_id, assigned_to, title, category, description) VALUES (1, 3, 'Water issue', 'Other', 'Water issue near the park entrance.')")
        db.commit()
    client = app.test_client()
    with client.session_transaction() as session:
        session["user_id"] = 2
    response = client.get("/staff/workload")
    assert response.status_code == 200
    assert b"Employee" in response.data
    assert b"Urgent complaints" in response.data
    assert b"2" in response.data
