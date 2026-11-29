import json
import os
from datetime import datetime

# ================= 💾 ПАПКА ДЛЯ ДАННЫХ (VOLUME) =================
DATA_DIR = os.environ.get('DATA_DIR', '.')
try:
    os.makedirs(DATA_DIR, exist_ok=True)
except Exception:
    pass

STATS_FILE = os.path.join(DATA_DIR, "trading_stats.json")

# ================= 🌱 ОБНУЛЕНИЕ СТАТИСТИКИ С СЕГОДНЯШНЕЙ ДАТЫ =================
SEED_VERSION = 3

def default_stats():
    return {
        "seed_version": SEED_VERSION,
        "total_signals": 0,
        "wins": 0,
        "losses": 0,
        "active_trades": 0,
        "start_date": datetime.now().strftime('%d.%m.%Y')
    }

def load_stats():
    if os.path.exists(STATS_FILE):
        try:
            with open(STATS_FILE, 'r', encoding='utf-8') as f:
                stats = json.load(f)
            if stats.get('seed_version') == SEED_VERSION:
                return stats
        except Exception:
            pass
    stats = default_stats()
    save_stats(stats)
    return stats

def save_stats(stats):
    try:
        with open(STATS_FILE, 'w', encoding='utf-8') as f:
            json.dump(stats, f, indent=2, ensure_ascii=False)
    except Exception as e:
        print(f"❌ Ошибка сохранения статистики: {e}")

def increment_total_signals():
    stats = load_stats()
    stats['total_signals'] = stats.get('total_signals', 0) + 1
    save_stats(stats)

def increment_active_trades():
    stats = load_stats()
    stats['active_trades'] = stats.get('active_trades', 0) + 1
    save_stats(stats)

def decrement_active_trades():
    stats = load_stats()
    stats['active_trades'] = max(0, stats.get('active_trades', 0) - 1)
    save_stats(stats)

def increment_wins():
    stats = load_stats()
    stats['wins'] = stats.get('wins', 0) + 1
    stats['active_trades'] = max(0, stats.get('active_trades', 0) - 1)
    save_stats(stats)

def increment_losses():
    stats = load_stats()
    stats['losses'] = stats.get('losses', 0) + 1
    stats['active_trades'] = max(0, stats.get('active_trades', 0) - 1)
    save_stats(stats)

def format_stats_message():
    stats = load_stats()
    wins = stats.get('wins', 0)
    losses = stats.get('losses', 0)
    start = stats.get('start_date', datetime.now().strftime('%d.%m.%Y'))
    
    return (
        f"🤖 <b>СТАТИСТИКА</b>\n"
        f"🗓 Честная статистика с {start}\n\n"
        f"📈 Отправлено сигналов: {stats.get('total_signals', 0)}\n"
        f"🏆 Закрыто по Тейку: {wins}\n"
        f"🛑 Закрыто по Стопу: {losses}\n"
        f"⚡ Сейчас в работе: {stats.get('active_trades', 0)} сделок\n\n"
        f"━━━━━━━━━━━━━━━━━━━━\n"
        f"Мы показываем ВСЕ сделки, включая убыточные.\n"
        f"⚠️ Статистика обновляется в реальном времени"
    )
