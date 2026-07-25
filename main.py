import requests
import pandas as pd
import time
import json
import os
import sys
import signal
import threading
import random
from datetime import datetime, timedelta

# ================= 🔥 PID ЗАЩИТА ОТ ДУБЛЕЙ 🔥 =================
PID_FILE = "bot.pid"

def cleanup_pid(signum=None, frame=None):
    if os.path.exists(PID_FILE):
        os.remove(PID_FILE)
    sys.exit(0)

if os.path.exists(PID_FILE):
    with open(PID_FILE, 'r') as f:
        old_pid = f.read().strip()
    try:
        os.kill(int(old_pid), 0)
        print(f"❌ Бот уже запущен (PID: {old_pid}). Завершаюсь.")
        sys.exit(1)
    except (ProcessLookupError, ValueError):
        pass

with open(PID_FILE, 'w') as f:
    f.write(str(os.getpid()))

signal.signal(signal.SIGTERM, cleanup_pid)
signal.signal(signal.SIGINT, cleanup_pid)
print(f"✅ PID защита активна (PID: {os.getpid()})")

# ================= КОНФИГУРАЦИЯ =================
TG_BOT_TOKEN = os.environ.get('TG_BOT_TOKEN', '8621032264:AAHZASh4WK5kBSvHg9i3qoX9FLlB8mmR_2w')
TG_CHAT_ID = os.environ.get('TG_CHAT_ID', '-1003130189488')
TG_TOPIC_ID = os.environ.get('TG_TOPIC_ID', '36934')
ADMIN_ID = int(os.environ.get('ADMIN_ID', '315958862'))

FALLBACK_SYMBOLS = [
    "PEPE", "WIF", "BONK", "FLOKI", "DOGS", "HMSTR", "NOT", "POPCAT", "MYRO", 
    "BOME", "MEME", "BRETT", "MOG", "TURBO", "NEIRO", "GOAT", "PNUT", "ACT",
    "BTC", "ETH", "SOL", "BNB", "XRP", "ADA", "DOGE", "LINK", "AVAX", "MATIC",
    "DOT", "UNI", "LTC", "BCH", "NEAR", "APT", "ARB", "OP", "INJ", "SUI"
]

SCAN_INTERVAL_MINUTES = 15
MONITOR_INTERVAL_MINUTES = 2
COMMAND_CHECK_INTERVAL = 3

EMA_PERIODS = [7, 14, 28]
MA_PERIODS = [20]

MAX_DISTANCE_PERCENT = 5.0
FRONT_RUN_PERCENT = 0.04
STOP_PERCENT = 15.0
TP_BUFFER_PERCENT = 0.005
TP_MAX_DISTANCE_PERCENT = 5.0
TP_FIXED_PERCENT = 5.0

HISTORY_FILE = "trades_history.json"
SENT_SIGNALS_FILE = "sent_signals.json"
TG_BLOCK_FILE = "tg_block.json"

ACTIVE_TRADES = {}
SENT_SIGNALS = set()
TG_BLOCKS = {}

HEADERS = {
    'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
    'Accept': 'application/json, text/plain, */*',
    'Accept-Language': 'en-US,en;q=0.9',
    'Accept-Encoding': 'gzip, deflate'
}
REQUEST_TIMEOUT = 10

COINGECKO_TO_EXCHANGE = {
    'dogwifcoin': 'WIF', 'the-open-network': 'TON', 'hamster-kombat': 'HMSTR',
    'wrapped-bitcoin': 'WBTC', 'staked-ether': 'STETH', 'internet-computer': 'ICP',
    'near': 'NEAR', 'aptos': 'APT', 'arbitrum': 'ARB', 'optimism': 'OP',
    'injective-protocol': 'INJ', 'sui': 'SUI', 'pepe': 'PEPE', 'bonk': 'BONK',
    'floki': 'FLOKI', 'popcat': 'POPCAT', 'myro': 'MYRO', 'notcoin': 'NOT',
    'dogs': 'DOGS', 'book-of-meme': 'BOME', 'meme': 'MEME', 'render-token': 'RNDR',
    'fetch-ai': 'FET', 'artificial-superintelligence-alliance': 'FET', 'theta-token': 'THETA',
    'immutable-x': 'IMX', 'the-sandbox': 'SAND', 'decentraland': 'MANA',
    'axie-infinity': 'AXS', 'gala': 'GALA', 'enjin-coin': 'ENJ', 'chiliz': 'CHZ',
    'flow': 'FLOW', 'tezos': 'XTZ', 'eos': 'EOS', 'iota': 'IOTA', 'neo': 'NEO',
    'qtum': 'QTUM', 'ontology': 'ONT', 'icon': 'ICX', 'zilliqa': 'ZIL',
    'harmony': 'ONE', 'celo': 'CELO', 'kusama': 'KSM', 'polkadot': 'DOT',
    'cardano': 'ADA', 'solana': 'SOL', 'avalanche-2': 'AVAX', 'polygon': 'MATIC',
    'binancecoin': 'BNB', 'ethereum': 'ETH', 'bitcoin': 'BTC', 'ripple': 'XRP',
    'litecoin': 'LTC', 'bitcoin-cash': 'BCH', 'chainlink': 'LINK', 'uniswap': 'UNI',
}

