import sqlite3
from pathlib import Path

import click
from flask import current_app, g


def get_db():
    if "db" not in g:
        database_path = current_app.config["DATABASE"]
        if database_path != ":memory:":
            Path(database_path).parent.mkdir(parents=True, exist_ok=True)
        g.db = sqlite3.connect(database_path)
        g.db.row_factory = sqlite3.Row
        g.db.execute("PRAGMA foreign_keys = ON")
    return g.db


def close_db(_error=None):
    database = g.pop("db", None)
    if database is not None:
        database.close()


def init_db():
    database = get_db()
    schema_path = Path(__file__).with_name("schema.sql")
    database.executescript(schema_path.read_text(encoding="utf-8"))
    complaint_columns = {row["name"] for row in database.execute("PRAGMA table_info(complaints)")}
    if "due_at" not in complaint_columns:
        database.execute("ALTER TABLE complaints ADD COLUMN due_at TEXT")
    if "escalated_at" not in complaint_columns:
        database.execute("ALTER TABLE complaints ADD COLUMN escalated_at TEXT")
    database.commit()


def init_app(app):
    app.teardown_appcontext(close_db)

    @app.cli.command("init-db")
    def init_db_command():
        init_db()
        click.echo("Initialized the civic complaint database.")
