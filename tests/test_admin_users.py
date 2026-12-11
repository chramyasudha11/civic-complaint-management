from app import create_app
from app.database import get_db, init_db
from werkzeug.security import check_password_hash


def test_admin_can_create_employee_account_with_hashed_password(tmp_path):
    class TestConfig:
        TESTING = True
        SECRET_KEY = "test-secret"
        DEBUG = False
        DATABASE = str(tmp_path / "staff-users.sqlite3")
    app = create_app(TestConfig)
    with app.app_context():
        init_db()
        get_db().execute("INSERT INTO users (full_name, email, password_hash, role) VALUES ('Admin', 'admin@example.com', 'x', 'admin')")
        get_db().commit()
    client = app.test_client()
    with client.session_transaction() as session:
        session["user_id"] = 1
    response = client.post("/admin/users", data={"full_name": "New Employee", "email": "employee@example.com", "password": "long-secure-password", "role": "employee"})
    assert response.status_code == 302
    with app.app_context():
        row = get_db().execute("SELECT role, password_hash FROM users WHERE email = 'employee@example.com'").fetchone()
    assert row["role"] == "employee"
    assert check_password_hash(row["password_hash"], "long-secure-password")


def test_admin_cannot_create_privileged_admin_through_staff_form(tmp_path):
    class TestConfig:
        TESTING = True
        SECRET_KEY = "test-secret"
        DEBUG = False
        DATABASE = str(tmp_path / "staff-role.sqlite3")
    app = create_app(TestConfig)
    with app.app_context():
        init_db()
        get_db().execute("INSERT INTO users (full_name, email, password_hash, role) VALUES ('Admin', 'admin@example.com', 'x', 'admin')")
        get_db().commit()
    client = app.test_client()
    with client.session_transaction() as session:
        session["user_id"] = 1
    response = client.post("/admin/users", data={"full_name": "Other Admin", "email": "other@example.com", "password": "long-secure-password", "role": "admin"}, follow_redirects=True)
    assert b"Choose employee or supervisor" in response.data
    with app.app_context():
        assert get_db().execute("SELECT COUNT(*) FROM users WHERE email = 'other@example.com'").fetchone()[0] == 0


def test_admin_can_search_staff_by_name_and_filter_by_role(tmp_path):
    class TestConfig:
        TESTING = True
        SECRET_KEY = "test-secret"
        DEBUG = False
        DATABASE = str(tmp_path / "staff-search.sqlite3")
    app = create_app(TestConfig)
    with app.app_context():
        init_db()
        db = get_db()
        db.execute("INSERT INTO users (full_name, email, password_hash, role) VALUES ('Admin', 'admin@example.com', 'x', 'admin')")
        db.execute("INSERT INTO users (full_name, email, password_hash, role) VALUES ('Alice Employee', 'alice@example.com', 'x', 'employee')")
        db.execute("INSERT INTO users (full_name, email, password_hash, role) VALUES ('Bob Supervisor', 'bob@example.com', 'x', 'supervisor')")
        db.commit()
    client = app.test_client()
    with client.session_transaction() as session:
        session["user_id"] = 1
    response = client.get("/admin/users?q=alice&role=employee")
    assert b"Alice Employee" in response.data
    assert b"Bob Supervisor" not in response.data
    assert b"admin@example.com" not in response.data


def test_admin_staff_directory_excludes_citizen_accounts(tmp_path):
    class TestConfig:
        TESTING = True
        SECRET_KEY = "test-secret"
        DEBUG = False
        DATABASE = str(tmp_path / "staff-directory-roles.sqlite3")
    app = create_app(TestConfig)
    with app.app_context():
        init_db()
        db = get_db()
        db.execute("INSERT INTO users (full_name, email, password_hash, role) VALUES ('Admin', 'admin@example.com', 'x', 'admin')")
        db.execute("INSERT INTO users (full_name, email, password_hash, role) VALUES ('Citizen', 'citizen@example.com', 'x', 'citizen')")
        db.commit()
    client = app.test_client()
    with client.session_transaction() as session:
        session["user_id"] = 1
    response = client.get("/admin/users")
    assert b"citizen@example.com" not in response.data