# ================= 😴 СООБЩЕНИЯ ДЛЯ СНА =================
SLEEP_MESSAGES = [
    "😴 Всё, заебался я этот рынок сканировать. Иду спать!",
    "🛑 Рынок сосет, и я сосу. До утра, бандиты.",
]

# ================= ☀️ СООБЩЕНИЯ ДЛЯ ПРОБУЖДЕНИЯ =================
WAKE_MESSAGES = [
    "☀️ Доброе утро, жертвы рынка! Бот выспался и готов отбирать ваши деньги.",
    "🚀 Проснулся, потянулся, проверил портфель. Пора делать деньги!",
]

# ================= 🔥 ФУНКЦИИ БИРЖ =================
def get_bingx(symbol, interval):
    try:
        interval_map = {"1W": "1w", "1M": "1M"}
        url = f"https://open-api.bingx.com/openApi/swap/v2/quote/klines?symbol={symbol}-USDT&interval={interval_map.get(interval)}&limit=300"
        data = requests.get(url, headers=HEADERS, timeout=REQUEST_TIMEOUT).json()
        if data.get("code") != 0 or not data.get("data"): return None
        klines = data["data"]
        df = pd.DataFrame(klines, columns=["time","open","high","low","close","volume","turnover","amplitude","count","turnoverRate"])
        df = df.astype(float)
        df["time"] = pd.to_datetime(df["time"].astype(float), unit='ms')
        df.set_index("time", inplace=True)
        return df
    except Exception: return None

def get_weex(symbol, interval):
    try:
        interval_map = {"1W": "1week", "1M": "1month"}
        url = f"https://api.weex.com/api/market/v2/kline?symbol={symbol}USDT&period={interval_map.get(interval)}&limit=300"
        data = requests.get(url, headers=HEADERS, timeout=REQUEST_TIMEOUT).json()
        if data.get("code") != 0 or not data.get("data", {}).get("kline"): return None
        klines = data["data"]["kline"]
        df = pd.DataFrame(klines, columns=["time","open","high","low","close","volume","turnover"])
        df = df.astype(float)
        df["time"] = pd.to_datetime(df["time"].astype(float), unit='ms')
        df.set_index("time", inplace=True)
        return df
    except Exception: return None

def get_gate(symbol, interval):
    try:
        interval_map = {"1W": "1w", "1M": "1M"}
        url = "https://api.gateio.ws/api/v4/futures/usdt/candlesticks"
        params = {"contract": f"{symbol}_USDT", "interval": interval_map.get(interval), "limit": 300}
        data = requests.get(url, params=params, headers=HEADERS, timeout=REQUEST_TIMEOUT).json()
        if not isinstance(data, list) or len(data) == 0: return None
        df = pd.DataFrame(data)
        df = df.rename(columns={"t": "time", "o": "open", "h": "high", "l": "low", "c": "close", "v": "volume"})
        df = df[["time", "open", "high", "low", "close", "volume"]]
        df = df.astype(float)
        df["time"] = pd.to_datetime(df["time"].astype(float), unit='s')
        df.set_index("time", inplace=True)
        return df
    except Exception: return None

def get_okx(symbol, interval):
    try:
        interval_map = {"1W":"1W", "1M":"1M"}
        url = "https://www.okx.com/api/v5/market/candles"
        params = {"instId":f"{symbol}-USDT-SWAP", "bar":interval_map.get(interval, interval), "limit":"300"}
        data = requests.get(url, params=params, headers=HEADERS, timeout=REQUEST_TIMEOUT).json()
        if data.get("code") != "0": return None
        candles = data["data"]
        df = pd.DataFrame(candles, columns=["time","open","high","low","close","volCcy","vol","volCcyQuote","confirm"])
        df = df.astype(float)
        df["time"] = pd.to_datetime(df["time"].astype(float), unit='ms')
        df.set_index("time", inplace=True)
        df["volume"] = df["vol"]
        return df.iloc[::-1]
    except Exception: return None

def get_market_multi(symbol, tf):
    df = get_bingx(symbol, tf)
    if df is not None: return df, "BingX"
    df = get_weex(symbol, tf)
    if df is not None: return df, "Weex"
    df = get_gate(symbol, tf)
    if df is not None: return df, "Gate"
    df = get_okx(symbol, tf)
    if df is not None: return df, "OKX"
    return None, None

def get_top_movers(count=25):
    return FALLBACK_SYMBOLS[:count]

