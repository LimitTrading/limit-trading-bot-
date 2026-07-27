import os

# ================= TELEGRAM =================
TG_BOT_TOKEN = os.environ.get('TG_BOT_TOKEN', '')
ADMIN_ID = int(os.environ.get('ADMIN_ID', '0'))

# ================= DATABASE =================
DATABASE_URL = os.environ.get('DATABASE_URL', '')

# ================= NOWPAYMENTS =================
NOWPAYMENTS_API_KEY = os.environ.get('NOWPAYMENTS_API_KEY', '')
WEBHOOK_URL = os.environ.get('WEBHOOK_URL', '')

# ================= СКАНЕР =================
SCAN_INTERVAL_MINUTES = 15
MONITOR_INTERVAL_MINUTES = 2
COMMAND_CHECK_INTERVAL = 3

# Торговые параметры
EMA_PERIODS = [7, 14, 28]
MA_PERIODS = [20]
MAX_DISTANCE_PERCENT = 5.0
FRONT_RUN_PERCENT = 0.04

# Профессиональный расчет стопов и тейков по ATR
ATR_STOP_MULTIPLIER = 1.5   # Стоп = 1.5 × ATR (защита от шума)
ATR_TP_MULTIPLIER = 2.5     # Тейк = 2.5 × ATR (если нет близкой EMA)
TP_MAX_DISTANCE_PERCENT = 8.0  # Максимальное расстояние до EMA для тейка

# Символы для сканирования
FALLBACK_SYMBOLS = [
    "PEPE", "WIF", "BONK", "FLOKI", "DOGS", "HMSTR", "NOT", "POPCAT", "MYRO", 
    "BOME", "MEME", "BRETT", "MOG", "TURBO", "NEIRO", "GOAT", "PNUT", "ACT",
    "BTC", "ETH", "SOL", "BNB", "XRP", "ADA", "DOGE", "LINK", "AVAX", "MATIC",
    "DOT", "UNI", "LTC", "BCH", "NEAR", "APT", "ARB", "OP", "INJ", "SUI"
]

# ================= ТАРИФЫ =================
PRICES = {
    "1m": 20,
    "6m": 90,
    "12m": 200
}

DAYS = {
    "1m": 30,
    "6m": 180,
    "12m": 365
}

NAMES = {
    "1m": "1 месяц",
    "6m": "6 месяцев",
    "12m": "12 месяцев"
}
