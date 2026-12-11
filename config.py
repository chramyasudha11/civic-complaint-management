import os


class Config:
    SECRET_KEY = os.environ.get("SECRET_KEY", "development-only-change-me")
    DEBUG = os.environ.get("FLASK_DEBUG", "0") == "1"
    DATABASE = os.environ.get("DATABASE_PATH", "instance/civic_complaints.sqlite3")
    UPLOAD_FOLDER = os.environ.get("UPLOAD_FOLDER", "instance/uploads")
    MAX_CONTENT_LENGTH = 5 * 1024 * 1024
    COMPLAINT_SLA_HOURS = int(os.environ.get('COMPLAINT_SLA_HOURS', '72'))
