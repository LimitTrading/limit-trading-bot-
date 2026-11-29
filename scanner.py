import requests
import pandas as pd
import time
import json
import os
import threading
from datetime import datetime, timedelta
from config import FALLBACK_SYMBOLS
from stats import (increment_total_signals, increment_active_trades,
                   increment_wins, increment_losses, decrement_active_trades)

# ============ 🔥 КОНФИГУРАТОР СТРАТЕГИИ (walk-forward №6, тест 2 месяца) ============
EMA_PERIODS = [5, 10, 21]
MA_PERIODS = [20]
MAX_DISTANCE_PERCENT = 10.0
FRONT_RUN_PERCENT = 0.0
STOP_PERCENT = 6.0
TP_FIXED_PERCENT = 3.0
TP_MAX_DISTANCE_PERCENT = 3.0
TP_BUFFER_PERCENT = 0.005
LIMIT_OFFSET_PERCENT = 0.0
PRE_ALERT_MIN_PERCENT = 8.0
PRE_ALERT_MAX_PERCENT = 12.0
PRE_ALERT_CANCEL_PERCENT = 12.0
PRE_ALERT_COOLDOWN_HOURS = 12
PRE_ALERT_CHECK_INTERVAL_MINUTES = 2
PENDING_TIMEOUT_DAYS = 42
SCAN_INTERVAL_MINUTES = 10
MONITOR_INTERVAL_MINUTES = 2
RADAR_MIN_VOLUME = 250_000

# ============ 🛡 НАШИ ФИЛЬТРЫ ============
USE_EVENT_FILTER = True
MAX_24H_CHANGE_PERCENT = 25.0
USE_VOLATILITY_FILTER = True
MAX_WEEKLY_ATR_PERCENT = 20.0

HEADERS = {
    'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
    'Accept': 'application/json, text/plain, */*',
    'Accept-Language': 'en-US,en;q=0.9',
    'Accept-Encoding': 'gzip, deflate'
}
REQUEST_TIMEOUT = 10

# ================= 💾 ПАПКА ДЛЯ ДАННЫХ (VOLUME) =================
DATA_DIR = os.environ.get('DATA_DIR', '.')
try:
    os.makedirs(DATA_DIR, exist_ok=True)
except Exception:
    pass

HISTORY_FILE = os.path.join(DATA_DIR, "trades_history.json")
SENT_SIGNALS_FILE = os.path.join(DATA_DIR, "sent_signals.json")
COOLDOWN_FILE = os.path.join(DATA_DIR, "cooldowns.json")

ACTIVE_TRADES = {}
SENT_SIGNALS = {}
COOLDOWNS = {}
LEVEL_CACHE = {}
PRE_ALERTS = {}

SIGNAL_EXPIRY_HOURS = 24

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

def get_ticker_price(symbol, source):
    try:
        if source == "BingX":
            url = f"https://open-api.bingx.com/openApi/swap/v2/quote/ticker?symbol={symbol}-USDT"
            data = requests.get(url, headers=HEADERS, timeout=5).json()
            if data.get("code") == 0 and data.get("data"):
                return float(data["data"]["lastPrice"])
        elif source == "Gate":
            url = f"https://api.gateio.ws/api/v4/futures/usdt/tickers?contract={symbol}_USDT"
            data = requests.get(url, headers=HEADERS, timeout=5).json()
            if isinstance(data, list) and data:
                return float(data[0].get('last', 0))
        elif source == "OKX":
            url = f"https://www.okx.com/api/v5/market/ticker?instId={symbol}-USDT-SWAP"
            data = requests.get(url, headers=HEADERS, timeout=5).json()
            if data.get("code") == "0" and data.get("data"):
                return float(data["data"][0]["last"])
    except Exception:
        pass
    return None

