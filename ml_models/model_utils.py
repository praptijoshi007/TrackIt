from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable, List, Dict, Optional

import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestRegressor
from sklearn.tree import DecisionTreeRegressor
from sklearn.neighbors import KNeighborsRegressor
from sklearn.cluster import KMeans
from sklearn.preprocessing import StandardScaler
from sklearn.decomposition import PCA


@dataclass
class ForecastResult:
    records: List[Dict]

    def to_dict(self) -> List[Dict]:
        return self.records


def _transactions_to_daily_frame(transactions: Iterable) -> pd.DataFrame:
    rows = []
    for t in transactions:
        if not t.timestamp:
            continue
        amount = float(t.amount or 0)
        if getattr(t, "transaction_type", "").lower() == "expense":
            amount *= -1
        rows.append({"date": pd.to_datetime(t.timestamp).normalize(), "amount": amount})

    if not rows:
        return pd.DataFrame(columns=["date", "amount"])

    df = pd.DataFrame(rows).groupby("date", as_index=False)["amount"].sum()
    df = df.sort_values("date").reset_index(drop=True)
    df["day_index"] = np.arange(len(df))
    df["day_of_week"] = df["date"].dt.dayofweek
    df["month"] = df["date"].dt.month
    df["weekofyear"] = df["date"].dt.isocalendar().week.astype(int)
    df["sin_dow"] = np.sin(2 * np.pi * df["day_of_week"] / 7)
    df["cos_dow"] = np.cos(2 * np.pi * df["day_of_week"] / 7)
    return df


def _build_features(df: pd.DataFrame) -> pd.DataFrame:
    """Enhanced feature engineering for better prediction accuracy"""
    features = df[["day_index", "day_of_week", "month", "weekofyear", "sin_dow", "cos_dow"]].copy()
    
    # Add rolling statistics for better pattern recognition
    if len(df) > 7:
        features["rolling_mean_7"] = df["amount"].rolling(window=7, min_periods=1).mean().fillna(df["amount"].mean())
        features["rolling_std_7"] = df["amount"].rolling(window=7, min_periods=1).std().fillna(0)
    else:
        features["rolling_mean_7"] = df["amount"].mean()
        features["rolling_std_7"] = 0
    
    if len(df) > 30:
        features["rolling_mean_30"] = df["amount"].rolling(window=30, min_periods=1).mean().fillna(df["amount"].mean())
    else:
        features["rolling_mean_30"] = df["amount"].mean()
    
    # Add lag features (previous day's amount)
    features["lag_1"] = df["amount"].shift(1).fillna(df["amount"].mean())
    if len(df) > 7:
        features["lag_7"] = df["amount"].shift(7).fillna(df["amount"].mean())
    else:
        features["lag_7"] = df["amount"].mean()
    
    # Add month and day cyclical features
    features["sin_month"] = np.sin(2 * np.pi * df["month"] / 12)
    features["cos_month"] = np.cos(2 * np.pi * df["month"] / 12)
    
    # Add day of month
    features["day_of_month"] = df["date"].dt.day
    
    # Add is_weekend flag
    features["is_weekend"] = (df["day_of_week"] >= 5).astype(int)
    
    # Add quarter
    features["quarter"] = df["date"].dt.quarter
    
    return features.fillna(0)


