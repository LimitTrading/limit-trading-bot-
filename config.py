import os

# Telegram
TG_BOT_TOKEN = os.environ.get('TG_BOT_TOKEN')
ADMIN_ID = int(os.environ.get('ADMIN_ID', '0'))  # Твой ID для админ-команд

# База данных
DATABASE_URL = os.environ.get('DATABASE_URL')

# Параметры сканера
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

# Списки монет
FALLBACK_SYMBOLS = [
    "PEPE", "WIF", "BONK", "FLOKI", "DOGS", "HMSTR", "NOT", "POPCAT", "MYRO", 
    "BOME", "MEME", "BRETT", "MOG", "TURBO", "NEIRO", "GOAT", "PNUT", "ACT",
    "BTC", "ETH", "SOL", "BNB", "XRP", "ADA", "DOGE", "LINK", "AVAX", "MATIC",
    "DOT", "UNI", "LTC", "BCH", "NEAR", "APT", "ARB", "OP", "INJ", "SUI"
]
