from flask import Flask, jsonify, render_template
from config import Config


def create_app(config_class=Config):
    app = Flask(__name__)
    app.config.from_object(config_class)

    @app.get("/")
    def index():
        return render_template("index.html", title="Civic Complaint Management")

    @app.get("/health")
    def health():
        return jsonify(status="ok", application="civic-complaint-management")

    return app