# ================= 🔥 PUMP & DUMP RADAR (ОБЪЁМ 250K + КАРТА ИЗМЕНЕНИЙ) =================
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
                    if vol > RADAR_MIN_VOLUME:
                        coins.append({'symbol': sym, 'change': change, 'volume': vol})
                if coins: return coins
        except Exception: pass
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
                    else:
                        continue
                    change = float(item.get('change_percentage', 0))
                    vol = float(item.get('quote_volume', 0))
                    if vol > RADAR_MIN_VOLUME:
                        coins.append({'symbol': sym, 'change': change, 'volume': vol})
                if coins: return coins
        except Exception: pass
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
                    if vol > RADAR_MIN_VOLUME:
                        coins.append({'symbol': sym, 'change': float(change), 'volume': float(vol)})
            seen = set()
            unique_coins = []
            for c in coins:
                if c['symbol'] not in seen:
                    seen.add(c['symbol'])
                    unique_coins.append(c)
            if unique_coins: return unique_coins
        except Exception: pass
        return None

    mexc_coins = try_mexc_spot() or []
    gate_coins = try_gate_spot() or []
    cg_coins = try_coingecko() or []
    all_coins = mexc_coins + gate_coins + cg_coins

    if not all_coins:
        fallback_coins = [{'symbol': s, 'change': 0.0, 'volume': 1000000.0} for s in FALLBACK_SYMBOLS[:18]]
        change_map = {c['symbol']: c['change'] for c in fallback_coins}
        return fallback_coins[:count], fallback_coins[:count], change_map

    seen = set()
    unique_coins = []
    for c in all_coins:
        if c['symbol'] not in seen:
            seen.add(c['symbol'])
            unique_coins.append(c)

    change_map = {c['symbol']: c['change'] for c in unique_coins}
    gainers = sorted([c for c in unique_coins if c['change'] > 0], key=lambda x: x['change'], reverse=True)[:count]
    losers = sorted([c for c in unique_coins if c['change'] < 0], key=lambda x: x['change'])[:count]
    return gainers, losers, change_map

# ================= ИНДИКАТОРЫ =================
def add_indicators(df):
    for p in EMA_PERIODS: df[f'ema_{p}'] = df['close'].ewm(span=p, adjust=False).mean()
    for p in MA_PERIODS: df[f'ma_{p}'] = df['close'].rolling(window=p).mean()
    hl = df['high'] - df['low']
    hc = abs(df['high'] - df['close'].shift())
    lc = abs(df['low'] - df['close'].shift())
    df['atr'] = pd.concat([hl, hc, lc], axis=1).max(axis=1).rolling(window=14).mean()
    return df.dropna(subset=['close', 'open', 'high', 'low', 'volume'])

# ================= ИСТОРИЯ, ПАМЯТЬ, КУЛДАУНЫ =================
def load_history():
    if os.path.exists(HISTORY_FILE):
        try:
            with open(HISTORY_FILE, 'r', encoding='utf-8') as f: return json.load(f)
        except Exception: return []
    return []

def save_history(data):
    with open(HISTORY_FILE, 'w', encoding='utf-8') as f: json.dump(data, f, indent=2, ensure_ascii=False)

def _update_history_trade(trade):
    history = load_history()
    for i, h in enumerate(history):
        if h['id'] == trade['id']:
            history[i] = trade
            break
    save_history(history)

def load_sent_signals():
    global SENT_SIGNALS
    SENT_SIGNALS = {}
    if os.path.exists(SENT_SIGNALS_FILE):
        try:
            with open(SENT_SIGNALS_FILE, 'r') as f:
                SENT_SIGNALS = json.load(f).get('signals', {})
        except Exception:
            SENT_SIGNALS = {}

def save_sent_signals():
    with open(SENT_SIGNALS_FILE, 'w') as f:
        json.dump({'signals': SENT_SIGNALS}, f)

def has_sent_signal_for_symbol(symbol):
    current_time = time.time()
    for signal_key, timestamp in SENT_SIGNALS.items():
        if signal_key.startswith(f"{symbol}_") and (current_time - timestamp) < (SIGNAL_EXPIRY_HOURS * 3600):
            return True
    return False

