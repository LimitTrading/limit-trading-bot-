import os

# ================= TELEGRAM =================
TG_BOT_TOKEN = os.environ.get('TG_BOT_TOKEN', '')
ADMIN_ID = int(os.environ.get('ADMIN_ID', '0'))

# ================= DATABASE =================
DATABASE_URL = os.environ.get('DATABASE_URL', '')

# ================= NOWPAYMENTS =================
NOWPAYMENTS_API_KEY = os.environ.get('NOWPAYMENTS_API_KEY', '')
IPN_SECRET_KEY = os.environ.get('IPN_SECRET_KEY', '')
WEBHOOK_URL = os.environ.get('WEBHOOK_URL', '')

# ================= 💰 ТАРИФЫ =================
PRICES = {
    "1m": 20,
    "6m": 100,
    "12m": 190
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

# ================= 🛡️ ФИЛЬТРЫ КАЧЕСТВА =================
USE_EVENT_FILTER = True          # карантин пампов/дампов
MAX_24H_CHANGE_PERCENT = 25.0    # монета дёрнулась на 25%+ за сутки → не торговать

USE_VOLATILITY_FILTER = True     # фильтр шума
MAX_WEEKLY_ATR_PERCENT = 20.0    # недельный шум больше 20% → не торговать

# ================= СКАНЕР (79 монет) =================
FALLBACK_SYMBOLS = [
    # Мемки (18)
    "PEPE", "WIF", "BONK", "FLOKI", "DOGS", "HMSTR", "NOT", "POPCAT", "MYRO",
    "BOME", "MEME", "BRETT", "MOG", "TURBO", "NEIRO", "GOAT", "PNUT", "ACT",
    # Мажоры (20)
    "BTC", "ETH", "SOL", "BNB", "XRP", "ADA", "DOGE", "LINK", "AVAX", "MATIC",
    "DOT", "UNI", "LTC", "BCH", "NEAR", "APT", "ARB", "OP", "INJ", "SUI",
    # Мидкапы старые (7)
    "TON", "TRX", "ATOM", "FIL", "ETC", "XLM", "AAVE",
    # Мидкапы новые (34)
    "TIA", "SEI", "TAO", "RUNE", "FET", "RNDR", "IMX", "SAND", "MANA", "GALA",
    "CHZ", "FLOW", "XTZ", "ALGO", "HBAR", "EGLD", "STX", "AR", "MKR", "SNX",
    "CRV", "COMP", "SUSHI", "LDO", "PENDLE", "DYDX", "GMX", "JTO", "ORDI",
    "ENA", "JUP", "PYTH", "W", "STRK"
]

SCAN_INTERVAL_MINUTES = 15
MONITOR_INTERVAL_MINUTES = 2

EMA_PERIODS = [7, 14, 28]
MA_PERIODS = [20]

MAX_DISTANCE_PERCENT = 5.0
FRONT_RUN_PERCENT = 0.04
STOP_PERCENT = 15.0
TP_BUFFER_PERCENT = 0.005
TP_MAX_DISTANCE_PERCENT = 5.0
TP_FIXED_PERCENT = 5.0