# ================= 🔥 PUMP & DUMP RADAR =================
def get_pump_dump_radar(count=10):
    def try_mexc_spot():
        try:
            url = "https://api.mexc.com/api/v3/ticker/24hr"
            data = requests.get(url, headers=HEADERS, timeout=REQUEST_TIMEOUT).json()
            if isinstance(data, list):
                coins = []
                for item in data:
                    sym = item.get('symbol', '')
                    if sym.endswith('USDT'): sym = sym.replace('USDT', '')
                    change = float(item.get('priceChangePercent', 0))
                    vol = float(item.get('quoteVolume', 0))
                    if vol > 500_000:
                        coins.append({'symbol': sym, 'change': change, 'volume': vol})
                if coins: return coins
        except: pass
        return None

    def try_gate_spot():
        try:
            url = "https://api.gateio.ws/api/v4/spot/tickers"
            data = requests.get(url, headers=HEADERS, timeout=REQUEST_TIMEOUT).json()
            if isinstance(data, list):
                coins = []
                for item in data:
                    pair = item.get('currency_pair', '')
                    if pair.endswith('_USDT'): 
                        sym = pair.replace('_USDT', '')
                    else: continue
                    change = float(item.get('change_percentage', 0))
                    vol = float(item.get('quote_volume', 0))
                    if vol > 500_000:
                        coins.append({'symbol': sym, 'change': change, 'volume': vol})
                if coins: return coins
        except: pass
        return None

    def try_coingecko():
        try:
            url_gainers = "https://api.coingecko.com/api/v3/coins/markets?vs_currency=usd&order=percent_change_24h_desc&per_page=20&page=1&sparkline=false"
            resp_g = requests.get(url_gainers, headers=HEADERS, timeout=REQUEST_TIMEOUT)
            if resp_g.status_code == 429: return None
            resp_g.raise_for_status()
            data_g = resp_g.json()
            time.sleep(6)
            url_losers = "https://api.coingecko.com/api/v3/coins/markets?vs_currency=usd&order=percent_change_24h_asc&per_page=20&page=1&sparkline=false"
            resp_l = requests.get(url_losers, headers=HEADERS, timeout=REQUEST_TIMEOUT)
            if resp_l.status_code == 429:
                data_l = []
            else:
                resp_l.raise_for_status()
                data_l = resp_l.json()
            coins = []
            for item in data_g + data_l:
                sym = item.get('symbol', '').upper()
                cg_id = item.get('id', '')
                if cg_id in COINGECKO_TO_EXCHANGE: sym = COINGECKO_TO_EXCHANGE[cg_id]
                change = item.get('price_change_percentage_24h', 0)
                vol = item.get('total_volume', 0)
                if sym and change is not None and vol is not None and sym not in ['USDT', 'USDC', 'DAI', 'TUSD', 'FDUSD']:
                    if vol > 500_000: 
                        coins.append({'symbol': sym, 'change': float(change), 'volume': float(vol)})
            seen = set()
            unique_coins = []
            for c in coins:
                if c['symbol'] not in seen:
                    seen.add(c['symbol'])
                    unique_coins.append(c)
            if unique_coins: return unique_coins
        except: pass
        return None

    mexc_coins = try_mexc_spot() or []
    gate_coins = try_gate_spot() or []
    cg_coins = try_coingecko() or []
    all_coins = mexc_coins + gate_coins + cg_coins
    if not all_coins:
        fallback_coins = [{'symbol': s, 'change': 0.0, 'volume': 1000000.0} for s in ["PEPE", "WIF", "BONK", "FLOKI", "DOGS", "HMSTR", "NOT", "POPCAT", "MYRO", "BOME", "MEME", "BRETT", "MOG", "TURBO", "NEIRO", "GOAT", "PNUT", "ACT"]]
        return fallback_coins[:count], fallback_coins[:count]
    seen = set()
    unique_coins = []
    for c in all_coins:
        if c['symbol'] not in seen:
            seen.add(c['symbol'])
            unique_coins.append(c)
    gainers = sorted([c for c in unique_coins if c['change'] > 0], key=lambda x: x['change'], reverse=True)[:count]
    losers = sorted([c for c in unique_coins if c['change'] < 0], key=lambda x: x['change'])[:count]
    return gainers, losers

# ================= ИНДИКАТОРЫ =================
def add_indicators(df):
    for p in EMA_PERIODS: df[f'ema_{p}'] = df['close'].ewm(span=p, adjust=False).mean()
    for p in MA_PERIODS: df[f'ma_{p}'] = df['close'].rolling(window=p).mean()
    hl = df['high'] - df['low']
    hc = abs(df['high'] - df['close'].shift())
    lc = abs(df['low'] - df['close'].shift())
    df['atr'] = pd.concat([hl, hc, lc], axis=1).max(axis=1).rolling(window=14).mean()
    return df.dropna(subset=['close', 'open', 'high', 'low', 'volume'])

# ================= ИСТОРИЯ И БЛОКИРОВКИ =================
def load_history():
    if os.path.exists(HISTORY_FILE):
        try:
            with open(HISTORY_FILE, 'r', encoding='utf-8') as f: return json.load(f)
        except: return []
    return []