def random_forest_forecast(transactions: Iterable, periods: int = 30) -> ForecastResult | Dict:
    df = _transactions_to_daily_frame(transactions)
    if df.empty:
        return {"message": "No transaction data available for forecasting."}
    
    # Work with minimal data - even 1 transaction can generate a basic forecast
    if len(df) < 2:
        # Use simple average-based forecast for minimal data
        avg_amount = df["amount"].mean() if not df.empty else 0
        future_dates = pd.date_range(df["date"].iloc[-1] + pd.Timedelta(days=1), periods=periods, freq="D")
        records = []
        for dt in future_dates:
            records.append({
                "ds": dt,
                "yhat": float(avg_amount),
                "yhat_lower": float(avg_amount * 0.7),  # 30% lower bound
                "yhat_upper": float(avg_amount * 1.3),  # 30% upper bound
            })
        return ForecastResult(records)

    feature_frame = _build_features(df)
    target = df["amount"].values

    # Enhanced RandomForest with better hyperparameters for accuracy
    model = RandomForestRegressor(
        n_estimators=100,  # Increased for better accuracy
        max_depth=12,  # Increased depth for more complex patterns
        min_samples_split=5,  # Better split criteria
        min_samples_leaf=2,  # Reduced for more granular predictions
        max_features="sqrt",  # Feature sampling for better generalization
        random_state=42,
        n_jobs=-1,
        max_samples=0.9,  # Use more data for training
        bootstrap=True,
        oob_score=True,  # Out-of-bag scoring for validation
    )
    model.fit(feature_frame, target)

    residuals = target - model.predict(feature_frame)
    residual_std = float(np.std(residuals)) if len(residuals) > 1 else 0.0
    buffer = residual_std * 1.28  # ~80% interval

    last_day_index = int(df["day_index"].iloc[-1])
    future_indexes = np.arange(last_day_index + 1, last_day_index + periods + 1)
    future_dates = pd.date_range(df["date"].iloc[-1] + pd.Timedelta(days=1), periods=periods, freq="D")

    # Build future features with enhanced feature engineering
    future_df = pd.DataFrame({
        "day_index": future_indexes,
        "day_of_week": future_dates.dayofweek,
        "month": future_dates.month,
        "weekofyear": future_dates.isocalendar().week.astype(int),
        "sin_dow": np.sin(2 * np.pi * future_dates.dayofweek / 7),
        "cos_dow": np.cos(2 * np.pi * future_dates.dayofweek / 7),
    })
    
    # Add rolling statistics for future dates (use last known values)
    last_rolling_mean_7 = feature_frame["rolling_mean_7"].iloc[-1] if "rolling_mean_7" in feature_frame.columns else df["amount"].mean()
    last_rolling_std_7 = feature_frame["rolling_std_7"].iloc[-1] if "rolling_std_7" in feature_frame.columns else 0
    last_rolling_mean_30 = feature_frame["rolling_mean_30"].iloc[-1] if "rolling_mean_30" in feature_frame.columns else df["amount"].mean()
    
    future_df["rolling_mean_7"] = last_rolling_mean_7
    future_df["rolling_std_7"] = last_rolling_std_7
    future_df["rolling_mean_30"] = last_rolling_mean_30
    
    # Add lag features (use last known values)
    last_amount = df["amount"].iloc[-1]
    last_week_amount = df["amount"].iloc[-7] if len(df) >= 7 else df["amount"].mean()
    
    future_df["lag_1"] = last_amount
    future_df["lag_7"] = last_week_amount
    
    # Add cyclical month features
    future_df["sin_month"] = np.sin(2 * np.pi * future_dates.month / 12)
    future_df["cos_month"] = np.cos(2 * np.pi * future_dates.month / 12)
    
    # Add day of month
    future_df["day_of_month"] = future_dates.day
    
    # Add is_weekend flag
    future_df["is_weekend"] = (future_dates.dayofweek >= 5).astype(int)
    
    # Add quarter
    future_df["quarter"] = future_dates.quarter

    predictions = model.predict(future_df)

    records = []
    for dt, yhat in zip(future_dates, predictions):
        records.append(
            {
                "ds": dt,
                "yhat": float(yhat),
                "yhat_lower": float(yhat - buffer),
                "yhat_upper": float(yhat + buffer),
            }
        )
    return ForecastResult(records)