def clean_old_signals():
    current_time = time.time()
    keys_to_remove = [k for k, v in SENT_SIGNALS.items() if (current_time - v) >= (SIGNAL_EXPIRY_HOURS * 3600)]
    for k in keys_to_remove:
        del SENT_SIGNALS[k]
    if keys_to_remove:
        save_sent_signals()

def load_cooldowns():
    global COOLDOWNS
    if os.path.exists(COOLDOWN_FILE):
        try:
            with open(COOLDOWN_FILE, 'r') as f:
                COOLDOWNS = json.load(f)
        except Exception:
            COOLDOWNS = {}
    else:
        COOLDOWNS = {}

def save_cooldowns():
    try:
        with open(COOLDOWN_FILE, 'w') as f: json.dump(COOLDOWNS, f)
    except Exception:
        pass

def is_symbol_on_cooldown(symbol):
    key = f"COOLDOWN_{symbol}"
    if key in COOLDOWNS:
        try:
            block_time = datetime.fromisoformat(COOLDOWNS[key])
            hours_passed = (datetime.now() - block_time).total_seconds() / 3600
            if hours_passed < 24:
                return True
            else:
                del COOLDOWNS[key]
                save_cooldowns()
        except Exception:
            pass
    return False

def set_symbol_cooldown(symbol):
    COOLDOWNS[f"COOLDOWN_{symbol}"] = datetime.now().isoformat()
    save_cooldowns()

def load_active_trades_from_file():
    global ACTIVE_TRADES
    history = load_history()
    for t in history:
        if t['status'] in ['active', 'pending']:
            key = f"{t['symbol']}_{t['timeframe_api']}"
            ACTIVE_TRADES[key] = t

def has_active_trade_for_symbol(symbol):
    for key, trade in ACTIVE_TRADES.items():
        if trade['symbol'] == symbol and trade['status'] in ['active', 'pending']: return True
    return False

def format_price(price):
    if price < 0.0001: return f"{price:.8f}"
    elif price < 0.01: return f"{price:.6f}"
    elif price < 1: return f"{price:.4f}"
    else: return f"{price:.2f}"

# ================= 🛡 НАШИ ФИЛЬТРЫ =================
def passes_filters(symbol, df, change_map):
    if USE_EVENT_FILTER:
        ch = change_map.get(symbol)
        if ch is not None and abs(ch) > MAX_24H_CHANGE_PERCENT:
            return False
    if USE_VOLATILITY_FILTER and df is not None and len(df) > 0:
        last = df.iloc[-1]
        price = last['close']
        atr = last['atr']
        if not pd.isna(price) and price > 0 and not pd.isna(atr):
            if atr / price * 100 > MAX_WEEKLY_ATR_PERCENT:
                return False
    return True

# ================= 🔥 КЭШ УРОВНЕЙ =================
def cache_levels(df, symbol, tf_api, source):
    try:
        last = df.iloc[-1]
        price = last['close']
        if pd.isna(price) or price == 0: return
        cands = []
        for p in EMA_PERIODS:
            v = last[f'ema_{p}']
            if not pd.isna(v): cands.append((f'EMA {p}', float(v)))
        for p in MA_PERIODS:
            v = last[f'ma_{p}']
            if not pd.isna(v): cands.append((f'MA {p}', float(v)))
        if not cands: return
        name, val = min(cands, key=lambda x: abs(price - x[1]) / price * 100)
        LEVEL_CACHE.setdefault(symbol, {})[tf_api] = {
            'level': name, 'value': val, 'source': source,
            'tf_display': 'Неделя' if tf_api == '1W' else 'Месяц'
        }
    except Exception:
        pass