def save_history(data):
    with open(HISTORY_FILE, 'w', encoding='utf-8') as f: json.dump(data, f, indent=2, ensure_ascii=False)

def load_sent_signals():
    global SENT_SIGNALS
    if os.path.exists(SENT_SIGNALS_FILE):
        try:
            with open(SENT_SIGNALS_FILE, 'r') as f:
                data = json.load(f)
                SENT_SIGNALS = set(data.get('signals', []))
        except: SENT_SIGNALS = set()

def save_sent_signals():
    with open(SENT_SIGNALS_FILE, 'w') as f:
        json.dump({'signals': list(SENT_SIGNALS)}, f)

def load_active_trades_from_file():
    global ACTIVE_TRADES
    history = load_history()
    for t in history:
        if t['status'] == 'active':
            key = f"{t['symbol']}_{t['timeframe_api']}"
            ACTIVE_TRADES[key] = t

def load_tg_blocks():
    global TG_BLOCKS
    if os.path.exists(TG_BLOCK_FILE):
        try:
            with open(TG_BLOCK_FILE, 'r') as f: TG_BLOCKS = json.load(f)
        except: TG_BLOCKS = {}
    else: TG_BLOCKS = {}

def save_tg_blocks():
    try:
        with open(TG_BLOCK_FILE, 'w') as f: json.dump(TG_BLOCKS, f)
    except: pass

def is_message_blocked(message_key):
    if message_key in TG_BLOCKS:
        block_time = datetime.fromisoformat(TG_BLOCKS[message_key])
        if datetime.now() - block_time < timedelta(hours=1): return True
    return False

def block_message(message_key):
    TG_BLOCKS[message_key] = datetime.now().isoformat()
    keys_to_remove = [k for k, v in TG_BLOCKS.items() if datetime.now() - datetime.fromisoformat(v) >= timedelta(hours=1)]
    for k in keys_to_remove: del TG_BLOCKS[k]
    save_tg_blocks()

def has_active_trade_for_symbol(symbol):
    for key, trade in ACTIVE_TRADES.items():
        if trade['symbol'] == symbol and trade['status'] == 'active': return True
    return False

def has_sent_signal_for_symbol(symbol):
    for signal_key in SENT_SIGNALS:
        if signal_key.startswith(f"{symbol}_"): return True
    return False

def format_price(price):
    if price < 0.0001: return f"{price:.8f}"
    elif price < 0.01: return f"{price:.6f}"
    elif price < 1: return f"{price:.4f}"
    else: return f"{price:.2f}"

# =================  РАСЧЕТ TP/SL =================
def calculate_tp_sl(df, entry_price, direction, atr, best_level_name):
    last = df.iloc[-1]
    levels = {}
    for p in EMA_PERIODS:
        val = last[f'ema_{p}']
        if not pd.isna(val): levels[f'EMA {p}'] = val
    for p in MA_PERIODS:
        val = last[f'ma_{p}']
        if not pd.isna(val): levels[f'MA {p}'] = val
    
    if direction == "SHORT":
        sl = entry_price * (1 + STOP_PERCENT / 100)
    else:
        sl = entry_price * (1 - STOP_PERCENT / 100)
    
    if direction == "SHORT":
        targets = [(n, v) for n, v in levels.items() if v < entry_price and n != best_level_name]
        if targets:
            targets.sort(key=lambda x: x[1], reverse=True)
            tp_name, tp_val = targets[0]
            distance_to_ma = abs(entry_price - tp_val) / entry_price * 100
            if distance_to_ma > TP_MAX_DISTANCE_PERCENT:
                tp = entry_price * (1 - TP_FIXED_PERCENT / 100)
            else:
                tp = tp_val * (1 + TP_BUFFER_PERCENT)
        else:
            tp = entry_price * (1 - TP_FIXED_PERCENT / 100)
    else:
        targets = [(n, v) for n, v in levels.items() if v > entry_price and n != best_level_name]
        if targets:
            targets.sort(key=lambda x: x[1])
            tp_name, tp_val = targets[0]
            distance_to_ma = abs(tp_val - entry_price) / entry_price * 100
            if distance_to_ma > TP_MAX_DISTANCE_PERCENT:
                tp = entry_price * (1 + TP_FIXED_PERCENT / 100)
            else:
                tp = tp_val * (1 - TP_BUFFER_PERCENT)
        else:
            tp = entry_price * (1 + TP_FIXED_PERCENT / 100)
    
    risk = abs(entry_price - sl)
    reward = abs(tp - entry_price)
    rr_ratio = reward / risk if risk > 0 else 0
    return sl, tp, rr_ratio

