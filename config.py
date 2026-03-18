# config.py
import os

BASE_DIR = os.path.abspath(os.path.dirname(__file__))
INSTANCE_DIR = os.path.join(BASE_DIR, "instance")

# make sure directory exists
os.makedirs(INSTANCE_DIR, exist_ok=True)

class Config:
    SECRET_KEY = "supersecretkey"
    SQLALCHEMY_DATABASE_URI = f"sqlite:///{os.path.join(INSTANCE_DIR, 'finance_tracker.db')}"
    SQLALCHEMY_TRACK_MODIFICATIONS = False
