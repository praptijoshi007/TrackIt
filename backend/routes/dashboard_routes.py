from flask import Blueprint, jsonify
from backend.utils.db import db
from backend.models.transaction import Transaction

import pandas as pd
import seaborn as sns
import matplotlib.pyplot as plt
import io, base64
import matplotlib
matplotlib.use('Agg')  # Use non-GUI backend

dashboard_bp = Blueprint("dashboard", __name__)

def fig_to_base64(fig):
    """Convert matplotlib figure to base64 string"""
    try:
        buf = io.BytesIO()
        fig.savefig(buf, format="png", bbox_inches="tight", dpi=100, facecolor='white')
        buf.seek(0)
        img_base64 = base64.b64encode(buf.read()).decode("utf-8")
        plt.close(fig)
        return img_base64
    except Exception as e:
        print(f"❌ Error converting figure to base64: {e}")
        plt.close(fig)
        return None

@dashboard_bp.route("/data/dashboard/<int:user_id>", methods=["GET"])
def get_dashboard(user_id):
    try:
        print(f"\n=== DASHBOARD API DEBUG START ===")
        print(f"📊 Dashboard request for user_id: {user_id}")
        print(f"📊 User_id type: {type(user_id)}")
        
        # Test database connection
        try:
            db.session.execute('SELECT 1')
            print("✅ Database connection successful")
        except Exception as db_error:
            print(f"❌ Database connection failed: {db_error}")
            return jsonify({"message": f"Database connection error: {str(db_error)}"}), 500
        
        # Fetch user transactions with detailed logging
        try:
            transactions = Transaction.query.filter_by(user_id=user_id).all()
            print(f"✅ Query executed successfully")
            print(f"📊 Found {len(transactions)} transactions for user {user_id}")
        except Exception as query_error:
            print(f"❌ Transaction query failed: {query_error}")
            return jsonify({"message": f"Database query error: {str(query_error)}"}), 500
        
        if not transactions:
            print("ℹ️ No transactions found, returning empty dashboard")
            return jsonify({
                "summary": {"total_income": 0, "total_expense": 0, "balance": 0},
                "charts": {"pie": None, "trend": None}
            })

        # Log transaction details
        print(f"📊 Transaction details:")
        for i, t in enumerate(transactions[:5]):  # Show first 5
            print(f"  Transaction {i+1}: ID={t.id}, Amount={t.amount}, Type={getattr(t, 'transaction_type', 'FIELD_MISSING')}, Category={t.category}")
        
        if len(transactions) > 5:
            print(f"  ... and {len(transactions) - 5} more transactions")

        # Check transaction model fields
        print(f"📊 Available transaction fields:")
        first_transaction = transactions[0]
        for attr in dir(first_transaction):
            if not attr.startswith('_') and not callable(getattr(first_transaction, attr)):
                value = getattr(first_transaction, attr, 'N/A')
                print(f"  {attr}: {value}")

        # Try different possible field names for transaction type
        type_field = None
        possible_type_fields = ['transaction_type', 'type', 'trans_type', 'kind']
        
        for field in possible_type_fields:
            if hasattr(first_transaction, field):
                type_field = field
                print(f"✅ Found transaction type field: {field}")
                break
        
        if not type_field:
            print(f"❌ No transaction type field found! Available fields: {[attr for attr in dir(first_transaction) if not attr.startswith('_')]}")
            return jsonify({"message": "Transaction type field not found in database model"}), 500

        # Convert to DataFrame with dynamic field name
        try:
            df = pd.DataFrame([{
                "amount": float(t.amount),
                "category": t.category,
                "type": getattr(t, type_field),  # Use the found field name
                "timestamp": t.timestamp
            } for t in transactions])
            
            print(f"✅ DataFrame created with {len(df)} rows")
            print(f"📊 DataFrame columns: {list(df.columns)}")
            print(f"📊 Transaction types in data: {df['type'].unique()}")
            print(f"📊 Sample data:")
            print(df.head().to_string())
            
        except Exception as df_error:
            print(f"❌ Error creating DataFrame: {df_error}")
            return jsonify({"message": f"Data processing error: {str(df_error)}"}), 500

        # Summary calculations with detailed logging
        print(f"\n📊 Calculating summary...")
        
        income_data = df[df["type"] == "income"]
        expense_data = df[df["type"] == "expense"]
        
        print(f"📊 Income transactions: {len(income_data)}")
        print(f"📊 Expense transactions: {len(expense_data)}")
        
        total_income = income_data["amount"].sum() if not income_data.empty else 0
        total_expense = expense_data["amount"].sum() if not expense_data.empty else 0
        balance = total_income - total_expense
        
        print(f"💰 SUMMARY CALCULATIONS:")
        print(f"  Total Income: ₹{total_income}")
        print(f"  Total Expense: ₹{total_expense}")
        print(f"  Balance: ₹{balance}")

        # Generate charts with error handling
        pie_img = None
        trend_img = None

        print(f"\n🎨 Generating charts...")
        
        # Pie Chart for expenses
        if not expense_data.empty:
            try:
                print(f"🥧 Creating pie chart...")
                plt.style.use('default')
                fig, ax = plt.subplots(figsize=(8, 6))
                
                category_sums = expense_data.groupby("category")["amount"].sum()
                print(f"🥧 Categories for pie chart: {dict(category_sums)}")
                
                colors = plt.cm.Set3(range(len(category_sums)))
                
                wedges, texts, autotexts = ax.pie(
                    category_sums.values, 
                    labels=category_sums.index,
                    autopct='%1.1f%%',
                    colors=colors,
                    startangle=90
                )
                
                ax.set_title("Expenses by Category", fontsize=14, fontweight='bold')
                
                # Improve text readability
                for autotext in autotexts:
                    autotext.set_color('white')
                    autotext.set_fontweight('bold')
                
                pie_img = fig_to_base64(fig)
                if pie_img:
                    print("✅ Pie chart created successfully")
                else:
                    print("❌ Failed to encode pie chart")
                    
            except Exception as pie_error:
                print(f"❌ Error creating pie chart: {pie_error}")
                pie_img = None
        else:
            print("ℹ️ No expense data for pie chart")

        # Trend Chart
        if len(df) > 1:
            try:
                print(f"📈 Creating trend chart...")
                df['date'] = pd.to_datetime(df['timestamp']).dt.date
                trend_df = df.groupby(['date', 'type'])['amount'].sum().unstack(fill_value=0)
                
                print(f"📈 Trend data shape: {trend_df.shape}")
                print(f"📈 Trend data columns: {list(trend_df.columns)}")
                print(f"📈 Trend data:\n{trend_df.head()}")
                
                if not trend_df.empty:
                    plt.style.use('default')
                    fig, ax = plt.subplots(figsize=(10, 6))
                    
                    # Plot lines for income and expense
                    if 'income' in trend_df.columns:
                        ax.plot(trend_df.index, trend_df['income'], 
                               marker='o', label='Income', color='green', linewidth=2)
                        print("✅ Added income line to trend chart")
                    if 'expense' in trend_df.columns:
                        ax.plot(trend_df.index, trend_df['expense'], 
                               marker='s', label='Expenses', color='red', linewidth=2)
                        print("✅ Added expense line to trend chart")
                    
                    ax.set_title("Income vs Expenses Over Time", fontsize=14, fontweight='bold')
                    ax.set_ylabel("Amount (₹)", fontsize=12)
                    ax.set_xlabel("Date", fontsize=12)
                    ax.grid(True, linestyle="--", alpha=0.7)
                    ax.legend()
                    
                    # Rotate x-axis labels for better readability
                    plt.xticks(rotation=45)
                    plt.tight_layout()
                    
                    trend_img = fig_to_base64(fig)
                    if trend_img:
                        print("✅ Trend chart created successfully")
                    else:
                        print("❌ Failed to encode trend chart")
                        
            except Exception as trend_error:
                print(f"❌ Error creating trend chart: {trend_error}")
                trend_img = None
        else:
            print("ℹ️ Not enough data points for trend chart")

        # Prepare response
        response_data = {
            "summary": {
                "total_income": float(total_income),
                "total_expense": float(total_expense),
                "balance": float(balance),
            },
            "charts": {
                "pie": pie_img,
                "trend": trend_img
            }
        }
        
        print(f"\n📊 FINAL RESPONSE:")
        print(f"  Summary: {response_data['summary']}")
        print(f"  Charts: pie={'✅' if pie_img else '❌'}, trend={'✅' if trend_img else '❌'}")
        print(f"=== DASHBOARD API DEBUG END ===\n")
        
        return jsonify(response_data)
        
    except Exception as e:
        print(f"❌ FATAL DASHBOARD ERROR: {str(e)}")
        print(f"❌ Error type: {type(e)}")
        import traceback
        print(f"❌ Full traceback:")
        traceback.print_exc()
        return jsonify({"message": f"Fatal error building dashboard: {str(e)}"}), 500