# ================= ПОИСК СИГНАЛА (БЕЗ "Источник" и "Уровень") =================
def find_best_signal(df, symbol, tf_api, tf_display, source, radar_info=None):
    if df is None or len(df) == 0: return None
    signal_key = f"{symbol}_{tf_api}"
    
    if has_active_trade_for_symbol(symbol): 
        return None
    
    last = df.iloc[-1]
    price = last['close']
    atr = last['atr']
    if pd.isna(price) or price == 0 or pd.isna(atr) or atr == 0: return None

    candidates = []
    for p in EMA_PERIODS:
        val = last[f'ema_{p}']
        if not pd.isna(val): candidates.append({'name': f'EMA {p}', 'value': val, 'dist': abs(price - val) / price * 100})
    for p in MA_PERIODS:
        val = last[f'ma_{p}']
        if not pd.isna(val): candidates.append({'name': f'MA {p}', 'value': val, 'dist': abs(price - val) / price * 100})

    candidates = [c for c in candidates if c['dist'] <= MAX_DISTANCE_PERCENT]
    if not candidates: return None

    candidates.sort(key=lambda x: x['dist'])
    best = candidates[0]
    
    direction = "SHORT" if price < best['value'] else "LONG"
    entry_price = best['value'] * (1 - FRONT_RUN_PERCENT) if direction == "SHORT" else best['value'] * (1 + FRONT_RUN_PERCENT)
    
    sl, tp, rr_ratio = calculate_tp_sl(df, entry_price, direction, atr, best['name'])

    is_market = (direction == "SHORT" and price >= entry_price) or (direction == "LONG" and price <= entry_price)
    if is_market:
        entry_text = f"РЫНОЧНАЯ: ${format_price(price)}"
    else:
        entry_text = f"ЛИМИТ: ${format_price(entry_price)} (опережение {FRONT_RUN_PERCENT*100:.0f}%)"

    trade_data = {
        'id': f"{symbol}_{tf_api}_{best['name']}_{datetime.now().strftime('%Y%m%d%H%M')}",
        'timestamp': datetime.now().isoformat(),
        'symbol': symbol, 'timeframe_api': tf_api, 'timeframe_display': tf_display,
        'direction': direction, 'level': best['name'], 'entry': entry_price, 'sl': sl, 'tp': tp,
        'status': 'active', 'result': None, 'pnl_percent': None, 'closed_at': None,
        'source': source
    }
    ACTIVE_TRADES[signal_key] = trade_data
    
    history = load_history()
    history.append(trade_data)
    save_history(history)

    arrow = "🟢" if direction == "LONG" else "🔴"
    radar_tag = f" {radar_info['emoji']} {radar_info['text']}" if radar_info else ""
    
    # ✅ УБРАНЫ "Источник" и "Уровень"
    return {
        'message': (
            f"{arrow} <b>{direction}: {symbol} ({tf_display})</b>{radar_tag}\n"
            f"📍 {entry_text}\n"
            f"🛡️ Стоп: ${format_price(sl)}\n"
            f" Тейк: ${format_price(tp)}\n"
            f"📊 R:R: {rr_ratio:.2f}"
        ),
        'direction': direction,
        'message_key': f"{symbol}_{tf_api}_{direction}"
    }

# ================= TELEGRAM =================
def send_to_telegram(message, message_key=None):
    if message_key:
        if is_message_blocked(message_key): return
        block_message(message_key)
    try:
        url = f"https://api.telegram.org/bot{TG_BOT_TOKEN}/sendMessage"
        requests.post(url, json={
            'chat_id': TG_CHAT_ID, 'message_thread_id': int(TG_TOPIC_ID) if TG_TOPIC_ID else None,
            'text': message, 'parse_mode': 'HTML', 'disable_web_page_preview': True
        }, timeout=10)
    except Exception as e:
        print(f"  ❌ Ошибка отправки в Telegram: {e}")

def send_to_telegram_chat(chat_id, message, reply_markup=None):
    """Отправляет сообщение в конкретный чат с кнопками"""
    try:
        url = f"https://api.telegram.org/bot{TG_BOT_TOKEN}/sendMessage"
        payload = {
            'chat_id': chat_id,
            'text': message,
            'parse_mode': 'HTML'
        }
        if reply_markup:
            payload['reply_markup'] = reply_markup
        requests.post(url, json=payload, timeout=10)
    except Exception as e:
        print(f"❌ Ошибка отправки: {e}")

def get_main_menu_keyboard():
    """Главное меню с кнопками"""
    return {
        'keyboard': [
            [{'text': ' Мой статус'}, {'text': ' Рефералы'}],
            [{'text': '🏆 Топ рефереров'}, {'text': '💳 Тарифы'}]
        ],
        'resize_keyboard': True
    }

def get_updates(offset=0):
    try:
        url = f"https://api.telegram.org/bot{TG_BOT_TOKEN}/getUpdates"
        params = {'offset': offset, 'timeout': 1}
        return requests.get(url, params=params, timeout=5).json()
    except: return {'result': []}

