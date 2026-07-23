import requests
import pandas as pd
from datetime import datetime
from config import (
    FALLBACK_SYMBOLS, EMA_PERIODS, MA_PERIODS,
    MAX_DISTANCE_PERCENT, FRONT_RUN_PERCENT, STOP_PERCENT,
    TP_BUFFER_PERCENT, TP_MAX_DISTANCE_PERCENT, TP_FIXED_PERCENT
)

HEADERS = {
    'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36',
    'Accept': 'application/json',
}

def format_price(price):
    if price < 0.0001: return f"{price:.8f}"
    elif price < 0.01: return f"{price:.6f}"
    elif price < 1: return f"{price:.4f}"
    else: return f"{price:.2f}"

def get_bingx(symbol, interval):
    try:
        interval_map = {"1W": "1w", "1M": "1M"}
        url = f"https://open-api.bingx.com/openApi/swap/v2/quote/klines?symbol={symbol}-USDT&interval={interval_map.get(interval)}&limit=300"
        data = requests.get(url, headers=HEADERS, timeout=10).json()
        if data.get("code") != 0 or not data.get("data"): return None
        klines = data["data"]
        df = pd.DataFrame(klines, columns=["time","open","high","low","close","volume","turnover","amplitude","count","turnoverRate"])
        df = df.astype(float)
        df["time"] = pd.to_datetime(df["time"].astype(float), unit='ms')
        df.set_index("time", inplace=True)
        return df
    except: return None

def get_okx(symbol, interval):
    try:
        interval_map = {"1W":"1W", "1M":"1M"}
        url = "https://www.okx.com/api/v5/market/candles"
        params = {"instId":f"{symbol}-USDT-SWAP", "bar":interval_map.get(interval, interval), "limit":"300"}
        data = requests.get(url, params=params, headers=HEADERS, timeout=10).json()
        if data.get("code") != "0": return None
        candles = data["data"]
        df = pd.DataFrame(candles, columns=["time","open","high","low","close","volCcy","vol","volCcyQuote","confirm"])
        df = df.astype(float)
        df["time"] = pd.to_datetime(df["time"].astype(float), unit='ms')
        df.set_index("time", inplace=True)
        df["volume"] = df["vol"]
        return df.iloc[::-1]
    except: return None

def get_market_multi(symbol, tf):
    df = get_bingx(symbol, tf)
    if df is not None: return df, "BingX"
    df = get_okx(symbol, tf)
    if df is not None: return df, "OKX"
    return None, None

def add_indicators(df):
    for p in EMA_PERIODS: df[f'ema_{p}'] = df['close'].ewm(span=p, adjust=False).mean()
    for p in MA_PERIODS: df[f'ma_{p}'] = df['close'].rolling(window=p).mean()
    hl = df['high'] - df['low']
    hc = abs(df['high'] - df['close'].shift())
    lc = abs(df['low'] - df['close'].shift())
    df['atr'] = pd.concat([hl, hc, lc], axis=1).max(axis=1).rolling(window=14).mean()
    return df.dropna(subset=['close', 'open', 'high', 'low', 'volume'])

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

def find_best_signal(df, symbol, tf_api, source):
    if df is None or len(df) == 0: return None
    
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

    arrow = "🟢" if direction == "LONG" else "🔴"
    entry_text = f"Вход: ${format_price(entry_price)}"
    
    return {
        'message': (
            f"{arrow} <b>{direction}: {symbol}</b>\n"
            f"📍 {entry_text}\n"
            f"🛡️ Стоп: ${format_price(sl)}\n"
            f" Тейк: ${format_price(tp)}\n"
            f"📊 R:R: {rr_ratio:.2f}"
        ),
        'symbol': symbol,
        'direction': direction,
        'entry': entry_price,
        'sl': sl,
        'tp': tp
    }
