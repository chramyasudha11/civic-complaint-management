from app import create_app
from app.database import get_db, init_db


def make_supervisor(tmp_path):
    class TestConfig:
        TESTING = True
        SECRET_KEY = "test-secret"
        DEBUG = False
        DATABASE = str(tmp_path / "export.sqlite3")
    app = create_app(TestConfig)
    with app.app_context():
        init_db()
        db = get_db()
        db.execute("INSERT INTO users (full_name, email, password_hash, role) VALUES ('Citizen', 'citizen@example.com', 'x', 'citizen')")
        db.execute("INSERT INTO users (full_name, email, password_hash, role) VALUES ('Supervisor', 'supervisor@example.com', 'x', 'supervisor')")
        db.execute("INSERT INTO complaints (citizen_id, title, category, description) VALUES (1, 'Road issue', 'Road and potholes', 'Road damage near the school.')")
        db.commit()
    client = app.test_client()
    with client.session_transaction() as session:
        session["user_id"] = 2
    return client


def test_supervisor_can_export_complaints_as_csv(tmp_path):
    response = make_supervisor(tmp_path).get("/staff/reports/complaints.csv")
    assert response.status_code == 200
    assert "text/csv" in response.headers["Content-Type"]
    assert b"Road issue" in response.data
    assert b"Citizen email" in response.data


def test_anonymous_user_cannot_export_reports(tmp_path):
    class TestConfig:
        TESTING = True
        SECRET_KEY = "test-secret"
        DEBUG = False
        DATABASE = str(tmp_path / "export-anon.sqlite3")
    app = create_app(TestConfig)
    with app.app_context():
        init_db()
    assert app.test_client().get("/staff/reports/complaints.csv").status_code == 302


def test_supervisor_can_export_complaint_audit_history(tmp_path):
    client = make_supervisor(tmp_path)
    with client.application.app_context():
        db = get_db()
        db.execute(
            "INSERT INTO complaint_history (complaint_id, actor_id, old_status, new_status, note) VALUES (1, 2, 'submitted', 'under_review', 'Supervisor reviewed the report.')"
        )
        db.commit()
    response = client.get("/staff/reports/history.csv")
    assert response.status_code == 200
    assert "text/csv" in response.headers["Content-Type"]
    assert b"Event reference" in response.data
    assert b"Supervisor reviewed the report." in response.data
    assert b"Road issue" in response.data


def test_citizen_cannot_export_complaint_audit_history(tmp_path):
    client = make_supervisor(tmp_path)
    with client.application.app_context():
        db = get_db()
        db.execute("INSERT INTO users (full_name, email, password_hash, role) VALUES ('Other Citizen', 'other@example.com', 'x', 'citizen')")
        db.commit()
    with client.session_transaction() as session:
        session["user_id"] = 1
    assert client.get("/staff/reports/history.csv").status_code == 403


def test_supervisor_can_export_citizen_feedback(tmp_path):
    client = make_supervisor(tmp_path)
    with client.application.app_context():
        db = get_db()
        db.execute("INSERT INTO feedback (complaint_id, citizen_id, rating, comment) VALUES (1, 1, 5, 'Excellent repair work.')")
        db.commit()
    response = client.get("/staff/reports/feedback.csv")
    assert response.status_code == 200
    assert "text/csv" in response.headers["Content-Type"]
    assert b"Excellent repair work." in response.data
    assert b"Feedback reference" in response.data


def test_citizen_cannot_export_feedback_report(tmp_path):
    client = make_supervisor(tmp_path)
    with client.session_transaction() as session:
        session["user_id"] = 1
    assert client.get("/staff/reports/feedback.csv").status_code == 403


def test_feedback_export_neutralizes_spreadsheet_formulas(tmp_path):
    client = make_supervisor(tmp_path)
    with client.application.app_context():
        db = get_db()
        db.execute("INSERT INTO feedback (complaint_id, citizen_id, rating, comment) VALUES (1, 1, 5, ?)", ('=HYPERLINK("https://example.com")',))
        db.commit()
    response = client.get("/staff/reports/feedback.csv")
    assert b"'=HYPERLINK" in response.data