# ================= 🔥 КОМАНДЫ =================
def handle_commands():
    print("📱 Обработчик команд запущен")
    offset = 0
    while True:
        try:
            updates = get_updates(offset)
            if updates.get('ok') and updates.get('result'):
                for update in updates['result']:
                    offset = update['update_id'] + 1
                    if 'message' in update and 'text' in update['message']:
                        text = update['message']['text'].strip()
                        chat_id = update['message']['chat']['id']
                        user_id = update['message']['from']['id']
                        
                        # 🔥 ОБРАБОТКА /start С КНОПКАМИ
                        if text == '/start':
                            menu = get_main_menu_keyboard()
                            if user_id == ADMIN_ID:
                                send_to_telegram_chat(chat_id, "👑 Панель администратора\n\nКоманды:\n/admin_stats — статистика\n/admin_add user_id days — добавить подписку\n/admin_remove user_id — удалить подписку", reply_markup=menu)
                            else:
                                send_to_telegram_chat(chat_id, " Привет! Я Limit Trading Bot.\n\nЯ сканирую рынок и нахожу точки входа по EMA/MA.\n\nИспользуй кнопки ниже:", reply_markup=menu)
                        
                        # 🔥 КНОПКИ МЕНЮ
                        elif text == '📊 Мой статус':
                            send_to_telegram_chat(chat_id, "📊 <b>Ваш статус</b>\n\n️ Подписка не активна.\n\n Для оформления подписки нажмите 'Тарифы'.")
                        
                        elif text == ' Рефералы':
                            ref_link = f"https://t.me/LimitTradingSignalsBot?start={user_id}"
                            send_to_telegram_chat(chat_id, f"👥 <b>Реферальная система</b>\n\n🔗 <b>Ваша ссылка:</b>\n<code>{ref_link}</code>\n\n💎 Если друг оплатит подписку в течение 7 дней, вы получите +50% к сроку его подписки!")
                        
                        elif text == '🏆 Топ рефереров':
                            send_to_telegram_chat(chat_id, "🏆 <b>Топ рефереров этого месяца</b>\n\n Пока никто не занял призовое место. Стань первым и забери 50 USDT!")
                        
                        elif text == '💳 Тарифы':
                            send_to_telegram_chat(chat_id, "💳 <b>Выберите тариф</b>\n\n━━━━━━━━━━━━━━━━━━━━\n <b>1 месяц</b> — 20$\n\n💳 <b>6 месяцев</b> — 90$ (Выгода 30$)\n\n💳 <b>12 месяцев</b> — 200$ (Максимальная выгода 40$)\n━━━━━━━━━━━━━━━━━━━━\n\n💳 Хотите оплатить картой в рублях?\nНапишите администратору: <a href='https://t.me/LimitTrading'>Limit Trading</a>")
                        
                        # 🔥 АДМИН КОМАНДЫ
                        elif text == '/admin_stats':
                            if user_id != ADMIN_ID: continue
                            send_to_telegram_chat(chat_id, " Статистика бота\n\n(здесь будет статистика)")
                        
                        elif text.startswith('/admin_add'):
                            if user_id != ADMIN_ID: continue
                            args = text.split()
                            if len(args) != 3:
                                send_to_telegram_chat(chat_id, "Использование: /admin_add user_id days")
                                continue
                            try:
                                target_user = int(args[1])
                                days = int(args[2])
                                send_to_telegram_chat(chat_id, f"✅ Добавлено {days} дней пользователю {target_user}")
                            except ValueError:
                                send_to_telegram_chat(chat_id, "Ошибка: user_id и days должны быть числами")
                        
                        elif text.startswith('/admin_remove'):
                            if user_id != ADMIN_ID: continue
                            args = text.split()
                            if len(args) != 2:
                                send_to_telegram_chat(chat_id, "Использование: /admin_remove user_id")
                                continue
                            try:
                                target_user = int(args[1])
                                send_to_telegram_chat(chat_id, f"✅ Подписка пользователя {target_user} удалена")
                            except ValueError:
                                send_to_telegram_chat(chat_id, "Ошибка: user_id должен быть числом")
                        
                        # 🔥 СТАТИСТИКА
                        elif text == '/emastats':
                            history = load_history()
                            closed = [t for t in history if t['status'] in ['hit_tp', 'hit_sl']]
                            active_count = len(ACTIVE_TRADES)
                            
                            if not closed and active_count == 0:
                                send_to_telegram("📊 Статистика: сделок еще нет")
                            else:
                                wins = sum(1 for t in closed if t['result'] == 'win')
                                losses = sum(1 for t in closed if t['result'] == 'loss')
                                total = len(closed)
                                win_rate = (wins / total * 100) if total > 0 else 0
                                total_pnl = sum(t.get('pnl_percent', 0) or 0 for t in closed)
                                active_text = f"\n\n Активные сделки: {active_count}"
                                pnl_emoji = "🟢" if total_pnl >= 0 else "🔴"
                                pnl_sign = "+" if total_pnl >= 0 else ""
                                
                                send_to_telegram(f"🤖 СТАТИСТИКА{active_text}\n"
                                                 f"━━━━━━━━━━━━━━━━━━━\n"
                                                 f"📈 Всего закрыто: {total}\n"
                                                 f"✅ Винрейт: {win_rate:.1f}%\n"
                                                 f"❌ SL: {losses}\n"
                                                 f"{pnl_emoji} Общий PnL: {pnl_sign}{total_pnl:.1f}%")
                        
                        elif text == '/pnlmonths':
                            history = load_history()
                            closed = [t for t in history if t['status'] in ['hit_tp', 'hit_sl']]
                            
                            if not closed:
                                send_to_telegram("📅 Статистика по месяцам: данных еще нет")
                            else:
                                month_names = ["Январь", "Февраль", "Март", "Апрель", "Май", "Июнь", 
                                               "Июль", "Август", "Сентябрь", "Октябрь", "Ноябрь", "Декабрь"]
                                monthly_pnl = {}
                                monthly_counts = {}
                                
                                for t in closed:
                                    if t.get('closed_at'):
                                        try:
                                            month = datetime.fromisoformat(t['closed_at']).month
                                            m_name = month_names[month - 1]
                                            
                                            if m_name not in monthly_pnl:
                                                monthly_pnl[m_name] = 0.0
                                            monthly_pnl[m_name] += (t.get('pnl_percent', 0) or 0)
                                            
                                            if m_name not in monthly_counts:
                                                monthly_counts[m_name] = {'wins': 0, 'losses': 0}
                                            if t['result'] == 'win':
                                                monthly_counts[m_name]['wins'] += 1
                                            else:
                                                monthly_counts[m_name]['losses'] += 1
                                        except: pass
                                
                                msg = "📅 PNL ПО МЕСЯЦАМ\n\n"
                                for m_name in month_names:
                                    if m_name in monthly_pnl:
                                        pnl = monthly_pnl[m_name]
                                        wins = monthly_counts[m_name]['wins']
                                        losses = monthly_counts[m_name]['losses']
                                        
                                        emoji = "🟢" if pnl >= 0 else "🔴"
                                        sign = "+" if pnl >= 0 else ""
                                        msg += f"{emoji} {m_name}: {sign}{pnl:.1f}% ({wins}W / {losses}L)\n"
                                
                                msg += "\n️ Для общего анализа: /emastats"
                                send_to_telegram(msg)
        except Exception as e:
            print(f"⚠️ Ошибка команды: {e}")
        time.sleep(COMMAND_CHECK_INTERVAL)