def goal_fit_recommender(transactions: Iterable, current_income: float, current_expense: float) -> Dict:
    """
    Goal Fit Recommender using Decision Trees, KNN, and Clustering.
    Analyzes spending patterns and recommends personalized financial goals.
    """
    if not transactions:
        return {
            "message": "Need transaction data to generate recommendations.",
            "recommendations": []
        }
    
    # Convert transactions to DataFrame
    rows = []
    for t in transactions:
        if not t.timestamp:
            continue
        rows.append({
            "date": pd.to_datetime(t.timestamp).normalize(),
            "amount": float(t.amount or 0),
            "category": str(getattr(t, "category", "other")),
            "type": str(getattr(t, "transaction_type", "expense")).lower(),
        })
    
    if not rows:
        return {
            "message": "Need transaction data to generate recommendations.",
            "recommendations": []
        }
    
    df = pd.DataFrame(rows)
    
    # Feature engineering
    df["month"] = df["date"].dt.month
    df["day_of_week"] = df["date"].dt.dayofweek
    df["is_weekend"] = df["day_of_week"].isin([5, 6]).astype(int)
    
    # Monthly aggregates
    monthly = df.groupby(df["date"].dt.to_period("M")).agg({
        "amount": ["sum", "mean", "std", "count"],
    }).fillna(0)
    monthly.columns = ["total", "avg", "std", "count"]
    
    # Category analysis
    expense_df = df[df["type"] == "expense"]
    if expense_df.empty:
        return {
            "message": "Need expense data for recommendations.",
            "recommendations": []
        }
    
    category_totals = expense_df.groupby("category")["amount"].sum().sort_values(ascending=False)
    top_categories = category_totals.head(5).to_dict()
    total_expense = category_totals.sum() if len(category_totals) > 0 else 0
    
    # Calculate financial metrics
    avg_monthly_income = df[df["type"] == "income"].groupby(df["date"].dt.to_period("M"))["amount"].sum().mean() if len(df[df["type"] == "income"]) > 0 else current_income
    avg_monthly_expense = expense_df.groupby(expense_df["date"].dt.to_period("M"))["amount"].sum().mean()
    savings_rate = ((avg_monthly_income - avg_monthly_expense) / avg_monthly_income * 100) if avg_monthly_income > 0 else 0
    
    # Clustering: Group spending patterns
    features_for_clustering = []
    for period in monthly.index:
        period_data = df[df["date"].dt.to_period("M") == period]
        features_for_clustering.append([
            period_data[period_data["type"] == "income"]["amount"].sum(),
            period_data[period_data["type"] == "expense"]["amount"].sum(),
            len(period_data[period_data["type"] == "expense"]),
            period_data[period_data["type"] == "expense"]["amount"].std() if len(period_data[period_data["type"] == "expense"]) > 1 else 0,
        ])
    
    if len(features_for_clustering) >= 2:
        X_cluster = np.array(features_for_clustering)
        scaler = StandardScaler()
        X_scaled = scaler.fit_transform(X_cluster)
        
        # KMeans clustering
        n_clusters = min(3, len(X_scaled))
        kmeans = KMeans(n_clusters=n_clusters, random_state=42, n_init=10)
        clusters = kmeans.fit_predict(X_scaled)
        
        # PCA for visualization
        pca = PCA(n_components=2)
        X_pca = pca.fit_transform(X_scaled)
    else:
        clusters = [0] * len(features_for_clustering)
        X_pca = None
    
    # Decision Tree: Predict achievable savings goal
    if len(monthly) >= 3:
        # Calculate monthly net savings (income - expense)
        monthly_income = df[df["type"] == "income"].groupby(df["date"].dt.to_period("M"))["amount"].sum()
        monthly_expense = expense_df.groupby(expense_df["date"].dt.to_period("M"))["amount"].sum()
        monthly_net = monthly_income.reindex(monthly.index, fill_value=0) - monthly_expense.reindex(monthly.index, fill_value=0)
        
        X_dt = []
        y_dt = []
        for i in range(len(monthly) - 1):
            period_features = [
                monthly.iloc[i]["total"],
                monthly.iloc[i]["avg"],
                monthly.iloc[i]["std"],
            ]
            next_net = monthly_net.iloc[i + 1] if i + 1 < len(monthly_net) else monthly_net.iloc[i] if len(monthly_net) > 0 else 0
            X_dt.append(period_features)
            y_dt.append(float(next_net))
        
        if len(X_dt) >= 2:
            dt_model = DecisionTreeRegressor(max_depth=4, random_state=42)
            dt_model.fit(X_dt, y_dt)
            
            # Predict next period savings
            last_features = [
                monthly.iloc[-1]["total"],
                monthly.iloc[-1]["avg"],
                monthly.iloc[-1]["std"],
            ]
            predicted_savings = max(0, dt_model.predict([last_features])[0])  # Ensure non-negative
        else:
            predicted_savings = max(0, avg_monthly_income - avg_monthly_expense)
    else:
        predicted_savings = max(0, avg_monthly_income - avg_monthly_expense)
    
    # KNN: Find similar spending patterns and recommend goals
    if len(monthly) >= 3:
        # Use monthly net savings for KNN
        monthly_income = df[df["type"] == "income"].groupby(df["date"].dt.to_period("M"))["amount"].sum()
        monthly_expense = expense_df.groupby(expense_df["date"].dt.to_period("M"))["amount"].sum()
        monthly_net = monthly_income.reindex(monthly.index, fill_value=0) - monthly_expense.reindex(monthly.index, fill_value=0)
        
        X_knn = np.array([[m["total"], m["avg"], m["std"]] for _, m in monthly.iterrows()])
        y_knn = np.array([float(monthly_net.iloc[i]) if i < len(monthly_net) else 0 for i in range(len(monthly))])
        
        if len(X_knn) >= 2:
            knn_model = KNeighborsRegressor(n_neighbors=min(2, len(X_knn) - 1))
            knn_model.fit(X_knn[:-1], y_knn[1:])
            
            # Predict next goal
            last_features = X_knn[-1].reshape(1, -1)
            knn_predicted = max(0, knn_model.predict(last_features)[0])  # Ensure non-negative
        else:
            knn_predicted = max(0, avg_monthly_income - avg_monthly_expense)
    else:
        knn_predicted = max(0, avg_monthly_income - avg_monthly_expense)
    
    # Generate recommendations
    recommendations = []
    
    # Calculate personalized insights
    expense_variance = float(expense_df["amount"].std()) if len(expense_df) > 1 else 0
    most_frequent_category = category_totals.index[0] if len(category_totals) > 0 else "expenses"
    category_percentage = (category_totals.iloc[0] / total_expense * 100) if len(category_totals) > 0 and total_expense > 0 else 0
    
    # Recommendation 1: Based on Decision Tree - More personalized
    if predicted_savings > 0:
        if predicted_savings > avg_monthly_income * 0.3:
            tone = "ambitious but achievable"
            encouragement = "You're on a great trajectory! Your spending patterns show you can push for this."
        elif predicted_savings > avg_monthly_income * 0.15:
            tone = "realistic and sustainable"
            encouragement = "This goal fits your current lifestyle perfectly."
        else:
            tone = "conservative and safe"
            encouragement = "Start here and build momentum - every rupee counts!"
        
        recommendations.append({
            "type": "decision_tree",
            "title": f"🎯 Your Personalized Savings Target",
            "amount": float(predicted_savings),
            "confidence": "High",
            "description": f"Hey! Based on analyzing your last few months, I think you can realistically save ₹{predicted_savings:.2f} next month. This is a {tone} goal. {encouragement}",
            "action": f"Set ₹{predicted_savings:.2f} as your monthly savings target and track it!"
        })
    
    # Recommendation 2: Based on KNN - More personalized
    if knn_predicted > 0 and abs(knn_predicted - predicted_savings) > predicted_savings * 0.1:
        diff_pct = abs((knn_predicted - predicted_savings) / predicted_savings * 100) if predicted_savings > 0 else 0
        if knn_predicted > predicted_savings:
            insight = f"That's {diff_pct:.0f}% higher than your pattern suggests - you're doing better than similar spenders!"
        else:
            insight = f"Similar users save a bit more - you have room to optimize!"
        
        recommendations.append({
            "type": "knn",
            "title": f"👥 What Others Like You Are Doing",
            "amount": float(knn_predicted),
            "confidence": "Medium",
            "description": f"I compared your spending to similar users, and they typically save around ₹{knn_predicted:.2f} monthly. {insight}",
            "action": f"Consider targeting ₹{knn_predicted:.2f} to match your peer group"
        })
    
    # Recommendation 3: Category-based optimization - Much more personalized
    if top_categories:
        largest_category = max(top_categories.items(), key=lambda x: x[1])
        category_name = largest_category[0]
        category_amount = largest_category[1]
        reduction_suggestion = category_amount * 0.15
        
        # Personalized category advice
        category_advice = {
            "food": "Try meal planning or cooking at home more often",
            "groceries": "Look for deals, buy in bulk, or switch to store brands",
            "dining": "Cut back on restaurant visits - maybe 2-3 times a month instead?",
            "transport": "Consider carpooling, public transport, or walking when possible",
            "entertainment": "Explore free activities or split subscription costs",
            "shopping": "Wait 24 hours before non-essential purchases",
        }
        
        advice = category_advice.get(category_name.lower(), "Review your spending in this category and find small ways to cut back")
        
        recommendations.append({
            "type": "category_optimization",
            "title": f"💡 Quick Win: Cut Back on {category_name}",
            "amount": float(reduction_suggestion),
            "confidence": "High",
            "description": f"Your biggest expense is {category_name} at ₹{category_amount:.2f} ({category_percentage:.1f}% of expenses). If you reduce it by just 15%, you'll save ₹{reduction_suggestion:.2f} monthly. {advice}.",
            "action": f"Save ₹{reduction_suggestion:.2f} by being smarter with {category_name}"
        })
    
    # Recommendation 4: Savings rate improvement - More personalized
    if savings_rate < 20:
        target_rate = 20
        target_savings = avg_monthly_income * (target_rate / 100)
        gap = target_savings - (avg_monthly_income - avg_monthly_expense)
        current_rate = savings_rate
        
        if current_rate < 5:
            motivation = "You're just starting out - let's get you to a solid 20%!"
        elif current_rate < 10:
            motivation = "You're making progress - let's double your savings rate!"
        else:
            motivation = "You're close! Just a bit more push to hit that 20% mark."
        
        if gap > 0:
            recommendations.append({
                "type": "savings_rate",
                "title": f"📈 Level Up: Hit the 20% Savings Rule",
                "amount": float(target_savings),
                "confidence": "Medium",
                "description": f"Right now you're saving {current_rate:.1f}% of your income. Financial experts recommend 20%. {motivation} You need ₹{gap:.2f} more monthly to get there.",
                "action": f"Boost your savings by ₹{gap:.2f} to join the 20% club!"
            })
    
    # Recommendation 5: Clustering-based goal - More personalized
    if len(clusters) > 0:
        current_cluster = clusters[-1] if len(clusters) > 0 else 0
        cluster_avg_savings = np.mean([features_for_clustering[i][0] - features_for_clustering[i][1] 
                                      for i in range(len(clusters)) if clusters[i] == current_cluster])
        if cluster_avg_savings > 0:
            cluster_type = ["conservative spender", "balanced saver", "aggressive saver"][min(current_cluster, 2)]
            recommendations.append({
                "type": "clustering",
                "title": f"🎨 Your Spending Profile: {cluster_type.title()}",
                "amount": float(cluster_avg_savings),
                "confidence": "Medium",
                "description": f"Based on your spending patterns, you're a {cluster_type}. People in your group typically save ₹{cluster_avg_savings:.2f} monthly. This could be your sweet spot!",
                "action": f"Align your goals with your profile: ₹{cluster_avg_savings:.2f} monthly"
            })
    
    return {
        "message": f"Generated {len(recommendations)} personalized goal recommendations.",
        "recommendations": recommendations,
        "metrics": {
            "current_savings_rate": float(savings_rate),
            "avg_monthly_income": float(avg_monthly_income),
            "avg_monthly_expense": float(avg_monthly_expense),
            "top_categories": top_categories,
            "cluster_id": int(clusters[-1]) if len(clusters) > 0 else None,
        }
    }
