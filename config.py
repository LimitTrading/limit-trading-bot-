import os

# Telegram Bot
TG_BOT_TOKEN = os.environ.get("TG_BOT_TOKEN", "")
ADMIN_ID = int(os.environ.get("ADMIN_ID", 0))

# Database
DATABASE_URL = os.environ.get("DATABASE_URL", "")

# Scanner settings
SCAN_INTERVAL_MINUTES = int(os.environ.get("SCAN_INTERVAL_MINUTES", 15))
MONITOR_INTERVAL_MINUTES = int(os.environ.get("MONITOR_INTERVAL_MINUTES", 2))

# Payment settings
NOWPAYMENTS_API_KEY = os.environ.get("NOWPAYMENTS_API_KEY", "")
IPN_SECRET_KEY = os.environ.get("IPN_SECRET_KEY", "")

# Trading settings
FALLBACK_SYMBOLS = [
    "BTC", "ETH", "SOL", "BNB", "XRP", "ADA", "DOGE", "DOT", "MATIC", "LTC",
    "TRX", "AVAX", "LINK", "UNI", "ATOM", "XLM", "ETC", "BCH", "ALGO", "VET",
    "PEPE", "WIF", "BONK", "FLOKI", "DOGS", "HMSTR", "NOT", "POPCAT", "MYRO", "BOME",
    "MEME", "BRETT", "MOG", "TURBO", "NEIRO", "GOAT", "PNUT", "ACT"
]
EMA_PERIODS = [20, 50, 100, 200]
MA_PERIODS = [20, 50, 100, 200]
MAX_DISTANCE_PERCENT = 15
FRONT_RUN_PERCENT = 0.5
STOP_PERCENT = 15
TP_BUFFER_PERCENT = 1
TP_MAX_DISTANCE_PERCENT = 20
TP_FIXED_PERCENT = 10