# ================= 🔥 МОНИТОРИНГ =================
def monitor_trades():
    print("🔍 Мониторинг сделок запущен")
    while True:
        for signal_key, trade in list(ACTIVE_TRADES.items()):
            try:
                price = None
                symbol = trade['symbol']
                source = trade.get('source', 'OKX')
                
                if source == "BingX":
                    try:
                        url = f"https://open-api.bingx.com/openApi/swap/v2/quote/ticker?symbol={symbol}-USDT"
                        r = requests.get(url, headers=HEADERS, timeout=5)
                        data = r.json()
                        if data.get("code") == 0 and data.get("data"): 
                            price = float(data["data"]["lastPrice"])
                    except: pass
                        
                elif source == "Gate":
                    try:
                        url = f"https://api.gateio.ws/api/v4/futures/usdt/tickers?contract={symbol}_USDT"
                        r = requests.get(url, headers=HEADERS, timeout=5)
                        data = r.json()
                        if isinstance(data, list) and len(data) > 0: 
                            price = float(data[0].get('last', 0))
                    except: pass
                        
                elif source == "OKX":
                    try:
                        url = f"https://www.okx.com/api/v5/market/ticker?instId={symbol}-USDT-SWAP"
                        r = requests.get(url, headers=HEADERS, timeout=5)
                        data = r.json()
                        if data.get("code") == "0" and data.get("data"): 
                            price = float(data["data"][0]["last"])
                    except: pass
                
                if price is None or price == 0:
                    try:
                        url = f"https://www.okx.com/api/v5/market/ticker?instId={symbol}-USDT-SWAP"
                        r = requests.get(url, headers=HEADERS, timeout=5)
                        data = r.json()
                        if data.get("code") == "0" and data.get("data"): 
                            price = float(data["data"][0]["last"])
                    except: pass
                
                if price is None or price == 0: 
                    continue
                
                hit_tp = hit_sl = False
                if trade['direction'] == 'LONG':
                    if price >= trade['tp']: hit_tp = True
                    elif price <= trade['sl']: hit_sl = True
                else:
                    if price <= trade['tp']: hit_tp = True
                    elif price >= trade['sl']: hit_sl = True
                
                if hit_tp:
                    pnl = abs((trade['tp'] - trade['entry']) / trade['entry'] * 100) if trade['entry'] else 0
                    print(f"  🏆 ЗАКРЫТ TP ПО {symbol}! PnL: +{pnl:.2f}%")
                    
                    trade.update({'status': 'hit_tp', 'result': 'win', 'pnl_percent': round(pnl, 2), 'closed_at': datetime.now().isoformat()})
                    send_to_telegram(f" <b>Сработал Тейк: {trade['symbol']} ({trade['timeframe_display']})</b>\n💰 PnL: +{pnl:.1f}%")
                    
                    del ACTIVE_TRADES[signal_key]
                    history = load_history()
                    for i, t in enumerate(history):
                        if t['id'] == trade['id']:
                            history[i] = trade
                            break
                    save_history(history)
                    
                elif hit_sl:
                    pnl = -abs((trade['sl'] - trade['entry']) / trade['entry'] * 100) if trade['entry'] else 0
                    print(f"  🛑 ЗАКРЫТ SL ПО {symbol}! PnL: {pnl:.2f}%")
                    
                    trade.update({'status': 'hit_sl', 'result': 'loss', 'pnl_percent': round(pnl, 2), 'closed_at': datetime.now().isoformat()})
                    send_to_telegram(f"🛑 <b>Сработал Стоп: {trade['symbol']} ({trade['timeframe_display']})</b>\n💸 PnL: {pnl:.1f}%")
                    
                    del ACTIVE_TRADES[signal_key]
                    history = load_history()
                    for i, t in enumerate(history):
                        if t['id'] == trade['id']:
                            history[i] = trade
                            break
                    save_history(history)
                    
            except Exception as e:
                print(f"  ❌ Ошибка мониторинга {trade['symbol']}: {e}")
        
        time.sleep(MONITOR_INTERVAL_MINUTES * 60)