def test_admin_can_update_employee_contact_details(tmp_path):
    class TestConfig:
        TESTING = True
        SECRET_KEY = "test-secret"
        DEBUG = False
        DATABASE = str(tmp_path / "staff-update.sqlite3")
    app = create_app(TestConfig)
    with app.app_context():
        init_db()
        db = get_db()
        db.execute("INSERT INTO users (full_name, email, password_hash, role) VALUES ('Admin', 'admin@example.com', 'x', 'admin')")
        db.execute("INSERT INTO users (full_name, email, password_hash, role) VALUES ('Old Name', 'old@example.com', 'x', 'employee')")
        db.commit()
    client = app.test_client()
    with client.session_transaction() as session:
        session["user_id"] = 1
    response = client.post("/admin/users/2/update", data={"full_name": "Updated Name", "email": "updated@example.com"})
    assert response.status_code == 302
    with app.app_context():
        row = get_db().execute("SELECT full_name, email, role FROM users WHERE id = 2").fetchone()
    assert row["full_name"] == "Updated Name"
    assert row["email"] == "updated@example.com"
    assert row["role"] == "employee"


def test_admin_cannot_edit_citizen_through_staff_editor(tmp_path):
    class TestConfig:
        TESTING = True
        SECRET_KEY = "test-secret"
        DEBUG = False
        DATABASE = str(tmp_path / "staff-update-role-guard.sqlite3")
    app = create_app(TestConfig)
    with app.app_context():
        init_db()
        db = get_db()
        db.execute("INSERT INTO users (full_name, email, password_hash, role) VALUES ('Admin', 'admin@example.com', 'x', 'admin')")
        db.execute("INSERT INTO users (full_name, email, password_hash, role) VALUES ('Citizen', 'citizen@example.com', 'x', 'citizen')")
        db.commit()
    client = app.test_client()
    with client.session_transaction() as session:
        session["user_id"] = 1
    response = client.post("/admin/users/2/update", data={"full_name": "Changed", "email": "changed@example.com"}, follow_redirects=True)
    assert b"Only existing employee or supervisor" in response.data
    with app.app_context():
        assert get_db().execute("SELECT email FROM users WHERE id = 2").fetchone()["email"] == "citizen@example.com"


def test_admin_staff_directory_paginates_and_preserves_role_search(tmp_path):
    class TestConfig:
        TESTING = True
        SECRET_KEY = "test-secret"
        DEBUG = False
        DATABASE = str(tmp_path / "staff-pagination.sqlite3")
    app = create_app(TestConfig)
    with app.app_context():
        init_db()
        db = get_db()
        db.execute("INSERT INTO users (full_name, email, password_hash, role) VALUES ('Admin', 'admin@example.com', 'x', 'admin')")
        for number in range(12):
            db.execute(
                "INSERT INTO users (full_name, email, password_hash, role) VALUES (?, ?, 'x', 'employee')",
                (f"Employee {number:02d}", f"employee{number:02d}@example.com"),
            )
        db.commit()
    client = app.test_client()
    with client.session_transaction() as session:
        session["user_id"] = 1

    first_page = client.get("/admin/users?q=Employee&role=employee")
    assert b"Employee 09" in first_page.data
    assert b"Employee 10" not in first_page.data
    assert b"Showing 10 of 12 staff accounts" in first_page.data
    assert b"page=2" in first_page.data
    second_page = client.get("/admin/users?q=Employee&role=employee&page=2")
    assert b"Employee 11" in second_page.data
    assert b"Employee 10" in second_page.data
    assert b"Employee 09" not in second_page.data


def test_admin_staff_directory_clamps_out_of_range_page(tmp_path):
    class TestConfig:
        TESTING = True
        SECRET_KEY = "test-secret"
        DEBUG = False
        DATABASE = str(tmp_path / "staff-page-clamp.sqlite3")
    app = create_app(TestConfig)
    with app.app_context():
        init_db()
        db = get_db()
        db.execute("INSERT INTO users (full_name, email, password_hash, role) VALUES ('Admin', 'admin@example.com', 'x', 'admin')")
        db.execute("INSERT INTO users (full_name, email, password_hash, role) VALUES ('Employee', 'employee@example.com', 'x', 'employee')")
        db.commit()
    client = app.test_client()
    with client.session_transaction() as session:
        session["user_id"] = 1
    response = client.get("/admin/users?page=500")
    assert b"Employee" in response.data
    assert b"Page 1 of 1" in response.data
