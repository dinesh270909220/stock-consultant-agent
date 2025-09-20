import os
import requests
import pandas as pd
from flask import Flask, render_template, request, send_file, session
from fpdf import FPDF
from datetime import datetime

app = Flask(__name__)
app.secret_key = "supersecretkey"

# Flexprice API
FLEXPRICE_API_KEY = "sk_01K5GQPZ9EPCQ3XSCAZ34VTJMJ"
FLEXPRICE_QUOTE_URL = "https://api.flexprice.io/v1/quote"

# Ensure data folder
os.makedirs("data", exist_ok=True)

# Load fallback CSV
csv_path = os.path.join("data", "nse_stocks.csv")
stock_data = pd.read_csv(csv_path) if os.path.exists(csv_path) else None

# Usage stats & billing
usage_stats = {"advices_today": 0, "portfolios_today": 0, "last_reset": datetime.today().date()}
PRICE_PER_ADVICE = 5
PRICE_PER_PORTFOLIO = 20

def reset_daily_usage():
    today = datetime.today().date()
    if usage_stats["last_reset"] != today:
        usage_stats["advices_today"] = 0
        usage_stats["portfolios_today"] = 0
        usage_stats["last_reset"] = today

def fetch_flexprice_stock(ticker):
    try:
        response = requests.get(
            FLEXPRICE_QUOTE_URL,
            params={"symbol": ticker},
            headers={"Authorization": f"Bearer {FLEXPRICE_API_KEY}"}
        )
        if response.status_code == 200:
            return response.json()
        else:
            print("Flexprice error:", response.text)
            return None
    except Exception as e:
        print("Flexprice exception:", e)
        return None

def generate_advice(ticker):
    reset_daily_usage()
    if not ticker:
        return None, "No ticker provided."

    ticker = ticker.strip().upper()

    # Try Flexprice API
    live_data = fetch_flexprice_stock(ticker)
    if live_data and "symbol" in live_data:
        usage_stats["advices_today"] += 1
        return {
            "Ticker": live_data.get("symbol"),
            "Company": live_data.get("name", "Unknown"),
            "Price": live_data.get("price", "N/A"),
            "Risk": live_data.get("risk", "Medium"),
            "Advice": live_data.get("advice", "Hold/Monitor")
        }, None

    # Fallback CSV
    if stock_data is not None:
        stock = stock_data[
            (stock_data["Ticker"].str.upper() == ticker) |
            (stock_data["Company Name"].str.contains(ticker, case=False, na=False))
        ]
        if not stock.empty:
            usage_stats["advices_today"] += 1
            row = stock.iloc[0]
            advice_text = "Hold for stability." if row["Risk"] == "Low" else "Monitor carefully."
            return {
                "Ticker": row["Ticker"],
                "Company": row["Company Name"],
                "Price": row["Price"],
                "Risk": row["Risk"],
                "Advice": advice_text
            }, None

    return None, f"Invalid ticker or company name: {ticker}"

def generate_pdf(advice_data):
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("Arial", size=12)
    pdf.cell(200, 10, txt="Stock Advice Report", ln=True, align="C")
    pdf.ln(10)
    for key, value in advice_data.items():
        pdf.cell(200, 10, txt=f"{key}: {value}", ln=True)
    filename = f"advice_{advice_data['Ticker']}.pdf"
    filepath = os.path.join("data", filename)
    pdf.output(filepath)
    return filepath

@app.route("/", methods=["GET", "POST"])
def index():
    advice_data, error = None, None
    reset_daily_usage()

    # initialize session usage
    if "usage" not in session:
        session["usage"] = usage_stats.copy()

    if request.method == "POST":
        ticker = request.form.get("ticker")
        if ticker:
            advice_data, error = generate_advice(ticker)
            if advice_data:
                session["advice_data"] = advice_data
                # update session usage
                session["usage"] = usage_stats.copy()

    return render_template(
        "index.html",
        advice=advice_data,
        error=error,
        usage=session["usage"],
        price_per_advice=PRICE_PER_ADVICE,
        price_per_portfolio=PRICE_PER_PORTFOLIO
    )

@app.route("/download")
def download():
    advice_data = session.get("advice_data")
    if advice_data:
        filepath = generate_pdf(advice_data)
        return send_file(filepath, as_attachment=True)
    else:
        return "No advice available. Search first.", 400

if __name__ == "__main__":
    app.run(debug=True)