def refresh_level_value(symbol, tf_api, source):
    try:
        df, src = get_market_multi(symbol, tf_api)
        if df is None or len(df) == 0: return None
        df = add_indicators(df)
        last = df.iloc[-1]
        price = last['close']
        if pd.isna(price) or price == 0: return None
        cands = []
        for p in EMA_PERIODS:
            v = last[f'ema_{p}']
            if not pd.isna(v): cands.append((f'EMA {p}', float(v)))
        for p in MA_PERIODS:
            v = last[f'ma_{p}']
            if not pd.isna(v): cands.append((f'MA {p}', float(v)))
        if not cands: return None
        name, val = min(cands, key=lambda x: abs(price - x[1]) / price * 100)
        dist = abs(price - val) / val * 100
        return price, name, val, dist, src
    except Exception:
        return None

def _load_levels(symbol, tf_api):
    try:
        df, _src = get_market_multi(symbol, tf_api)
        if df is None or len(df) == 0: return {}
        df = add_indicators(df)
        last = df.iloc[-1]
        levels = {}
        for p in EMA_PERIODS:
            v = last[f'ema_{p}']
            if not pd.isna(v): levels[f'EMA {p}'] = float(v)
        for p in MA_PERIODS:
            v = last[f'ma_{p}']
            if not pd.isna(v): levels[f'MA {p}'] = float(v)
        return levels
    except Exception:
        return {}

# ================= 🔥 РАСЧЕТ TP/SL (ИХ ЛОГИКА) =================
def _calc_tp_sl_from_market(entry_price, direction, level_name, levels=None):
    levels = levels or {}
    if direction == "SHORT":
        sl = entry_price * (1 + STOP_PERCENT / 100)
        targets = [(n, v) for n, v in levels.items() if v < entry_price and n != level_name]
        if targets:
            targets.sort(key=lambda x: x[1], reverse=True)
            tp_val = targets[0][1]
            if abs(entry_price - tp_val) / entry_price * 100 > TP_MAX_DISTANCE_PERCENT:
                tp = entry_price * (1 - TP_FIXED_PERCENT / 100)
            else:
                tp = min(tp_val * (1 + TP_BUFFER_PERCENT), entry_price * (1 - 0.001))
        else:
            tp = entry_price * (1 - TP_FIXED_PERCENT / 100)
        if tp >= entry_price:
            tp = entry_price * (1 - TP_FIXED_PERCENT / 100)
    else:
        sl = entry_price * (1 - STOP_PERCENT / 100)
        targets = [(n, v) for n, v in levels.items() if v > entry_price and n != level_name]
        if targets:
            targets.sort(key=lambda x: x[1])
            tp_val = targets[0][1]
            if abs(tp_val - entry_price) / entry_price * 100 > TP_MAX_DISTANCE_PERCENT:
                tp = entry_price * (1 + TP_FIXED_PERCENT / 100)
            else:
                tp = max(tp_val * (1 - TP_BUFFER_PERCENT), entry_price * (1 + 0.001))
        else:
            tp = entry_price * (1 + TP_FIXED_PERCENT / 100)
        if tp <= entry_price:
            tp = entry_price * (1 + TP_FIXED_PERCENT / 100)
    return sl, tp

