from datetime import datetime
import re
from flask import Blueprint, jsonify, session, request
from backend.models.transaction import Transaction
from backend.models.prediction import Prediction
from backend.utils.db import db
from backend.routes.data_routes import build_dashboard

ai_bp = Blueprint("ai", __name__)


@ai_bp.route("/predict", methods=["GET"])
def predict():
    """
    Simple demo endpoint that creates a placeholder prediction entry for the logged-in user.
    """
    user_id = session.get("user_id")
    if not user_id:
        return jsonify({"message": "Unauthorized"}), 401

    prediction_value = 1234.56
    today = datetime.utcnow().date()

    prediction = Prediction(
        user_id=user_id,
        model_name="Demo",
        prediction_value=prediction_value,
        amount=prediction_value,
        date=today,
        lower=prediction_value * 0.9,
        upper=prediction_value * 1.1,
    )
    db.session.add(prediction)
    db.session.commit()

    return jsonify({"prediction": prediction.to_dict()}), 201


@ai_bp.route("/chat", methods=["POST"])
def chat():
    """AI chatbot endpoint for financial advice"""
    if "user_id" not in session:
        return jsonify({"message": "Unauthorized"}), 401
    
    try:
        data = request.get_json()
        user_message = data.get("message", "").lower().strip()
        
        if not user_message:
            return jsonify({"response": "Please ask me a question about your finances!"}), 200
        
        # Get user's financial data
        dashboard_data = build_dashboard(session["user_id"])
        summary = dashboard_data.get("summary", {})
        planning = dashboard_data.get("planning", {})
        
        total_income = summary.get("total_income", 0)
        total_expense = summary.get("total_expense", 0)
        balance = summary.get("balance", 0)
        latest_income = planning.get("latest_income", 0)
        latest_expense = planning.get("latest_expense", 0)
        latest_savings = planning.get("latest_savings", 0)
        avg_income = planning.get("avg_income", 0)
        avg_expense = planning.get("avg_expense", 0)
        savings_rate = planning.get("savings_rate", 0) * 100 if planning.get("savings_rate") else 0
        
        # Get transactions for analysis
        transactions = Transaction.query.filter_by(user_id=session["user_id"]).all()
        expense_transactions = [t for t in transactions if t.transaction_type == "expense"]
        
        # Analyze spending categories
        category_spending = {}
        for t in expense_transactions:
            category_spending[t.category] = category_spending.get(t.category, 0) + float(t.amount)
        
        top_category = max(category_spending.items(), key=lambda x: x[1]) if category_spending else None
        
        # Extract purchase intent and amount
        purchase_patterns = [
            (r"buy\s+(?:an?\s+)?(?:iphone|phone|smartphone)", "iPhone", 80000),
            (r"buy\s+(?:a\s+)?laptop", "laptop", 50000),
            (r"buy\s+(?:a\s+)?car", "car", 500000),
            (r"buy\s+(?:a\s+)?house|home", "house", 5000000),
            (r"buy\s+(?:a\s+)?tv|television", "TV", 30000),
            (r"buy\s+(?:a\s+)?watch", "watch", 20000),
            (r"buy\s+(?:a\s+)?bike|motorcycle", "bike", 100000),
            (r"buy\s+(?:a\s+)?(?:₹|rs\.?|rupees?)\s*(\d+(?:,\d+)*(?:\.\d+)?)", "custom", None),
            (r"spend\s+(?:₹|rs\.?|rupees?)\s*(\d+(?:,\d+)*(?:\.\d+)?)", "custom", None),
        ]
        
        purchase_item = None
        purchase_amount = None
        
        for pattern, item, default_amount in purchase_patterns:
            match = re.search(pattern, user_message)
            if match:
                purchase_item = item
                if item == "custom" and match.group(1):
                    purchase_amount = float(match.group(1).replace(",", ""))
                else:
                    purchase_amount = default_amount
                break
        
        # Generate response based on user query
        response = generate_financial_advice(
            user_message, 
            purchase_item, 
            purchase_amount,
            balance,
            latest_savings,
            latest_income,
            latest_expense,
            avg_income,
            avg_expense,
            savings_rate,
            top_category,
            category_spending
        )
        
        return jsonify({"response": response}), 200
        
    except Exception as e:
        print(f"Chat error: {e}")
        return jsonify({"response": "Sorry, I encountered an error. Please try again!"}), 500


