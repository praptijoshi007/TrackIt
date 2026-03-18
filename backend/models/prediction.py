
from datetime import datetime, date

from backend.utils.db import db


class Prediction(db.Model):
    __tablename__ = "predictions"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    model_name = db.Column(db.String(50), nullable=False, default="Prophet")
    prediction_value = db.Column(db.Float, nullable=True)
    date = db.Column(db.Date, nullable=True)
    amount = db.Column(db.Float, nullable=True)
    lower = db.Column(db.Float, nullable=True)
    upper = db.Column(db.Float, nullable=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    def as_chart_point(self):
        if self.date and self.amount is not None:
            return {
                "date": self.date.isoformat(),
                "amount": float(self.amount),
                "lower": float(self.lower) if self.lower is not None else None,
                "upper": float(self.upper) if self.upper is not None else None,
            }
        return None

    def to_dict(self):
        return {
            "id": self.id,
            "user_id": self.user_id,
            "model_name": self.model_name,
            "prediction_value": self.prediction_value,
            "date": self.date.isoformat() if isinstance(self.date, date) else None,
            "amount": float(self.amount) if self.amount is not None else None,
            "lower": float(self.lower) if self.lower is not None else None,
            "upper": float(self.upper) if self.upper is not None else None,
            "created_at": self.created_at.isoformat() if isinstance(self.created_at, datetime) else None,
        }