# ================= 🔥 РАННЕЕ ПРЕДУПРЕЖДЕНИЕ (ИХ ЛОГИКА) =================
def try_send_pre_alert(symbol, tf_api, info, current_price, send_func):
    try:
        key = f"{symbol}_{tf_api}"
        val = info['value']
        dist = abs(current_price - val) / val * 100
        trade = ACTIVE_TRADES.get(key)
        monthly_key = f"{symbol}_1M"
        if tf_api == '1W' and monthly_key in PRE_ALERTS:
            return

        # ================= ЕСЛИ ПРЕ-АЛЕРТ УЖЕ БЫЛ =================
        if key in PRE_ALERTS:
            base_level = trade.get('level_value', val) if trade else val
            age = (datetime.now() - datetime.fromisoformat(PRE_ALERTS[key])).total_seconds() / 3600
            if age > PRE_ALERT_COOLDOWN_HOURS:
                del PRE_ALERTS[key]
                if trade and trade['status'] == 'pending':
                    trade['status'] = 'cancelled'
                    _update_history_trade(trade)
                    ACTIVE_TRADES.pop(key, None)
                    decrement_active_trades()
                return

            dist_from_base = abs(current_price - base_level) / base_level * 100
            if dist_from_base > PRE_ALERT_CANCEL_PERCENT:
                send_func(f"🗑 <b>{symbol}</b>: уровень не достигнут — отменяйте лимитные ордера, цена отошла от уровня.")
                del PRE_ALERTS[key]
                if trade:
                    trade['status'] = 'cancelled'
                    _update_history_trade(trade)
                    ACTIVE_TRADES.pop(key, None)
                    decrement_active_trades()
                set_symbol_cooldown(symbol)
                return

            if trade and trade['status'] == 'pending':
                created = datetime.fromisoformat(trade['timestamp'])
                if (datetime.now() - created).days >= PENDING_TIMEOUT_DAYS:
                    send_func(f"🗑 <b>{symbol}</b>: лимитка не исполнена за 6 недель — отменяйте лимитные ордера.")
                    del PRE_ALERTS[key]
                    trade['status'] = 'cancelled'
                    _update_history_trade(trade)
                    ACTIVE_TRADES.pop(key, None)
                    decrement_active_trades()
                    set_symbol_cooldown(symbol)
                    return

            if trade and trade['status'] == 'pending':
                direction = trade['direction']
                entry = trade['entry']
                if direction == "LONG" and current_price <= entry:
                    _activate_trade(trade, key, entry, "limit", send_func)
                    return
                if direction == "SHORT" and current_price >= entry:
                    _activate_trade(trade, key, entry, "limit", send_func)
                    return
            return

        # ================= ЕСЛИ ПРЕ-АЛЕРТА ЕЩЁ НЕ БЫЛО =================
        if is_symbol_on_cooldown(symbol): return
        if has_active_trade_for_symbol(symbol): return
        if has_sent_signal_for_symbol(symbol): return
        if not (PRE_ALERT_MIN_PERCENT <= dist <= PRE_ALERT_MAX_PERCENT):
            return

        fresh = refresh_level_value(symbol, tf_api, info.get('source', 'BingX'))
        if fresh:
            f_price, f_name, f_val, f_dist, f_src = fresh
            if not (PRE_ALERT_MIN_PERCENT <= f_dist <= PRE_ALERT_MAX_PERCENT):
                return
            level_name, val, current_price, dist, source = f_name, f_val, f_price, f_dist, f_src
        else:
            level_name = info['level']
            source = info.get('source', 'BingX')
            dist = abs(current_price - val) / val * 100
            if not (PRE_ALERT_MIN_PERCENT <= dist <= PRE_ALERT_MAX_PERCENT):
                return

        direction = "SHORT" if current_price < val else "LONG"
        entry = val * (1 - LIMIT_OFFSET_PERCENT / 100) if direction == "LONG" else val * (1 + LIMIT_OFFSET_PERCENT / 100)
        levels = _load_levels(symbol, tf_api)
        sl, tp = _calc_tp_sl_from_market(entry, direction, level_name, levels)

        arrow = "🟢" if direction == "LONG" else "🔴"
        msg = (f"⚠️ <b>ПРИБЛИЖАЕТСЯ К УРОВНЮ: {symbol}</b>\n"
               f"💎 Уровень: ${format_price(val)}\n"
               f"{arrow} План {direction}:\n"
               f"📥 Лимитный ордер на ${format_price(entry)}\n"
               f"🛡️ Стоп: ${format_price(sl)}\n"
               f"🎯 Тейк: ${format_price(tp)}\n"
               f"⏳ Ставьте ордера заранее — если цена не дойдёт, мы сообщим.\n\n"
               f"⚠️ <i>Не является финансовой рекомендацией (DYOR)</i>")
        send_func(msg)

        trade_data = {
            'id': f"{symbol}_{tf_api}_{level_name}_{datetime.now().strftime('%Y%m%d%H%M')}",
            'timestamp': datetime.now().isoformat(),
            'symbol': symbol, 'timeframe_api': tf_api, 'timeframe_display': info.get('tf_display', ''),
            'direction': direction, 'level': level_name, 'level_value': val, 'entry': entry,
            'sl': sl, 'tp': tp,
            'status': 'pending',
            'result': None, 'pnl_percent': None, 'closed_at': None,
            'source': source, 'entry_type': 'limit'
        }
        ACTIVE_TRADES[key] = trade_data
        history = load_history()
        history.append(trade_data)
        save_history(history)
        PRE_ALERTS[key] = datetime.now().isoformat()
        SENT_SIGNALS[f"{symbol}_{tf_api}_{direction}"] = time.time()
        save_sent_signals()
        increment_total_signals()
        increment_active_trades()
        print(f"⚠️ Раннее предупреждение: {symbol} ({tf_api}), {dist:.1f}% до уровня")
    except Exception as e:
        print(f"⚠️ Ошибка раннего предупреждения {symbol}: {e}")

