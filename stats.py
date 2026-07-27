import json
import os

STATS_FILE = "trading_stats.json"

def get_stats():
    """Получить текущую статистику"""
    if os.path.exists(STATS_FILE):
        try:
            with open(STATS_FILE, 'r', encoding='utf-8') as f:
                return json.load(f)
        except:
            pass
    
    # Если файла нет или он битый — создаем начальную статистику
    initial_stats = {
        'total_signals': 0,
        'wins': 0,
        'losses': 0,
        'active_trades': 0
    }
    save_stats(initial_stats)
    return initial_stats

def save_stats(stats):
    """Сохранить статистику в файл"""
    with open(STATS_FILE, 'w', encoding='utf-8') as f:
        json.dump(stats, f, indent=2, ensure_ascii=False)

def increment_total_signals():
    """Увеличить счетчик отправленных сигналов"""
    stats = get_stats()
    stats['total_signals'] += 1
    save_stats(stats)

def increment_wins():
    """Увеличить счетчик выигранных сделок"""
    stats = get_stats()
    stats['wins'] += 1
    stats['active_trades'] = max(0, stats['active_trades'] - 1)
    save_stats(stats)

def increment_losses():
    """Увеличить счетчик проигранных сделок"""
    stats = get_stats()
    stats['losses'] += 1
    stats['active_trades'] = max(0, stats['active_trades'] - 1)
    save_stats(stats)

def increment_active_trades():
    """Увеличить счетчик активных сделок"""
    stats = get_stats()
    stats['active_trades'] += 1
    save_stats(stats)

def get_win_rate():
    """Получить винрейт в процентах"""
    stats = get_stats()
    total_closed = stats['wins'] + stats['losses']
    if total_closed == 0:
        return 0.0
    return (stats['wins'] / total_closed) * 100

def format_stats_message():
    """Сформировать красивое сообщение со статистикой"""
    stats = get_stats()
    win_rate = get_win_rate()
    
    text = (
        f"📊 <b>Статистика Limit Trading Bot</b>\n\n"
        f"📈 <b>Отправлено сигналов:</b> {stats['total_signals']}\n"
        f"🏆 <b>Закрыто по Тейку:</b> {stats['wins']}\n"
        f"🛑 <b>Закрыто по Стопу:</b> {stats['losses']}\n"
        f"📊 <b>Винрейт:</b> {win_rate:.1f}%\n"
        f"⚡ <b>Сейчас в работе:</b> {stats['active_trades']} сделок\n\n"
        f"━━━━━━━━━━━━━━━━━━━━\n"
        f"⚠️ <i>Статистика обновляется в реальном времени</i>"
    )
    
    return text