# ================= ГЛАВНЫЙ ЦИКЛ =================
def run_bot():
    print("🚀 Сканер запущен")
    load_active_trades_from_file()
    load_sent_signals()
    load_tg_blocks()
    print(f"📂 Загружено {len(ACTIVE_TRADES)} активных сделок")
    
    threading.Thread(target=monitor_trades, daemon=True).start()
    threading.Thread(target=handle_commands, daemon=True).start()
    
    last_night_mode = False
    while True:
        now = datetime.now()
        msk_hour = (now.hour + 3) % 24
        
        if 0 <= msk_hour < 6:
            if not last_night_mode:
                send_to_telegram(random.choice(SLEEP_MESSAGES))
                last_night_mode = True
            time.sleep(600)
            continue
        
        if last_night_mode:
            send_to_telegram(random.choice(WAKE_MESSAGES))
            last_night_mode = False
        
        print(f"\n [{now.strftime('%H:%M')}] Цикл...")
        
        gainers, losers = get_pump_dump_radar(10)
        radar_symbols = [g['symbol'] for g in gainers] + [l['symbol'] for l in losers]
        
        radar_dict = {}
        for i, g in enumerate(gainers, 1):
            radar_dict[g['symbol']] = {'emoji': '', 'text': f'Топ роста #{i}'}
        for i, l in enumerate(losers, 1):
            radar_dict[l['symbol']] = {'emoji': '📉', 'text': f'Топ падения #{i}'}
        
        regular_symbols = list(set(get_top_movers(25)))
        symbols = list(set(radar_symbols + regular_symbols))
        
        print(f"📊 Сканирую {len(symbols)} монет")
        
        monthly_directions = {}
        print(" Сканирую Месяц...")
        
        for symbol in symbols:
            if has_active_trade_for_symbol(symbol) or has_sent_signal_for_symbol(symbol): continue
            
            df, source = get_market_multi(symbol, "1M")
            if df is not None:
                df = add_indicators(df)
                if len(df) > 0:
                    radar_info = radar_dict.get(symbol)
                    sig = find_best_signal(df, symbol, "1M", "Месяц", source, radar_info)
                    if sig:
                        monthly_directions[symbol] = sig['direction']
                        send_to_telegram(sig['message'], sig['message_key'])
                        print(f"✅ {symbol} (Месяц): {sig['direction']}")
                        time.sleep(1.5)
            time.sleep(0.3)
        
        print(" Сканирую Неделю...")
        
        for symbol in symbols:
            if has_active_trade_for_symbol(symbol) or has_sent_signal_for_symbol(symbol): continue
            
            df, source = get_market_multi(symbol, "1W")
            if df is not None:
                df = add_indicators(df)
                if len(df) > 0:
                    radar_info = radar_dict.get(symbol)
                    sig = find_best_signal(df, symbol, "1W", "Неделя", source, radar_info)
                    if sig:
                        if symbol in monthly_directions and sig['direction'] != monthly_directions[symbol]:
                            continue
                        send_to_telegram(sig['message'], sig['message_key'])
                        print(f"✅ {symbol} (Неделя): {sig['direction']}")
                        time.sleep(1.5)
            time.sleep(0.3)
        
        print(f"⏳ Следующий цикл через {SCAN_INTERVAL_MINUTES} мин\n")
        time.sleep(SCAN_INTERVAL_MINUTES * 60)

if __name__ == "__main__":
    run_bot()