def _activate_trade(trade, key, fill_price, entry_type, send_func):
    if entry_type == 'market' and trade.get('entry') != fill_price:
        trade['entry'] = fill_price
        trade['sl'], trade['tp'] = _calc_tp_sl_from_market(
            fill_price, trade['direction'], trade['level'],
            _load_levels(trade['symbol'], trade['timeframe_api']))
    trade['status'] = 'active'
    trade['entry_type'] = entry_type
    ACTIVE_TRADES[key] = trade
    _update_history_trade(trade)
    PRE_ALERTS.pop(key, None)
    arrow = "🟢" if trade['direction'] == "LONG" else "🔴"
    send_func(
        f"{arrow} <b>{trade['direction']}: {trade['symbol']}</b>\n"
        f"📥 Вход исполнен: ${format_price(fill_price)}\n"
        f"🛡️ Стоп: ${format_price(trade['sl'])}\n"
        f"🎯 Тейк: ${format_price(trade['tp'])}"
    )
    print(f"✅ {trade['symbol']} ({trade.get('timeframe_api', '')}): {entry_type} по {fill_price} — сделка active")

# ================= 🔥 МОНИТОР ПРИБЛИЖЕНИЯ К УРОВНЯМ =================
def pre_alert_monitor(send_func):
    print("⚠️ Монитор приближения к уровням запущен (каждые 2 мин)")
    while True:
        try:
            for symbol, tf_map in list(LEVEL_CACHE.items()):
                price = get_ticker_price(symbol, tf_map.get('1W', {}).get('source', 'BingX'))
                if price is None or price == 0:
                    price = get_ticker_price(symbol, 'OKX')
                if price:
                    for tf_api in ['1M', '1W']:
                        if tf_api in tf_map:
                            try_send_pre_alert(symbol, tf_api, tf_map[tf_api], price, send_func)
                time.sleep(0.3)
        except Exception as e:
            print(f"⚠️ Ошибка монитора приближения: {e}")
        time.sleep(PRE_ALERT_CHECK_INTERVAL_MINUTES * 60)

