from backend.utils.db import db
from backend.models.transaction import Transaction
import pandas as pd
from prophet import Prophet
from datetime import datetime

def train_and_predict(user_id, periods=30):
    """
    Train Prophet model on user's transactions and predict future values.
    :param user_id: ID of the user
    :param periods: Days to forecast
    :return: forecast DataFrame
    """
    # Fetch user's transactions
    transactions = Transaction.query.filter_by(user_id=user_id).all()

    if not transactions:
        return {"message": "No transactions found for this user."}

    # Convert to DataFrame
    data = [{
        "ds": t.timestamp,  # Prophet expects 'ds' as datetime
        "y": t.amount if t.type == "income" else -t.amount  # income positive, expense negative
    } for t in transactions]

    df = pd.DataFrame(data)

    # Ensure sorting
    df = df.sort_values("ds")

    # Train model
    model = Prophet(daily_seasonality=True)
    model.fit(df)

    # Future dataframe
    future = model.make_future_dataframe(periods=periods)
    forecast = model.predict(future)

    # Return last few predictions
    result = forecast[["ds", "yhat", "yhat_lower", "yhat_upper"]].tail(periods)

    return result.to_dict(orient="records")

def run_prophet(df):
    """
    Expects df with ['ds', 'y'] columns
    Returns forecast dataframe with yhat, yhat_lower, yhat_upper
    """
    model = Prophet()
    model.fit(df)

    future = model.make_future_dataframe(periods=30)  # next 30 days
    forecast = model.predict(future)

    return forecast[["ds", "yhat", "yhat_lower", "yhat_upper"]]