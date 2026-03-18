import os
from flask import Flask, render_template, send_file, jsonify 
from backend.routes.ai_routes import ai_bp
from backend.routes.auth_routes import auth_bp
from backend.routes.data_routes import data_bp
from backend.utils.db import db, ensure_prediction_schema
from config import Config

app = Flask(__name__)
app.config.from_object(Config) 

db.init_app(app)


def _ensure_schema_once():
    if not getattr(app, "_schema_prepared", False):
        db.create_all()
        ensure_prediction_schema()
        app._schema_prepared = True


@app.before_request
def _prepare_database():
    _ensure_schema_once()


app.register_blueprint(auth_bp, url_prefix="/auth")
app.register_blueprint(data_bp, url_prefix="/data")
app.register_blueprint(ai_bp, url_prefix="/ai")


@app.route("/")
def home():
    return render_template("home.html")


@app.route("/register-page")
def register_page():
    return render_template("register.html")


@app.route("/login-page")
def login_page():
    return render_template("login.html")


@app.route("/transactions")
def transactions_page():
    return render_template("transactions.html")


@app.route("/dashboard")
def dashboard():
    return render_template("dashboard.html")


@app.route("/download-sample/<int:sample_num>")
def download_sample(sample_num):
    if sample_num < 1 or sample_num > 10:
        return jsonify({"error": "Invalid sample number. Must be between 1 and 10."}), 400
    
    sample_path = os.path.join(os.path.dirname(__file__), "sample_data", f"sample_{sample_num}.csv")
    
    if not os.path.exists(sample_path):
        return jsonify({"error": "Sample file not found."}), 404
    
    return send_file(
        sample_path,
        mimetype="text/csv",
        as_attachment=True,
        download_name=f"sample_transactions_{sample_num}.csv"
    )


@app.route("/clear-database", methods=["POST"])
def clear_database():
    """Clear all data from the database - Requires authentication"""
    from flask import session
    
    
    if "user_id" not in session:
        return jsonify({
            "success": False,
            "message": "Unauthorized. You must be logged in to clear the database."
        }), 401
    
    try:
        from backend.models import User, Transaction, Prediction, Reminder
        
        with app.app_context():
          
            Transaction.query.delete()
            Prediction.query.delete()
            Reminder.query.delete()
            User.query.delete()
            
            db.session.commit()
        

        session.clear()
        
        return jsonify({
            "success": True,
            "message": "Database cleared successfully! All users, transactions, predictions, and reminders have been removed."
        }), 200
    
    except Exception as e:
        return jsonify({
            "success": False,
            "message": f"Error clearing database: {str(e)}"
        }), 500


if __name__ == "__main__":
    with app.app_context():
        db.create_all()
        ensure_prediction_schema()
    app.run(debug=True)  