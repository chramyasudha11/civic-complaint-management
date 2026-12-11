from io import BytesIO

from app import create_app
from app.database import get_db, init_db


def make_client(tmp_path):
    class TestConfig:
        TESTING = True
        SECRET_KEY = "test-secret"
        DEBUG = False
        DATABASE = str(tmp_path / "attachments.sqlite3")
        UPLOAD_FOLDER = str(tmp_path / "uploads")
        MAX_CONTENT_LENGTH = 5 * 1024 * 1024
    app = create_app(TestConfig)
    with app.app_context():
        init_db()
        db = get_db()
        db.execute("INSERT INTO users (full_name, email, password_hash) VALUES ('Citizen', 'citizen@example.com', 'x')")
        db.execute("INSERT INTO complaints (citizen_id, title, category, description) VALUES (1, 'Broken light', 'Street lighting', 'The light beside the school is not working.')")
        db.commit()
    client = app.test_client()
    with client.session_transaction() as session:
        session["user_id"] = 1
    return client, app


def test_citizen_can_upload_and_download_own_evidence(tmp_path):
    client, app = make_client(tmp_path)
    response = client.post("/citizen/complaints/1/attachments", data={
        "file": (BytesIO(b"fake image bytes"), "street-light.jpg")
    }, content_type="multipart/form-data")
    assert response.status_code == 302
    with app.app_context():
        attachment_id = get_db().execute("SELECT id FROM attachments").fetchone()[0]
    download = client.get(f"/attachments/{attachment_id}")
    assert download.status_code == 200
    assert download.data == b"fake image bytes"


def test_upload_rejects_unsupported_file_extension(tmp_path):
    client, app = make_client(tmp_path)
    response = client.post("/citizen/complaints/1/attachments", data={
        "file": (BytesIO(b"not allowed"), "script.exe")
    }, content_type="multipart/form-data", follow_redirects=True)
    assert b"Only JPG, PNG, and PDF" in response.data
    with app.app_context():
        assert get_db().execute("SELECT COUNT(*) FROM attachments").fetchone()[0] == 0


def test_citizen_cannot_download_another_users_attachment(tmp_path):
    client, app = make_client(tmp_path)
    with app.app_context():
        db = get_db()
        db.execute("INSERT INTO users (full_name, email, password_hash) VALUES ('Other', 'other@example.com', 'x')")
        db.execute("INSERT INTO attachments (complaint_id, uploader_id, original_filename, stored_filename) VALUES (1, 2, 'proof.pdf', 'missing.pdf')")
        db.commit()
    assert client.get("/attachments/1").status_code == 404
