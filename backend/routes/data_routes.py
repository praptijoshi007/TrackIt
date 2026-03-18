import base64
import io
from datetime import datetime, date, timezone, timedelta
from typing import Optional

import matplotlib

matplotlib.use("Agg")
import matplotlib.dates as mdates
import matplotlib.pyplot as plt
import pandas as pd
import seaborn as sns
from flask import Blueprint, redirect, render_template, request, jsonify, url_for, session

from backend.models.prediction import Prediction
from backend.models.reminder import Reminder
from backend.models.transaction import Transaction
from backend.utils.db import db
from ml_models.model_utils import random_forest_forecast, goal_fit_recommender

matplotlib.rcParams.update(
    {
        "axes.facecolor": "#111827",
        "figure.facecolor": "#05060f",
        "axes.edgecolor": "#475569",
        "axes.labelcolor": "#e2e8f0",
        "xtick.color": "#cbd5f5",
        "ytick.color": "#cbd5f5",
        "text.color": "#f8fafc",
        "grid.color": "#1e293b",
        "font.family": "sans-serif",
        "font.sans-serif": ["Poppins", "DejaVu Sans"],
    }
)
sns.set_theme(
    style="darkgrid",
    rc={
        "axes.facecolor": "#111827",
        "figure.facecolor": "#05060f",
        "grid.color": "#1e293b",
        "axes.edgecolor": "#475569",
    },
)

data_bp = Blueprint("data", __name__)

# --- Helper: Convert matplotlib figure to base64 ---
def fig_to_base64(fig):
    buf = io.BytesIO()
    fig.savefig(buf, format="png", bbox_inches="tight", dpi=150, facecolor="#0f172a")
    buf.seek(0)
    img_base64 = base64.b64encode(buf.read()).decode("utf-8")
    plt.close(fig)
    return img_base64

def parse_iso_datetime(value: Optional[str]) -> Optional[datetime]:
    """
    Parse ISO datetime string from browser (datetime-local input).
    Browser sends local time without timezone info.
    We assume it's IST (UTC+5:30) and convert to UTC for storage.
    """
    if not value:
        return None
    try:
        # Remove 'Z' if present and parse
        cleaned = value.replace("Z", "") if isinstance(value, str) else value
        # Parse as naive datetime (local time from browser - IST)
        dt_local = datetime.fromisoformat(cleaned)
        
        # If timezone-aware, convert to UTC
        if dt_local.tzinfo is not None:
            return dt_local.astimezone(timezone.utc).replace(tzinfo=None)
        
        # If naive, assume it's IST (UTC+5:30) and convert to UTC
        # IST is ahead of UTC, so we subtract the offset to get UTC
        ist_offset = timedelta(hours=5, minutes=30)
        dt_utc = dt_local - ist_offset
        return dt_utc
        
    except (TypeError, ValueError):
        return None

def format_datetime_for_display(dt: Optional[datetime]) -> Optional[str]:
    """
    Convert UTC datetime to IST for display.
    """
    if not dt:
        return None
    # Assume dt is stored as UTC (naive), convert to IST
    ist_offset = timedelta(hours=5, minutes=30)
    dt_ist = dt + ist_offset
    return dt_ist.isoformat()

