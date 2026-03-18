from datetime import datetime

from backend.utils.db import db


class Reminder(db.Model):
    __tablename__ = "reminders"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    title = db.Column(db.String(150), nullable=False)
    notes = db.Column(db.Text, nullable=True)
    due_at = db.Column(db.DateTime, nullable=False)
    completed = db.Column(db.Boolean, default=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    def to_dict(self):
        from datetime import timedelta
        # Convert UTC to IST (UTC+5:30) for display
        ist_offset = timedelta(hours=5, minutes=30)
        due_at_ist = (self.due_at + ist_offset).isoformat() if self.due_at else None
        created_at_ist = (self.created_at + ist_offset).isoformat() if self.created_at else None
        
        return {
            "id": self.id,
            "user_id": self.user_id,
            "title": self.title,
            "notes": self.notes,
            "due_at": due_at_ist,
            "completed": bool(self.completed),
            "created_at": created_at_ist,
        }