def generate_financial_advice(message, purchase_item, purchase_amount, balance, latest_savings, 
                              latest_income, latest_expense, avg_income, avg_expense, savings_rate,
                              top_category, category_spending):
    """Generate personalized financial advice based on user query and financial data"""
    
    # Purchase advice
    if purchase_item and purchase_amount:
        monthly_savings = latest_savings if latest_savings > 0 else (latest_income - latest_expense)
        
        if purchase_item == "custom":
            item_name = f"this item (₹{purchase_amount:,.2f})"
        else:
            item_name = purchase_item
        
        if purchase_amount > balance:
            months_to_save = (purchase_amount - balance) / monthly_savings if monthly_savings > 0 else 999
            if months_to_save > 12:
                return f"❌ **I'd recommend waiting on {item_name}.**\n\n" \
                       f"Right now, you'd need ₹{purchase_amount - balance:,.2f} more, and at your current savings rate " \
                       f"(₹{monthly_savings:,.2f}/month), it would take over a year to afford it. " \
                       f"Consider saving more aggressively or looking for a more budget-friendly alternative!"
            elif months_to_save > 6:
                return f"⚠️ **{item_name} is a stretch right now.**\n\n" \
                       f"You'd need ₹{purchase_amount - balance:,.2f} more. At your current savings rate " \
                       f"(₹{monthly_savings:,.2f}/month), it would take about {months_to_save:.1f} months. " \
                       f"If you can increase your savings by 20-30%, you could get it in {months_to_save * 0.7:.1f} months!"
            else:
                return f"✅ **Yes, you can afford {item_name}!**\n\n" \
                       f"You have ₹{balance:,.2f} available, and you'd only need to save ₹{purchase_amount - balance:,.2f} more. " \
                       f"At your current rate (₹{monthly_savings:,.2f}/month), you'll have enough in about {months_to_save:.1f} months. " \
                       f"Go for it! 🎉"
        else:
            return f"✅ **Absolutely! You can buy {item_name} right now.**\n\n" \
                   f"You have ₹{balance:,.2f} available, which is more than enough. " \
                   f"After this purchase, you'll still have ₹{balance - purchase_amount:,.2f} left. " \
                   f"Just make sure this aligns with your other financial goals! 💰"
    
    # General financial questions
    if any(word in message for word in ["hello", "hi", "hey", "help"]):
        return f"👋 **Hey there! I'm your AI financial advisor.**\n\n" \
               f"I can help you with:\n" \
               f"• Purchase decisions (e.g., 'Can I buy an iPhone?')\n" \
               f"• Budget analysis\n" \
               f"• Savings advice\n" \
               f"• Spending patterns\n\n" \
               f"**Your current financial snapshot:**\n" \
               f"💰 Balance: ₹{balance:,.2f}\n" \
               f"📊 Savings Rate: {savings_rate:.1f}%\n" \
               f"💵 Monthly Savings: ₹{latest_savings:,.2f}\n\n" \
               f"What would you like to know?"
    
    if any(word in message for word in ["balance", "money", "savings", "how much"]):
        return f"📊 **Your Financial Summary:**\n\n" \
               f"💰 **Current Balance:** ₹{balance:,.2f}\n" \
               f"💵 **Monthly Income:** ₹{latest_income:,.2f}\n" \
               f"💸 **Monthly Expenses:** ₹{latest_expense:,.2f}\n" \
               f"🎯 **Monthly Savings:** ₹{latest_savings:,.2f}\n" \
               f"📈 **Savings Rate:** {savings_rate:.1f}%\n\n" \
               f"Your average monthly income is ₹{avg_income:,.2f} and expenses are ₹{avg_expense:,.2f}."
    
    if any(word in message for word in ["spending", "expense", "where", "money go"]):
        if top_category:
            return f"💸 **Your Spending Analysis:**\n\n" \
                   f"Your biggest expense category is **{top_category[0]}** at ₹{top_category[1]:,.2f}.\n\n" \
                   f"**Top spending categories:**\n" + \
                   "\n".join([f"• {cat}: ₹{amt:,.2f}" for cat, amt in 
                             sorted(category_spending.items(), key=lambda x: x[1], reverse=True)[:5]]) + \
                   f"\n\n💡 **Tip:** Consider reviewing your {top_category[0]} spending to see if there are ways to optimize!"
        else:
            return "I don't have enough expense data yet. Start adding transactions to get spending insights!"
    
    if any(word in message for word in ["save", "saving", "goal", "budget"]):
        if savings_rate < 10:
            return f"⚠️ **Your savings rate is {savings_rate:.1f}%, which is below the recommended 20%.**\n\n" \
                   f"**Current situation:**\n" \
                   f"• Monthly savings: ₹{latest_savings:,.2f}\n" \
                   f"• Target (20%): ₹{latest_income * 0.2:,.2f}\n" \
                   f"• Gap: ₹{(latest_income * 0.2) - latest_savings:,.2f}\n\n" \
                   f"**Suggestions:**\n" \
                   f"1. Review your expenses and cut non-essentials\n" \
                   f"2. Set up automatic savings transfers\n" \
                   f"3. Track every expense to identify leaks\n" \
                   f"4. Aim to save at least 20% of your income"
        elif savings_rate < 20:
            return f"👍 **You're doing okay with {savings_rate:.1f}% savings rate!**\n\n" \
                   f"You're saving ₹{latest_savings:,.2f} monthly. To reach the recommended 20%, " \
                   f"try to save an additional ₹{(latest_income * 0.2) - latest_savings:,.2f} per month. " \
                   f"Small adjustments can make a big difference!"
        else:
            return f"🎉 **Excellent! You're saving {savings_rate:.1f}% of your income!**\n\n" \
                   f"You're on track with ₹{latest_savings:,.2f} monthly savings. Keep up the great work! " \
                   f"Consider setting up an emergency fund (3-6 months of expenses) if you haven't already."
    
    # Default response
    return f"💡 **I'm here to help with your finances!**\n\n" \
           f"Try asking me:\n" \
           f"• 'Can I buy an iPhone?'\n" \
           f"• 'What's my balance?'\n" \
           f"• 'Where is my money going?'\n" \
           f"• 'How can I save more?'\n\n" \
           f"Or just ask me anything about your financial situation!"
