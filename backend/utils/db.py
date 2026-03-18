import os

from flask_sqlalchemy import SQLAlchemy
from sqlalchemy import text

db = SQLAlchemy()

def init_db(app):
    # Build absolute path for finance.db inside instance/
    BASE_DIR = os.path.abspath(os.path.dirname(__file__))
    DB_PATH = os.path.join(BASE_DIR, "../../instance/finance_tracker.db")

    app.config['SQLALCHEMY_DATABASE_URI'] = f"sqlite:///{os.path.abspath(DB_PATH)}"
    app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

    db.init_app(app)
    with app.app_context():
        from backend.models import User, Transaction, Prediction
        db.create_all()

    return db


def ensure_prediction_schema():
    """
    Make sure the predictions table has all expected columns.
    Works for existing SQLite databases without running migrations.
    """
    try:
        table_exists = db.session.execute(
            text("SELECT name FROM sqlite_master WHERE type='table' AND name='predictions';")
        ).fetchone()
    except Exception:
        return

    if not table_exists:
        return

    columns = {
        row[1]
        for row in db.session.execute(text("PRAGMA table_info(predictions);")).fetchall()
    }

    required_columns = {
        "model_name": "TEXT DEFAULT 'Prophet'",
        "prediction_value": "FLOAT",
        "date": "DATE",
        "amount": "FLOAT",
        "lower": "FLOAT",
        "upper": "FLOAT",
        "created_at": "DATETIME",
    }

    altered = False
    for column, ddl in required_columns.items():
        if column not in columns:
            db.session.execute(text(f"ALTER TABLE predictions ADD COLUMN {column} {ddl};"))
            altered = True

    if altered:
        db.session.commit()