# ================= 🔥 МОНИТОРИНГ СДЕЛОК (БЕЗ ПРОЦЕНТОВ И БЕЗ НЕДЕЛЯ/МЕСЯЦ) =================
def monitor_trades_loop(send_func):
    print("🔍 Мониторинг сделок запущен")
    while True:
        for signal_key, trade in list(ACTIVE_TRADES.items()):
            try:
                price = None
                symbol = trade['symbol']
                source = trade.get('source', 'OKX')
                price = get_ticker_price(symbol, source)
                if price is None or price == 0:
                    price = get_ticker_price(symbol, 'OKX')
                if price is None or price == 0:
                    continue

                if trade['status'] == 'pending':
                    tf = trade.get('timeframe_api', '1W')
                    info = LEVEL_CACHE.get(symbol, {}).get(tf)
                    if info is None:
                        info = {'value': trade.get('level_value', trade['entry']),
                                'level': trade.get('level', ''),
                                'source': source,
                                'tf_display': trade.get('timeframe_display', '')}
                    key_pt = f"{symbol}_{tf}"
                    was = key_pt in PRE_ALERTS
                    if not was:
                        PRE_ALERTS[key_pt] = trade.get('timestamp') or datetime.now().isoformat()
                    try:
                        try_send_pre_alert(symbol, tf, info, price, send_func)
                    finally:
                        if not was:
                            PRE_ALERTS.pop(key_pt, None)
                    trade = ACTIVE_TRADES.get(signal_key, trade)
                    if trade['status'] != 'active':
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
                    send_func(f"🏆 <b>Сработал Тейк: {trade['symbol']}</b>")
                    increment_wins()
                    del ACTIVE_TRADES[signal_key]
                    _update_history_trade(trade)
                    set_symbol_cooldown(trade['symbol'])

                elif hit_sl:
                    pnl = -abs((trade['sl'] - trade['entry']) / trade['entry'] * 100) if trade['entry'] else 0
                    print(f"  🛑 ЗАКРЫТ SL ПО {symbol}! PnL: {pnl:.2f}%")
                    trade.update({'status': 'hit_sl', 'result': 'loss', 'pnl_percent': round(pnl, 2), 'closed_at': datetime.now().isoformat()})
                    send_func(f"🛑 <b>Сработал Стоп: {trade['symbol']}</b>")
                    increment_losses()
                    del ACTIVE_TRADES[signal_key]
                    _update_history_trade(trade)
                    set_symbol_cooldown(trade['symbol'])

            except Exception as e:
                print(f"  ❌ Ошибка мониторинга {trade.get('symbol', 'unknown')}: {e}")
        time.sleep(MONITOR_INTERVAL_MINUTES * 60)

# ================= ГЛАВНЫЙ ЦИКЛ СКАНЕРА =================
def scanner_loop(send_func):
    print("🚀 Сканер запущен (режим 24/7, walk-forward №6 + наши фильтры)")
    load_active_trades_from_file()
    load_sent_signals()
    load_cooldowns()
    print(f"📂 Загружено {len(ACTIVE_TRADES)} активных/pending сделок")

    threading.Thread(target=pre_alert_monitor, args=(send_func,), daemon=True).start()

    while True:
        clean_old_signals()
        now = datetime.now()
        print(f"\n⏰ [{now.strftime('%H:%M')}] Цикл сканирования...")

        gainers, losers, change_map = get_pump_dump_radar(10)
        radar_symbols = [g['symbol'] for g in gainers] + [l['symbol'] for l in losers]
        symbols = list(set(radar_symbols + list(set(FALLBACK_SYMBOLS))))
        print(f"📊 Сканирую {len(symbols)} монет (Radar: {len(radar_symbols)})")

        print("📅 Кэширую уровни: Месяц...")
        for symbol in symbols:
            df, source = get_market_multi(symbol, "1M")
            if df is not None:
                df = add_indicators(df)
                if len(df) > 0:
                    if passes_filters(symbol, df, change_map):
                        cache_levels(df, symbol, "1M", source)
                    else:
                        LEVEL_CACHE.get(symbol, {}).pop("1M", None)
            time.sleep(0.3)

        print("📆 Кэширую уровни: Неделя...")
        for symbol in symbols:
            df, source = get_market_multi(symbol, "1W")
            if df is not None:
                df = add_indicators(df)
                if len(df) > 0:
                    if passes_filters(symbol, df, change_map):
                        cache_levels(df, symbol, "1W", source)
                    else:
                        LEVEL_CACHE.get(symbol, {}).pop("1W", None)
            time.sleep(0.3)

        print(f"⏳ Следующий цикл через {SCAN_INTERVAL_MINUTES} мин\n")
        time.sleep(SCAN_INTERVAL_MINUTES * 60)