# --- Helper: Build dashboard data ---
def build_dashboard(user_id):
    transactions = Transaction.query.filter_by(user_id=user_id).all()
    if not transactions:
        return {
            "summary": {"total_income": 0, "total_expense": 0, "balance": 0},
            "charts": {"pie": None, "trend": None, "monthly": None, "savings": None, "heatmap": None},
            "planning": {
                "months": [],
                "latest_month": None,
                "latest_income": 0,
                "latest_expense": 0,
                "latest_savings": 0,
                "avg_income": 0,
                "avg_expense": 0,
            },
        }

    df = pd.DataFrame(
        [
            {
                "amount": t.amount,
                "category": t.category,
                "type": t.transaction_type,
                "timestamp": pd.to_datetime(t.timestamp),
            }
            for t in transactions
        ]
    )

    df["date"] = df["timestamp"].dt.normalize()
    df["month"] = df["timestamp"].dt.to_period("M").dt.to_timestamp()

    total_income = df[df["type"] == "income"]["amount"].sum()
    total_expense = df[df["type"] == "expense"]["amount"].sum()
    balance = total_income - total_expense

    # Pie chart for expenses - BIGGER, BOLDER, BRIGHTER
    pie_img = None
    expense_df = df[df["type"] == "expense"]
    if not expense_df.empty:
        category_sums = expense_df.groupby("category")["amount"].sum().sort_values(ascending=False)
        
        # Ultra-bright color mapping for specific categories
        bright_colors = {
            "food": "#FF0000",  # Ultra-bright red
            "Food": "#FF0000",
            "FOOD": "#FF0000",
            "expense": "#00FFFF",  # Ultra-bright cyan
            "Expense": "#00FFFF",
            "EXPENSE": "#00FFFF",
            "groceries": "#FFFF00",  # Ultra-bright yellow
            "Groceries": "#FFFF00",
            "dining": "#FF00FF",  # Ultra-bright magenta
            "Dining": "#FF00FF",
            "restaurant": "#FF1493",  # Deep pink
            "Restaurant": "#FF1493",
            "eating": "#FF4500",  # Orange red
            "Eating": "#FF4500",
        }
        
        # Generate colors with priority for food/expense categories
        default_palette = sns.color_palette("plasma", n_colors=len(category_sums))
        colors = []
        for cat in category_sums.index:
            cat_lower = str(cat).lower()
            matched = False
            for key, color in bright_colors.items():
                if key.lower() in cat_lower or cat_lower in key.lower():
                    colors.append(color)
                    matched = True
                    break
            if not matched:
                colors.append(default_palette[len(colors) % len(default_palette)])
        
        fig, ax = plt.subplots(figsize=(16, 16))  # Even bigger
        wedges, labels, autopcts = ax.pie(
            category_sums,
            labels=category_sums.index,
            autopct="%1.1f%%",
            startangle=90,
            colors=colors,
            pctdistance=0.85,
            textprops={'fontsize': 18, 'fontweight': 'bold', 'color': '#FFFFFF'},  # White, bold labels
        )
        # Make labels white and bold
        for label in labels:
            label.set_color("#FFFFFF")
            label.set_fontsize(18)
            label.set_fontweight("bold")
        for autotext in autopcts:
            autotext.set_color("#FFFFFF")
            autotext.set_fontweight("bold")
            autotext.set_fontsize(16)
        ax.set_ylabel("")
        ax.set_title("Expenses by Category", color="#FFFFFF", fontsize=24, fontweight="bold", pad=30)
        ax.set_facecolor("#0f172a")
        fig.patch.set_facecolor("#0f172a")
        fig.tight_layout()
        pie_img = fig_to_base64(fig)

    # Trend chart (last 30 days) - BIGGER, BOLDER
    trend_img = None
    trend_df = (
        df.groupby(["date", "type"])["amount"].sum().unstack(fill_value=0).sort_index()
    )
    if not trend_df.empty:
        recent_trend = trend_df.tail(30)
        fig, ax = plt.subplots(figsize=(18, 9))  # Even bigger
        if "income" in recent_trend:
            ax.plot(
                recent_trend.index,
                recent_trend["income"],
                marker="o",
                markersize=12,
                label="Income",
                color="#00FFFF",  # Ultra-bright cyan
                linewidth=5.0,  # Even bolder
            )
        if "expense" in recent_trend:
            ax.plot(
                recent_trend.index,
                recent_trend["expense"],
                marker="s",
                markersize=12,
                label="Expense",
                color="#FF0000",  # Ultra-bright red for expenses
                linewidth=5.0,  # Even bolder
            )
        locator = mdates.AutoDateLocator()
        formatter = mdates.ConciseDateFormatter(locator)
        ax.xaxis.set_major_locator(locator)
        ax.xaxis.set_major_formatter(formatter)
        ax.set_title("Daily Income vs Expense (last 30 days)", color="#FFFFFF", fontsize=22, fontweight="bold", pad=25)
        ax.set_ylabel("Amount (₹)", color="#FFFFFF", fontsize=16, fontweight="bold")
        ax.set_xlabel("Date", color="#FFFFFF", fontsize=16, fontweight="bold")
        ax.tick_params(colors="#FFFFFF", labelsize=14, width=2)
        legend = ax.legend(loc="upper left", fontsize=16, facecolor="#1e293b", edgecolor="#475569")
        for text in legend.get_texts():
            text.set_color("#FFFFFF")
            text.set_fontweight("bold")
        ax.set_facecolor("#0f172a")
        ax.grid(True, color="#1e293b", linestyle="--", linewidth=2.0, alpha=0.5)
        fig.patch.set_facecolor("#0f172a")
        fig.tight_layout()
        trend_img = fig_to_base64(fig)

    # Monthly income vs expense bar chart (last 6 months)
    monthly_img = None
    monthly_summary = (
        df.groupby(["month", "type"])["amount"].sum().unstack(fill_value=0).sort_index()
    )
    if not monthly_summary.empty:
        monthly_recent = monthly_summary.tail(6)
        months = [m.strftime("%b %Y") for m in monthly_recent.index]
        income_series = (
            monthly_recent["income"]
            if "income" in monthly_recent
            else pd.Series(0, index=monthly_recent.index)
        )
        expense_series = (
            monthly_recent["expense"]
            if "expense" in monthly_recent
            else pd.Series(0, index=monthly_recent.index)
        )
        x = range(len(months))

        fig, ax = plt.subplots(figsize=(18, 9))  # Even bigger
        ax.bar(
            [i - 0.2 for i in x],
            income_series,
            width=0.38,
            label="Income",
            color="#00FFFF",  # Ultra-bright cyan
            edgecolor="#00CED1",
            linewidth=3.0,
        )
        ax.bar(
            [i + 0.2 for i in x],
            expense_series,
            width=0.38,
            label="Expense",
            color="#FF0000",  # Ultra-bright red for expenses
            edgecolor="#DC143C",
            linewidth=3.0,
        )
        ax.set_xticks(list(x))
        ax.set_xticklabels(months, rotation=25, ha="right", color="#FFFFFF", fontsize=15, fontweight="bold")
        ax.set_title("Monthly Income vs Expense", color="#FFFFFF", fontsize=22, fontweight="bold", pad=25)
        ax.set_ylabel("Amount (₹)", color="#FFFFFF", fontsize=16, fontweight="bold")
        ax.tick_params(colors="#FFFFFF", labelsize=14, width=2)
        legend = ax.legend(fontsize=16, facecolor="#1e293b", edgecolor="#475569")
        for text in legend.get_texts():
            text.set_color("#FFFFFF")
            text.set_fontweight("bold")
        ax.set_facecolor("#0f172a")
        ax.grid(axis="y", linestyle="--", alpha=0.4, color="#1e293b", linewidth=2.0)
        fig.patch.set_facecolor("#0f172a")
        fig.tight_layout()
        monthly_img = fig_to_base64(fig)
    else:
        income_series = pd.Series(dtype=float)
        expense_series = pd.Series(dtype=float)

    # Monthly savings trend chart
    savings_img = None
    if not monthly_summary.empty:
        monthly_recent = monthly_summary.tail(6)
        if "income" in monthly_recent:
            income_series = monthly_recent["income"]
        else:
            income_series = pd.Series(0, index=monthly_recent.index)
        if "expense" in monthly_recent:
            expense_series = monthly_recent["expense"]
        else:
            expense_series = pd.Series(0, index=monthly_recent.index)
        net_series = income_series - expense_series
        fig, ax = plt.subplots(figsize=(18, 9))  # Even bigger
        ax.plot(
            monthly_recent.index,
            net_series,
            marker="o",
            markersize=14,
            linewidth=5.5,  # Even bolder
            color="#8b5cf6",
            label="Net Savings",
        )
        locator = mdates.AutoDateLocator()
        formatter = mdates.ConciseDateFormatter(locator)
        ax.xaxis.set_major_locator(locator)
        ax.xaxis.set_major_formatter(formatter)
        ax.set_title("Monthly Net Savings Trend", color="#FFFFFF", fontsize=22, fontweight="bold", pad=25)
        ax.set_ylabel("Amount (₹)", color="#FFFFFF", fontsize=16, fontweight="bold")
        ax.set_xlabel("Month", color="#FFFFFF", fontsize=16, fontweight="bold")
        ax.tick_params(colors="#FFFFFF", labelsize=14, width=2)
        ax.grid(True, linestyle="--", alpha=0.4, color="#1e293b", linewidth=2.0)
        ax.axhline(0, color="#475569", linewidth=3, linestyle="--")
        legend = ax.legend(loc="upper left", fontsize=16, facecolor="#1e293b", edgecolor="#475569")
        for text in legend.get_texts():
            text.set_color("#FFFFFF")
            text.set_fontweight("bold")
        ax.fill_between(monthly_recent.index, net_series, 0, color="#8b5cf6", alpha=0.3)
        ax.set_facecolor("#0f172a")
        fig.patch.set_facecolor("#0f172a")
        fig.autofmt_xdate()
        fig.tight_layout()
        savings_img = fig_to_base64(fig)
    else:
        net_series = pd.Series(dtype=float)

    planning_months = []
    latest_expense_categories = []
    avg_savings = 0.0
    savings_rate = 0.0
    if not monthly_summary.empty:
        income_full = (
            monthly_summary["income"]
            if "income" in monthly_summary
            else pd.Series(0, index=monthly_summary.index)
        )
        expense_full = (
            monthly_summary["expense"]
            if "expense" in monthly_summary
            else pd.Series(0, index=monthly_summary.index)
        )
        net_full = income_full - expense_full
        planning_months = [
            {
                "month": idx.strftime("%Y-%m"),
                "income": float(income_full.loc[idx]),
                "expense": float(expense_full.loc[idx]),
                "net": float(net_full.loc[idx]),
            }
            for idx in monthly_summary.index
        ]
        latest_month = monthly_summary.index.max()
        latest_income = float(income_full.loc[latest_month])
        latest_expense = float(expense_full.loc[latest_month])
        latest_savings = float(net_full.loc[latest_month])
        avg_income = float(income_full.mean()) if not income_full.empty else 0
        avg_expense = float(expense_full.mean()) if not expense_full.empty else 0
        avg_savings = float(net_full.mean()) if not net_full.empty else 0
        savings_rate = (latest_savings / latest_income) if latest_income else 0.0
        latest_expense_breakdown = (
            df[(df["month"] == latest_month) & (df["type"] == "expense")]
            .groupby("category")["amount"]
            .sum()
            .sort_values(ascending=False)
        )
        total_latest_expense = latest_expense_breakdown.sum() or 1
        latest_expense_categories = [
            {
                "category": category,
                "amount": float(amount),
                "share": float((amount / total_latest_expense) * 100),
            }
            for category, amount in latest_expense_breakdown.head(5).items()
        ]
    else:
        latest_month = None
        latest_income = latest_expense = latest_savings = 0.0
        avg_income = avg_expense = 0.0
        avg_savings = 0.0
        savings_rate = 0.0

    # Heatmap visualization - Calendar-style expenditure heatmap
    heatmap_img = None
    if not expense_df.empty:
        # Get last 365 days of data
        end_date = df["date"].max()
        start_date = end_date - pd.Timedelta(days=365)
        heatmap_df = expense_df[expense_df["date"] >= start_date].copy()
        
        if not heatmap_df.empty:
            # Group by date and sum expenses
            daily_expenses = heatmap_df.groupby("date")["amount"].sum().reset_index()
            daily_expenses["date"] = pd.to_datetime(daily_expenses["date"])
            
            # Create a full date range
            date_range = pd.date_range(start=start_date, end=end_date, freq="D")
            full_df = pd.DataFrame({"date": date_range})
            full_df = full_df.merge(daily_expenses, on="date", how="left")
            full_df["amount"] = full_df["amount"].fillna(0)
            
            # Prepare data for heatmap (group by week and day of week)
            full_df["week"] = full_df["date"].dt.isocalendar().week
            full_df["day_of_week"] = full_df["date"].dt.dayofweek
            full_df["year"] = full_df["date"].dt.year
            full_df["month"] = full_df["date"].dt.month
            
            # Create pivot table for heatmap
            pivot_data = full_df.pivot_table(
                values="amount", 
                index="day_of_week", 
                columns="week", 
                aggfunc="sum", 
                fill_value=0
            )
            
            # Create heatmap
            fig, ax = plt.subplots(figsize=(20, 6))
            im = ax.imshow(pivot_data.values, cmap="YlOrRd", aspect="auto", interpolation="nearest")
            
            # Set labels
            day_labels = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
            ax.set_yticks(range(7))
            ax.set_yticklabels(day_labels, color="#FFFFFF", fontsize=14, fontweight="bold")
            
            # Set week labels (show every 4th week)
            num_weeks = len(pivot_data.columns)
            week_ticks = list(range(0, num_weeks, max(1, num_weeks // 12)))
            ax.set_xticks(week_ticks)
            ax.set_xticklabels([f"W{pivot_data.columns[i]}" for i in week_ticks], 
                              color="#FFFFFF", fontsize=12, fontweight="bold", rotation=45)
            
            ax.set_title("Expenditure Heatmap (Last 365 Days)", 
                        color="#FFFFFF", fontsize=22, fontweight="bold", pad=20)
            ax.set_xlabel("Week of Year", color="#FFFFFF", fontsize=16, fontweight="bold")
            ax.set_ylabel("Day of Week", color="#FFFFFF", fontsize=16, fontweight="bold")
            
            # Add colorbar
            cbar = plt.colorbar(im, ax=ax)
            cbar.set_label("Expense Amount (₹)", color="#FFFFFF", fontsize=14, fontweight="bold")
            cbar.ax.yaxis.set_tick_params(color="#FFFFFF")
            cbar.ax.tick_params(colors="#FFFFFF", labelsize=12)
            for label in cbar.ax.get_yticklabels():
                label.set_color("#FFFFFF")
                label.set_fontweight("bold")
            
            ax.set_facecolor("#0f172a")
            fig.patch.set_facecolor("#0f172a")
            fig.tight_layout()
            heatmap_img = fig_to_base64(fig)

    return {
        "summary": {
            "total_income": float(total_income),
            "total_expense": float(total_expense),
            "balance": float(balance),
        },
        "charts": {
            "pie": pie_img,
            "trend": trend_img,
            "monthly": monthly_img,
            "savings": savings_img,
            "heatmap": heatmap_img,
        },
        "planning": {
            "months": planning_months,
            "latest_month": latest_month.strftime("%Y-%m") if latest_month else None,
            "latest_income": latest_income,
            "latest_expense": latest_expense,
            "latest_savings": latest_savings,
            "avg_income": avg_income,
            "avg_expense": avg_expense,
            "avg_savings": avg_savings,
            "savings_rate": savings_rate,
            "top_expense_categories": latest_expense_categories,
        },
    }

# --- Transactions CRUD ---

# Create Transaction
@data_bp.route("/transactions", methods=["POST"])
def add_transaction():
    if "user_id" not in session:
        return jsonify({"message": "Unauthorized"}), 401

    try:
        data = request.get_json()
        if not data:
            return jsonify({"message": "No data provided"}), 400

        required_fields = ["amount", "category", "transaction_type"]
        missing_fields = [field for field in required_fields if data.get(field) in (None, "")]
        if missing_fields:
            return jsonify({"message": f"Missing fields: {', '.join(missing_fields)}"}), 400

        transaction_type = data["transaction_type"].lower()
        if transaction_type not in {"income", "expense"}:
            return jsonify({"message": "transaction_type must be 'income' or 'expense'"}), 400

        transaction = Transaction(
            user_id=session["user_id"],
            amount=float(data["amount"]),
            category=data["category"],
            transaction_type=transaction_type,
        )
        db.session.add(transaction)
        db.session.commit()

        dashboard_data = build_dashboard(transaction.user_id)

        return jsonify({
            "message": "Transaction added!",
            "transaction": {
                "id": transaction.id,
                "user_id": transaction.user_id,
                "amount": transaction.amount,
                "category": transaction.category,
                "type": transaction.transaction_type,
                "timestamp": transaction.timestamp.isoformat()
            },
            "dashboard": dashboard_data
        }), 201

    except Exception as e:
        db.session.rollback()
        return jsonify({"message": f"Error adding transaction: {str(e)}"}), 500

# Read Transactions
@data_bp.route("/transactions", methods=["GET"])
def get_transactions():
    if "user_id" not in session:
        return jsonify({"message": "Unauthorized"}), 401

    try:
        transactions = Transaction.query.filter_by(user_id=session["user_id"])\
            .order_by(Transaction.timestamp.desc()).all()
        return jsonify([
            {
                "id": t.id,
                "amount": t.amount,
                "category": t.category,
                "type": t.transaction_type,
                "timestamp": t.timestamp.isoformat()
            }
            for t in transactions
        ]), 200
    except Exception as e:
        return jsonify({"message": f"Error fetching transactions: {str(e)}"}), 500

# Update Transaction
@data_bp.route("/transactions/<int:transaction_id>", methods=["PUT"])
def update_transaction(transaction_id):
    if "user_id" not in session:
        return jsonify({"message": "Unauthorized"}), 401

    try:
        data = request.get_json()
        transaction = Transaction.query.get(transaction_id)
        if not transaction:
            return jsonify({"message": "Transaction not found"}), 404

        if transaction.user_id != session["user_id"]:
            return jsonify({"message": "Unauthorized"}), 401

        transaction.amount = float(data.get("amount", transaction.amount))
        transaction.category = data.get("category", transaction.category)
        if "transaction_type" in data and data["transaction_type"]:
            new_type = data["transaction_type"].lower()
            if new_type not in {"income", "expense"}:
                return jsonify({"message": "transaction_type must be 'income' or 'expense'"}), 400
            transaction.transaction_type = new_type

        db.session.commit()
        dashboard_data = build_dashboard(transaction.user_id)

        return jsonify({
            "message": "Transaction updated!",
            "dashboard": dashboard_data
        }), 200

    except Exception as e:
        db.session.rollback()
        return jsonify({"message": f"Error updating transaction: {str(e)}"}), 500

# Delete Transaction
@data_bp.route("/transactions/<int:transaction_id>", methods=["DELETE"])
def delete_transaction(transaction_id):
    if "user_id" not in session:
        return jsonify({"message": "Unauthorized"}), 401

    try:
        transaction = Transaction.query.get(transaction_id)
        if not transaction:
            return jsonify({"message": "Transaction not found"}), 404

        if transaction.user_id != session["user_id"]:
            return jsonify({"message": "Unauthorized"}), 401

        user_id = transaction.user_id
        db.session.delete(transaction)
        db.session.commit()

        dashboard_data = build_dashboard(user_id)

        return jsonify({
            "message": "Transaction deleted!",
            "dashboard": dashboard_data
        }), 200

    except Exception as e:
        db.session.rollback()
        return jsonify({"message": f"Error deleting transaction: {str(e)}"}), 500

# Bulk CSV Upload
@data_bp.route("/transactions/upload", methods=["POST"])
def upload_transactions():
    if "user_id" not in session:
        return jsonify({"message": "Unauthorized"}), 401

    try:
        if "file" not in request.files:
            return jsonify({"message": "No file uploaded"}), 400

        file = request.files["file"]
        df = pd.read_csv(file)

        required_columns = {"amount", "category", "transaction_type"}
        missing = required_columns - set(df.columns)
        if missing:
            return jsonify({"message": f"Missing required columns: {', '.join(missing)}"}), 400

        errors = []
        for _, row in df.iterrows():
            try:
                timestamp = datetime.utcnow()
                if "timestamp" in df.columns and pd.notna(row["timestamp"]):
                    timestamp = pd.to_datetime(row["timestamp"], errors="coerce")
                    if pd.isna(timestamp):
                        timestamp = datetime.utcnow()

                transaction_type = str(row["transaction_type"]).strip().lower()
                if transaction_type not in {"income", "expense"}:
                    raise ValueError("transaction_type must be 'income' or 'expense'")

                transaction = Transaction(
                    user_id=session["user_id"],
                    amount=float(row["amount"]),
                    category=str(row["category"]).strip(),
                    transaction_type=transaction_type,
                    timestamp=timestamp
                )
                db.session.add(transaction)
            except Exception as e:
                errors.append(f"Error processing row {row.to_dict()}: {str(e)}")

        db.session.commit()
        dashboard_data = build_dashboard(session["user_id"])

        return jsonify({
            "message": f"File processed with {len(errors)} errors" if errors else "File processed successfully!",
            "errors": errors,
            "dashboard": dashboard_data
        }), 200

    except Exception as e:
        db.session.rollback()
        return jsonify({"message": f"Error uploading file: {str(e)}"}), 500

@data_bp.route("/dashboard", methods=["GET"])
def get_dashboard():
    if "user_id" not in session:
        return jsonify({"message": "Unauthorized"}), 401

    try:
        dashboard_data = build_dashboard(session["user_id"])
        response = jsonify(dashboard_data)
        # Prevent caching to ensure fresh data
        response.headers["Cache-Control"] = "no-cache, no-store, must-revalidate"
        response.headers["Pragma"] = "no-cache"
        response.headers["Expires"] = "0"
        return response, 200
    except Exception as e:
        return jsonify({"message": f"Error building dashboard: {str(e)}"}), 500


# ✅ New: Dashboard endpoint that takes user_id from URL (for dashboard.js)
@data_bp.route("/dashboard-data/<int:user_id>", methods=["GET"])
def get_dashboard_by_id(user_id):
    try:
        dashboard_data = build_dashboard(user_id)
        return jsonify(dashboard_data), 200
    except Exception as e:
        return jsonify({"message": f"Error building dashboard: {str(e)}"}), 500

@data_bp.route("/plan", methods=["POST"])
def create_plan():
    if "user_id" not in session:
        return jsonify({"message": "Unauthorized"}), 401

    data = request.get_json() or {}
    target = data.get("target")

    try:
        target_value = float(target)
    except (TypeError, ValueError):
        return jsonify({"message": "Please provide a numeric savings target."}), 400

    if target_value <= 0:
        return jsonify({"message": "Savings target must be greater than zero."}), 400

    planning_data = build_dashboard(session["user_id"]).get("planning", {})
    months = planning_data.get("months", [])

    if not months:
        return jsonify({"message": "Add at least a few transactions before creating a plan."}), 400

    latest_income = planning_data.get("latest_income", 0.0)
    latest_expense = planning_data.get("latest_expense", 0.0)
    latest_savings = planning_data.get("latest_savings", 0.0)
    avg_income = planning_data.get("avg_income", 0.0)
    avg_expense = planning_data.get("avg_expense", 0.0)
    avg_savings = planning_data.get("avg_savings", 0.0)
    savings_rate = planning_data.get("savings_rate", 0.0)
    top_expense_categories = planning_data.get("top_expense_categories", [])
    latest_month = planning_data.get("latest_month")
    gap = target_value - latest_savings
    gap_pct_income = (gap / latest_income * 100) if latest_income else None
    gap_pct_expense = (gap / latest_expense * 100) if latest_expense else None
    improved_savings_rate = (
        ((latest_savings + gap) / latest_income) if latest_income else None
    )
    avg_savings_rate = (avg_savings / avg_income) if avg_income else None

    if gap <= 0:
        message = (
            f"Great job! Your latest monthly savings of ₹{latest_savings:.2f} "
            f"already exceed your target of ₹{target_value:.2f}."
        )
        return jsonify(
            {
                "status": "on_track",
                "message": message,
                "summary": {
                    "target": target_value,
                    "current_savings": latest_savings,
                    "latest_income": latest_income,
                    "latest_expense": latest_expense,
                    "avg_income": avg_income,
                    "avg_expense": avg_expense,
                    "avg_savings": avg_savings,
                    "latest_month": latest_month,
                },
                "metrics": {
                    "current_savings_rate": savings_rate,
                    "avg_savings_rate": avg_savings_rate,
                },
                "actions": [],
                "category_suggestions": [],
            }
        ), 200

    half_gap = gap / 2
    actions = []
    if gap_pct_income is not None:
        actions.append(
            f"Boost income by ~₹{gap:.2f} ({gap_pct_income:.1f}% of last month's income)."
        )
    if gap_pct_expense is not None:
        actions.append(
            f"Trim expenses by ~₹{gap:.2f} ({gap_pct_expense:.1f}% of last month's spending)."
        )
    actions.append(
        f"Split the effort: add ₹{half_gap:.2f} income and cut ₹{half_gap:.2f} expenses each month."
    )

    category_recommendations = []
    if gap > 0 and top_expense_categories:
        total_share = sum(cat.get("share", 0) for cat in top_expense_categories) or 1
        for cat in top_expense_categories:
            weight = cat.get("share", 0) / total_share
            suggested_cut_amount = gap * weight
            category_amount = cat.get("amount", 0) or 1
            suggested_cut_percent = min(
                100.0, (suggested_cut_amount / category_amount) * 100
            )
            category_recommendations.append(
                {
                    "category": cat.get("category", "General"),
                    "amount": suggested_cut_amount,
                    "percent": suggested_cut_percent,
                }
            )

    message = (
        f"You need an additional ₹{gap:.2f} per month to reach a savings goal of ₹{target_value:.2f}. "
        "Consider boosting earnings, trimming expenses, or a combination of both."
    )

    return jsonify(
        {
            "status": "needs_adjustment",
            "message": message,
            "summary": {
                "target": target_value,
                "current_savings": latest_savings,
                "latest_income": latest_income,
                "latest_expense": latest_expense,
                "avg_income": avg_income,
                "avg_expense": avg_expense,
                "avg_savings": avg_savings,
                "latest_month": latest_month,
            },
            "metrics": {
                "current_savings_rate": savings_rate,
                "target_savings_rate": improved_savings_rate,
                "avg_savings_rate": avg_savings_rate,
                "gap_pct_income": gap_pct_income,
                "gap_pct_expense": gap_pct_expense,
            },
            "actions": actions,
            "category_suggestions": category_recommendations,
        }
    ), 200

@data_bp.route("/reminders", methods=["GET"])
def list_reminders():
    if "user_id" not in session:
        return jsonify({"message": "Unauthorized"}), 401

    reminders = (
        Reminder.query.filter_by(user_id=session["user_id"])
        .order_by(Reminder.completed.asc(), Reminder.due_at.asc())
        .all()
    )
    # Use UTC for comparison (reminders stored in UTC)
    now = datetime.utcnow()
    payload = []
    for reminder in reminders:
        data = reminder.to_dict()
        if reminder.due_at:
            # Compare UTC times
            minutes_until = (reminder.due_at - now).total_seconds() / 60
            data["minutes_until_due"] = minutes_until
            if reminder.completed:
                status = "completed"
            elif minutes_until < 0:
                status = "overdue"
            elif minutes_until <= 60:
                status = "due_soon"
            else:
                status = "scheduled"
        else:
            status = "scheduled"
            data["minutes_until_due"] = None
        data["status"] = status
        payload.append(data)
    return jsonify(payload), 200


@data_bp.route("/reminders", methods=["POST"])
def create_reminder():
    if "user_id" not in session:
        return jsonify({"message": "Unauthorized"}), 401

    data = request.get_json() or {}
    title = (data.get("title") or "").strip()
    due_at_raw = data.get("due_at")
    notes = (data.get("notes") or "").strip() or None

    if not title:
        return jsonify({"message": "Reminder title is required."}), 400

    due_at = parse_iso_datetime(due_at_raw)
    if not due_at:
        return jsonify({"message": "Please provide a valid reminder date and time."}), 400

    reminder = Reminder(
        user_id=session["user_id"],
        title=title,
        notes=notes,
        due_at=due_at,
    )
    db.session.add(reminder)
    db.session.commit()
    return jsonify(reminder.to_dict()), 201


@data_bp.route("/reminders/<int:reminder_id>", methods=["PUT"])
def update_reminder(reminder_id):
    if "user_id" not in session:
        return jsonify({"message": "Unauthorized"}), 401

    reminder = Reminder.query.get(reminder_id)
    if not reminder or reminder.user_id != session["user_id"]:
        return jsonify({"message": "Reminder not found"}), 404

    data = request.get_json() or {}
    if "title" in data:
        title = (data.get("title") or "").strip()
        if not title:
            return jsonify({"message": "Reminder title cannot be empty."}), 400
        reminder.title = title

    if "notes" in data:
        reminder.notes = (data.get("notes") or "").strip() or None

    if "due_at" in data:
        due_at = parse_iso_datetime(data.get("due_at"))
        if not due_at:
            return jsonify({"message": "Please provide a valid reminder date and time."}), 400
        reminder.due_at = due_at

    if "completed" in data:
        reminder.completed = bool(data.get("completed"))

    db.session.commit()
    return jsonify(reminder.to_dict()), 200


@data_bp.route("/reminders/<int:reminder_id>", methods=["DELETE"])
def delete_reminder(reminder_id):
    if "user_id" not in session:
        return jsonify({"message": "Unauthorized"}), 401

    reminder = Reminder.query.get(reminder_id)
    if not reminder or reminder.user_id != session["user_id"]:
        return jsonify({"message": "Reminder not found"}), 404

    db.session.delete(reminder)
    db.session.commit()
    return jsonify({"message": "Reminder deleted"}), 200

# ✅ Predictions Dashboard
@data_bp.route("/predict")
def show_predictions():
    if "user_id" not in session:
        return redirect(url_for("auth.login"))

    predictions = (
        Prediction.query.filter_by(user_id=session["user_id"])
        .order_by(Prediction.date.asc(), Prediction.created_at.asc())
        .all()
    )
    
    # Group predictions by month for easier understanding - show only next month
    from collections import defaultdict
    from datetime import datetime, timedelta
    monthly_predictions = defaultdict(lambda: {"total": 0, "count": 0, "dates": [], "lower_total": 0, "upper_total": 0})
    
    # Get next month
    next_month = (datetime.utcnow() + timedelta(days=30)).replace(day=1)
    next_month_key = next_month.strftime("%Y-%m")
    
    for pred in predictions:
        if pred.date and pred.amount is not None:
            month_key = pred.date.strftime("%Y-%m")
            # Only include next month's predictions
            if month_key == next_month_key:
                monthly_predictions[month_key]["total"] += float(pred.amount)
                monthly_predictions[month_key]["count"] += 1
                monthly_predictions[month_key]["dates"].append(pred.date)
                if pred.lower is not None:
                    monthly_predictions[month_key]["lower_total"] += float(pred.lower)
                if pred.upper is not None:
                    monthly_predictions[month_key]["upper_total"] += float(pred.upper)
    
    # Convert to chart data - show monthly totals for next month only
    chart_data = []
    if next_month_key in monthly_predictions:
        month_data = monthly_predictions[next_month_key]
        avg_daily = month_data["total"] / month_data["count"] if month_data["count"] > 0 else 0
        avg_lower = month_data["lower_total"] / month_data["count"] if month_data["count"] > 0 else 0
        avg_upper = month_data["upper_total"] / month_data["count"] if month_data["count"] > 0 else 0
        
        # Estimate monthly total (average daily * 30)
        monthly_total = avg_daily * 30
        monthly_lower = avg_lower * 30
        monthly_upper = avg_upper * 30
        
        chart_data.append({
            "date": next_month.strftime("%B %Y"),  # "January 2025" format
            "amount": monthly_total,
            "lower": monthly_lower if monthly_lower > 0 else monthly_total * 0.85,
            "upper": monthly_upper if monthly_upper > 0 else monthly_total * 1.15,
        })
    
    # If no monthly data, try to calculate from all predictions
    if not chart_data and predictions:
        all_amounts = [float(p.amount) for p in predictions if p.amount is not None]
        if all_amounts:
            avg_daily = sum(all_amounts) / len(all_amounts)
            monthly_total = avg_daily * 30
            chart_data.append({
                "date": next_month.strftime("%B %Y"),
                "amount": monthly_total,
                "lower": monthly_total * 0.85,
                "upper": monthly_total * 1.15,
            })
    
    return render_template(
        "predictions.html",
        predictions=predictions,
        chart_data=chart_data,
    )

# ✅ Run RandomForest model and save results (FAST, ASYNC)
@data_bp.route("/predict/run", methods=["GET", "POST"])
def run_predictions():
    if "user_id" not in session:
        return jsonify({"message": "Unauthorized"}), 401

    try:
        transactions = Transaction.query.filter_by(user_id=session["user_id"]).all()
        # Predict only next month (30 days) for clarity
        forecast = random_forest_forecast(transactions, periods=30)

        if isinstance(forecast, dict) and "message" in forecast:
            return jsonify({"message": forecast["message"], "success": False}), 400

        # Clear old predictions for this user
        Prediction.query.filter_by(user_id=session["user_id"]).delete(synchronize_session=False)

        def _normalize_date(value) -> Optional[date]:
            if value is None:
                return None
            if isinstance(value, date):
                return value
            if isinstance(value, datetime):
                return value.date()
            if hasattr(value, "to_pydatetime"):
                return value.to_pydatetime().date()
            try:
                return datetime.fromisoformat(str(value)).date()
            except ValueError:
                return None

        for row in forecast.to_dict():
            prediction_date = _normalize_date(row.get("ds"))
            prediction_value = row.get("yhat")
            lower_bound = row.get("yhat_lower")
            upper_bound = row.get("yhat_upper")
            pred = Prediction(
                user_id=session["user_id"],
                model_name="RandomForest",
                prediction_value=float(prediction_value),
                date=prediction_date,
                amount=float(prediction_value),
                lower=float(lower_bound) if lower_bound is not None else None,
                upper=float(upper_bound) if upper_bound is not None else None,
            )
            db.session.add(pred)

        db.session.commit()
        return jsonify({"message": "Predictions generated successfully!", "success": True}), 200

    except Exception as e:
        print("Error generating predictions:", e)
        return jsonify({"message": f"Error: {str(e)}", "success": False}), 500

# ✅ Goal Fit Recommender endpoint
@data_bp.route("/goal-recommender", methods=["GET"])
def get_goal_recommendations():
    if "user_id" not in session:
        return jsonify({"message": "Unauthorized"}), 401

    try:
        transactions = Transaction.query.filter_by(user_id=session["user_id"]).all()
        
        # Get current financial summary
        planning_data = build_dashboard(session["user_id"]).get("planning", {})
        current_income = planning_data.get("latest_income", 0.0)
        current_expense = planning_data.get("latest_expense", 0.0)
        
        recommendations = goal_fit_recommender(transactions, current_income, current_expense)
        return jsonify(recommendations), 200

    except Exception as e:
        print("Error generating goal recommendations:", e)
        return jsonify({"message": f"Error: {str(e)}", "recommendations": []}), 500
