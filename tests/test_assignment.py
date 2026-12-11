from app import create_app
from app.database import get_db, init_db


def make_supervisor_client(tmp_path):
    class TestConfig:
        TESTING = True
        SECRET_KEY = "test-secret"
        DEBUG = False
        DATABASE = str(tmp_path / "assignment.sqlite3")
        MAX_ACTIVE_COMPLAINTS_PER_EMPLOYEE = 2
    app = create_app(TestConfig)
    with app.app_context():
        init_db()
        db = get_db()
        db.execute("INSERT INTO users (full_name, email, password_hash, role) VALUES ('Citizen', 'citizen@example.com', 'x', 'citizen')")
        db.execute("INSERT INTO users (full_name, email, password_hash, role) VALUES ('Supervisor', 'supervisor@example.com', 'x', 'supervisor')")
        db.execute("INSERT INTO users (full_name, email, password_hash, role) VALUES ('Employee', 'employee@example.com', 'x', 'employee')")
        db.execute("INSERT INTO complaints (citizen_id, title, category, description) VALUES (1, 'Blocked drain', 'Drainage', 'Drain is blocked outside the community hall.')")
        db.commit()
    client = app.test_client()
    with client.session_transaction() as session:
        session["user_id"] = 2
    return client, app


def test_supervisor_can_assign_complaint_and_notify_employee(tmp_path):
    client, app = make_supervisor_client(tmp_path)
    response = client.post("/staff/complaints/1/assign", data={"employee_id": "3"})
    assert response.status_code == 302
    with app.app_context():
        complaint = get_db().execute("SELECT assigned_to FROM complaints WHERE id = 1").fetchone()
        notification = get_db().execute("SELECT user_id, message FROM notifications WHERE complaint_id = 1").fetchone()
        history = get_db().execute("SELECT note FROM complaint_history WHERE complaint_id = 1").fetchone()
    assert complaint["assigned_to"] == 3
    assert notification["user_id"] == 3
    assert "assigned" in notification["message"]
    assert "assigned" in history["note"]


def test_supervisor_cannot_assign_to_citizen_account(tmp_path):
    client, app = make_supervisor_client(tmp_path)
    response = client.post("/staff/complaints/1/assign", data={"employee_id": "1"}, follow_redirects=True)
    assert b"Choose an active employee" in response.data
    with app.app_context():
        assert get_db().execute("SELECT assigned_to FROM complaints WHERE id = 1").fetchone()[0] is None


def test_reassignment_notifies_previous_employee_and_citizen(tmp_path):
    client, app = make_supervisor_client(tmp_path)
    with app.app_context():
        db = get_db()
        db.execute("INSERT INTO users (full_name, email, password_hash, role) VALUES ('Second Employee', 'second@example.com', 'x', 'employee')")
        db.execute("UPDATE complaints SET assigned_to = 3 WHERE id = 1")
        db.commit()

    response = client.post("/staff/complaints/1/assign", data={"employee_id": "4"})
    assert response.status_code == 302
    with app.app_context():
        db = get_db()
        assert db.execute("SELECT assigned_to FROM complaints WHERE id = 1").fetchone()[0] == 4
        notices = db.execute("SELECT user_id, message FROM notifications WHERE complaint_id = 1 ORDER BY id").fetchall()
        history = db.execute("SELECT note FROM complaint_history WHERE complaint_id = 1 ORDER BY id DESC LIMIT 1").fetchone()
    assert [row["user_id"] for row in notices] == [4, 3, 1]
    assert "reassigned" in notices[1]["message"]
    assert "assigned" in notices[2]["message"]
    assert "reassigned from employee #3 to employee #4" in history["note"]


def test_assigning_same_employee_does_not_create_duplicate_history_or_notifications(tmp_path):
    client, app = make_supervisor_client(tmp_path)
    client.post("/staff/complaints/1/assign", data={"employee_id": "3"})
    with app.app_context():
        db = get_db()
        before_notifications = db.execute("SELECT COUNT(*) FROM notifications").fetchone()[0]
        before_history = db.execute("SELECT COUNT(*) FROM complaint_history").fetchone()[0]

    response = client.post("/staff/complaints/1/assign", data={"employee_id": "3"})
    assert response.status_code == 302
    with app.app_context():
        db = get_db()
        assert db.execute("SELECT COUNT(*) FROM notifications").fetchone()[0] == before_notifications
        assert db.execute("SELECT COUNT(*) FROM complaint_history").fetchone()[0] == before_history


def test_assignment_is_rejected_when_employee_reaches_workload_limit(tmp_path):
    client, app = make_supervisor_client(tmp_path)
    with app.app_context():
        db = get_db()
        db.execute("INSERT INTO users (full_name, email, password_hash, role) VALUES ('Second Employee', 'second@example.com', 'x', 'employee')")
        db.execute("INSERT INTO complaints (citizen_id, assigned_to, title, category, description) VALUES (1, 4, 'Street light', 'Electrical', 'Street light is not working.')")
        db.execute("INSERT INTO complaints (citizen_id, assigned_to, title, category, description) VALUES (1, 4, 'Water leak', 'Water', 'Water leak near the school.')")
        db.commit()
    response = client.post("/staff/complaints/1/assign", data={"employee_id": "4"}, follow_redirects=True)
    assert b"workload limit" in response.data
    with app.app_context():
        assert get_db().execute("SELECT assigned_to FROM complaints WHERE id = 1").fetchone()[0] is None

def test_resolved_complaints_do_not_count_toward_employee_capacity(tmp_path):
    client, app = make_supervisor_client(tmp_path)
    with app.app_context():
        db = get_db()
        db.execute("INSERT INTO users (full_name, email, password_hash, role) VALUES ('Second Employee', 'second@example.com', 'x', 'employee')")
        db.execute("INSERT INTO complaints (citizen_id, assigned_to, title, category, description, status) VALUES (1, 4, 'Resolved task', 'Road', 'Already fixed.', 'resolved')")
        db.execute("INSERT INTO complaints (citizen_id, assigned_to, title, category, description) VALUES (1, 4, 'Active task', 'Road', 'Needs repair.')")
        db.commit()
    response = client.post("/staff/complaints/1/assign", data={"employee_id": "4"})
    assert response.status_code == 302
    with app.app_context():
        assert get_db().execute("SELECT assigned_to FROM complaints WHERE id = 1").fetchone()[0] == 4

def test_assignment_board_filters_by_search_status_and_assignment_state(tmp_path):
    client, app = make_supervisor_client(tmp_path)
    with app.app_context():
        db = get_db()
        db.execute(
            "INSERT INTO complaints (citizen_id, title, category, description, status) VALUES (1, 'Street light outage', 'Electrical', 'Street light is broken near the park.', 'submitted')"
        )
        db.execute(
            "INSERT INTO complaints (citizen_id, assigned_to, title, category, description, status) VALUES (1, 3, 'Water supply issue', 'Water', 'No water supply in the lane.', 'in_progress')"
        )
        db.commit()

    response = client.get("/staff/assignments?q=Street&status=submitted&assignment=unassigned")
    assert b"Street light outage" in response.data
    assert b"Water supply issue" not in response.data
    assert b"Title or complaint reference" in response.data


def test_assignment_board_ignores_invalid_filter_values(tmp_path):
    client, _app = make_supervisor_client(tmp_path)
    response = client.get("/staff/assignments?status=invalid&assignment=unknown")
    assert response.status_code == 200
    assert b"Blocked drain" in response.data
