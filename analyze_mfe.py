import json
import os
import requests
import pandas as pd
from datetime import datetime
import time

# ================= 💾 ПАПКА ДЛЯ ДАННЫХ (VOLUME) =================
DATA_DIR = os.environ.get('DATA_DIR', '.')
HISTORY_FILE = os.path.join(DATA_DIR, "trades_history.json")
OUTPUT_FILE = "mfe_analysis.json"

HEADERS = {
    'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36',
    'Accept': 'application/json, text/plain, */*'
}

def get_candles_bingx(symbol, interval, start_time, limit=500):
    """Получить свечи с BingX"""
    try:
        interval_map = {"1W": "1w", "1M": "1M", "1d": "1d", "4h": "4h", "1h": "1h"}
        url = f"https://open-api.bingx.com/openApi/swap/v2/quote/klines?symbol={symbol}-USDT&interval={interval_map.get(interval, '1h')}&limit={limit}"
        data = requests.get(url, headers=HEADERS, timeout=10).json()
        if data.get("code") != 0 or not data.get("data"):
            return None
        klines = data["data"]
        df = pd.DataFrame(klines, columns=["time","open","high","low","close","volume","turnover","amplitude","count","turnoverRate"])
        df = df.astype(float)
        df["time"] = pd.to_datetime(df["time"].astype(float), unit='ms')
        df.set_index("time", inplace=True)
        return df
    except Exception as e:
        print(f"Ошибка загрузки данных для {symbol}: {e}")
        return None

def calculate_mfe(trade, df):
    """Рассчитать Maximum Favorable Excursion (MFE)"""
    entry_price = trade['entry']
    direction = trade['direction']
    tp = trade['tp']
    sl = trade['sl']
    
    # Найти данные с момента входа
    trade_time = datetime.fromisoformat(trade['timestamp'])
    df_after = df[df.index >= trade_time]
    
    if len(df_after) == 0:
        return None
    
    if direction == "LONG":
        # Для LONG: ищем максимальную цену
        max_price = df_after['high'].max()
        mfe_percent = (max_price - entry_price) / entry_price * 100
        tp_percent = (tp - entry_price) / entry_price * 100
    else:  # SHORT
        # Для SHORT: ищем минимальную цену
        min_price = df_after['low'].min()
        mfe_percent = (entry_price - min_price) / entry_price * 100
        tp_percent = (entry_price - tp) / entry_price * 100
    
    # Рассчитать, дошло ли до тейка
    if mfe_percent >= tp_percent:
        reached_tp = True
        overshoot_percent = mfe_percent - tp_percent
    else:
        reached_tp = False
        overshoot_percent = mfe_percent - tp_percent
    
    return {
        'mfe_percent': round(mfe_percent, 2),
        'tp_percent': round(tp_percent, 2),
        'reached_tp': reached_tp,
        'overshoot_percent': round(overshoot_percent, 2)
    }

def analyze_trades():
    """Проанализировать все сделки"""
    if not os.path.exists(HISTORY_FILE):
        print(f"Файл {HISTORY_FILE} не найден")
        return
    
    with open(HISTORY_FILE, 'r', encoding='utf-8') as f:
        history = json.load(f)
    
    # Только закрытые сделки
    closed_trades = [t for t in history if t.get('status') in ['hit_tp', 'hit_sl']]
    
    print(f"Найдено {len(closed_trades)} закрытых сделок")
    
    results = []
    
    for i, trade in enumerate(closed_trades, 1):
        symbol = trade['symbol']
        timeframe = trade['timeframe_api']
        
        print(f"\n[{i}/{len(closed_trades)}] Анализирую {symbol} ({timeframe})...")
        
        # Загрузить свечи
        df = get_candles_bingx(symbol, timeframe, trade['timestamp'])
        if df is None:
            print(f"  ⚠️ Не удалось загрузить данные для {symbol}")
            continue
        
        # Рассчитать MFE
        mfe_data = calculate_mfe(trade, df)
        if mfe_data is None:
            print(f"  ⚠️ Нет данных после входа для {symbol}")
            continue
        
        result = {
            'symbol': symbol,
            'timeframe': timeframe,
            'direction': trade['direction'],
            'entry': trade['entry'],
            'tp': trade['tp'],
            'sl': trade['sl'],
            'status': trade['status'],
            'pnl_percent': trade.get('pnl_percent'),
            'mfe_percent': mfe_data['mfe_percent'],
            'tp_percent': mfe_data['tp_percent'],
            'reached_tp': mfe_data['reached_tp'],
            'overshoot_percent': mfe_data['overshoot_percent']
        }
        
        results.append(result)
        
        # Пауза между запросами
        time.sleep(0.5)
    
    # Сохранить результаты
    with open(OUTPUT_FILE, 'w', encoding='utf-8') as f:
        json.dump(results, f, indent=2, ensure_ascii=False)
    
    # Вывести статистику
    print_statistics(results)

def print_statistics(results):
    """Вывести итоговую статистику"""
    if not results:
        print("Нет данных для анализа")
        return
    
    print("\n" + "="*60)
    print("📊 РЕЗУЛЬТАТЫ АНАЛИЗА MFE")
    print("="*60)
    
    # Средняя статистика
    avg_mfe = sum(r['mfe_percent'] for r in results) / len(results)
    avg_tp = sum(r['tp_percent'] for r in results) / len(results)
    
    # Сколько дошло до тейка
    reached_tp = [r for r in results if r['reached_tp']]
    not_reached = [r for r in results if not r['reached_tp']]
    
    # Сколько перелетело тейк (могли бы заработать больше)
    overshot = [r for r in results if r['overshoot_percent'] > 0]
    
    print(f"\n📈 Всего сделок: {len(results)}")
    print(f"📊 Средний MFE: {avg_mfe:.2f}%")
    print(f"🎯 Средний тейк: {avg_tp:.2f}%")
    
    print(f"\n✅ Дошло до тейка: {len(reached_tp)} ({len(reached_tp)/len(results)*100:.1f}%)")
    print(f"❌ Не дошло до тейка: {len(not_reached)} ({len(not_reached)/len(results)*100:.1f}%)")
    
    if not_reached:
        avg_shortfall = sum(r['overshoot_percent'] for r in not_reached) / len(not_reached)
        print(f"   Средний недобор: {abs(avg_shortfall):.2f}%")
    
    print(f"\n🚀 Перелетело тейк (могли бы больше): {len(overshot)} ({len(overshot)/len(results)*100:.1f}%)")
    if overshot:
        avg_overshoot = sum(r['overshoot_percent'] for r in overshot) / len(overshot)
        print(f"   Средний перелёт: {avg_overshoot:.2f}%")
    
    # Детализация по сделкам
    print(f"\n{'='*60}")
    print("📋 ДЕТАЛИЗАЦИЯ ПО СДЕЛКАМ:")
    print("="*60)
    
    for r in results:
        status_emoji = "🏆" if r['status'] == 'hit_tp' else "🛑"
        reached_emoji = "✅" if r['reached_tp'] else "❌"
        
        print(f"\n{status_emoji} {r['symbol']} ({r['timeframe']}) {r['direction']}")
        print(f"   Вход: {r['entry']:.6f} | Тейк: {r['tp']:.6f} ({r['tp_percent']:.2f}%)")
        print(f"   MFE: {r['mfe_percent']:.2f}% {reached_emoji}")
        print(f"   Перелёт/недобор: {r['overshoot_percent']:+.2f}%")
    
    print(f"\n{'='*60}")
    print(f"💾 Результаты сохранены в {OUTPUT_FILE}")
    print("="*60)

if __name__ == "__main__":
    analyze_trades()
